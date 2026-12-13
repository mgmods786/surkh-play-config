# SurkhPlay Config
Server config for SurkhPlay app: latest video links + force-update settings.
Admin app edits config.json; user app auto-updates from it.

## Bots

`bots/bot.py` (Python 3, standard library only) keeps
`config.json` fresh. GitHub Actions runs it **every 6 hours**
(`.github/workflows/bots.yml`, cron `0 */6 * * *`) and on demand via
**Actions → WatanFlix Bots → Run workflow**. If `config.json` changed, the
workflow commits it back to this repo.

| Bot | What it does |
| --- | --- |
| YouTube auto-upload | For each entry in `youtubeChannels`, fetches the channel's public RSS feed and prepends new videos to `videos[]` (`title`, `url`, `thumbnail`, `category`, `playlist`, `featured: false`, `subtitleUrl: ""`). Deduped by URL and video id, max 50 new per run, `videos[]` capped at 500 (oldest dropped). |
| Thumbnail | Fills a missing `thumbnail` on YouTube videos with `https://i.ytimg.com/vi/<id>/hqdefault.jpg`. |
| Subtitle | Ensures every video has a `subtitleUrl` field; YouTube videos get `subtitles: "auto"` (YouTube auto-captions) if unset. |
| Notification | When new videos are added, prepends one entry to `notifications[]` (`title`, `body`, `date`), capped at 20. |
| Broken-link checker | HEAD/GET-checks direct mp4/hls/other links and thumbnails (10s timeout); YouTube links are checked via oEmbed, Telegram links are skipped. Only a definitive 404/410 acts: dead direct-link videos are removed, dead YouTube videos are marked `broken: true`, dead thumbnails are cleared/reset. Timeouts, 403/429/5xx change nothing. |

### Adding a YouTube channel

Add an entry to `youtubeChannels` in `config.json` (the admin app or by hand).
`channelId` is the `UC...` id from the channel URL (a `PL...` playlist id
also works); `category` and `playlist` are copied onto every imported video:

```json
"youtubeChannels": [
  {"channelId": "UCxxxxxxxxxxxxxxxxxxxxxx", "name": "My Channel",
   "category": "Movies", "playlist": "Latest uploads"}
]
```

New uploads then appear in `videos[]` on the next bot run.

### Running locally

```sh
python3 bots/bot.py --dry-run   # print what would change, write nothing
python3 bots/bot.py             # apply changes to config.json
```

Options: `--config PATH` (default: `config.json` in the repo root),
`--skip-link-check` (offline testing). The file is only rewritten when
something actually changed.

### Movie metadata bot (real poster / year / hero / category)

For each movie the bot finds the real poster, release year, hero
(lead actor + real actor picture), cast and genre, stored as
`thumbnail`, `year`, `hero`, `heroImage`, `cast`, `category` on the
video. The user app shows the hero picture/name in movie detail.

- **With a free TMDB key (best match rate):** create a free account at
  themoviedb.org → Settings → API, copy the API key, and add it as the
  GitHub repo secret `TMDB_API_KEY` (or the v4 read token as
  `TMDB_ACCESS_TOKEN`). Never commit the key to this repo/config.
- **Without a key (current setup):** the bot uses the free no-key
  Wikipedia + Wikidata APIs. Matching is conservative (exact name +
  film + Indian/language context or year proximity); when no confident
  match exists the YouTube title/thumbnail/genre stay as fallback and
  the movie is retried after 30 days.
- 200 movies are enriched per run; already-enriched movies
  (`metadataSource` set) are never re-fetched.
