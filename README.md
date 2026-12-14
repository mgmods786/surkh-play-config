# WatanFlix Bot — Simple Guide

This repository is the **public config** for the **WatanFlix** Android movie app.

It does **not** contain the app code and it does **not** contain any movie files.
It only contains a list of public video links (`config.json`) and the bot
that keeps that list clean and up to date.

Anyone can read this guide and understand exactly what the bot does.

---

## 1. What is the WatanFlix bot?

The bot is one Python file: **`bots/bot.py`**
(Python 3, standard library only — nothing extra to install).

GitHub Actions runs it automatically:

- **Every 6 hours** (`.github/workflows/bots.yml`)
- Or any time by hand: **Actions → WatanFlix Bots → Run workflow**

Each run, the bot:

1. Reads `config.json` (the app's movie list and settings).
2. Checks the YouTube channels listed in the config.
3. Adds new full movies, removes dead/short/duplicate videos.
4. Finds real movie information (poster, year, hero, category).
5. Saves `config.json` back to this repo **only if something changed**.

The WatanFlix app then reads the new `config.json` and shows the updated
movies. **No new app update (APK) is needed for new movies** — only the
list changes.

> The bot does not download, copy, or re-upload any video.
> It only saves the public YouTube link. When a user plays a movie,
> the video plays from YouTube.

---

## 2. The bots — what each one does

| Bot | What it does, in simple words |
| --- | --- |
| **YouTube auto-upload** | Looks at every channel in `youtubeChannels`, reads **all** its videos (not only new ones), and adds the full movies to the app list automatically. |
| **Clean name** | Changes long messy YouTube titles into the **real English movie name** only. Example: `Psycho (Hindi) \| Actor Names \| Watch Now #Goldmines` → `Psycho`. Hindi/Devanagari text, hashtags and marketing words are removed. |
| **Year** | Finds the real release year and shows it with the name, e.g. `Liger Pashto (2022)`. The year is never invented — if it is not known, nothing is added. |
| **Real poster / thumbnail** | Finds the **real movie poster** (from TMDB, see section 5) and uses it as the movie picture. If no real poster is found, it uses the YouTube thumbnail. |
| **Hero / cast** | Finds the hero (main actor), the hero's real picture, and the cast list, so the app can show them on the movie page. Users can also search by hero name. |
| **Real category** | Puts every movie in its real category: Action, Comedy, Drama, Thriller, Horror, Romance, Crime, etc. |
| **Korean Drama** | Finds Hindi/Urdu dubbed Korean drama **full episodes**, groups them by drama → season → episode, in correct episode order, with a real season poster. New episodes automatically join the correct season. |
| **Subtitle** | Makes sure every video has a subtitle setting. YouTube videos use YouTube auto-captions. |
| **Notification** | When new movies are added, it adds one notification entry so the app can tell users. |
| **Broken-link checker** | Checks every link. If a video was **deleted or made private** on YouTube, the bot **removes it from the app automatically**. |
| **Duplicate remover** | The same movie can never appear two times (see section 4). |

---

## 3. The rules — what the bot will and will not add

These rules are built into the bot. They cannot be skipped by a bad title.

### ✅ The bot adds only

- **Full movies only** — longer than **60 minutes**.
- Korean drama **full episodes only** — at least **20 minutes**, with a
  clear episode number.
- Videos that YouTube confirms are **playable** (checked with YouTube oEmbed).
- Movies with a **clean English name**.

### ❌ The bot never adds

- Shorts, clips, scenes, songs, trailers, teasers, reviews, reactions,
  recaps, announcements, or "coming soon" videos.
- Short videos (7–8 minute videos are not movies — they are rejected).
- Fake, blank, or picture-only videos.
- The same movie a second time.
- Movies whose name exists only in Hindi script (it will not guess a name).

### 🛡️ Special protection

- **Pashto Dubbed movies are never touched by the bot** — not deleted,
  not renamed, not removed as a duplicate. Only the admin controls them.
- Movies are sorted **latest first, oldest last**.
- If a channel deletes a video, the bot deletes it from the app too,
  on the next run.

---

## 4. No duplicates — how it works

Before adding a video, the bot checks three things:

1. The **YouTube video ID** — same video = added only once.
2. The **link (URL)** — same link = added only once.
3. The **real movie name** — same movie from two channels = shown only once.

So even if three channels upload "Psycho", the app shows **one** Psycho.

---

## 5. TMDB — real poster, year, hero and category

**TMDB** (themoviedb.org) is a free movie database. The bot uses it to get:

- the **real movie poster** picture,
- the **real release year**,
- the **hero name + real actor picture**,
- the **cast** list,
- the **real genre/category**.

How it works:

1. The bot searches TMDB with the clean movie name (and year, if known).
2. It accepts a match only when it is confident — it never puts a wrong
   poster on a movie. A renamed/fake dubbed title that TMDB cannot match
   keeps its YouTube thumbnail instead. **No fake posters, ever.**
3. If there is no TMDB key, the bot falls back to the free
   **Wikipedia + Wikidata** APIs (no key needed, fewer matches).

### Secrets needed (names only)

The TMDB key is stored as a **GitHub repository secret**. It is never
written in this repo, in `config.json`, or in the app.

| Secret name | What it is | Required? |
| --- | --- | --- |
| `TMDB_API_KEY` | Free TMDB API key (v3) | One of these two |
| `TMDB_ACCESS_TOKEN` | Free TMDB read access token (v4) | One of these two |
| `SUPABASE_SERVICE_ROLE_KEY` | Lets the bot also publish the list to Supabase | Optional |

To add a secret: **GitHub repo → Settings → Secrets and variables →
Actions → New repository secret**, paste the value there yourself.
Never paste a key into chat, code, or `config.json`.

---

## 6. Channels the bot watches

Movie channels are listed in `config.json` under `youtubeChannels`.
Each channel has a **playlist** (where its movies appear in the app)
and a starting **category** (the bot then finds each movie's real category).

Current movie channels:

| Channel | Playlist in app |
| --- | --- |
| Goldmines | HINDI |
| Box Movies | HINDI |
| South Dub Movies | HINDI |
| Hollywood English Movies Dubbed in Hindi | Hollywood Hindi Dubbed |
| Hollywood Express | Hollywood Hindi Dubbed |
| Hollywood Express - New | Hollywood Hindi Dubbed |

Korean drama channels are listed separately in `config.json` under
`koreanDramaChannels`, and their episodes appear in the
**Korean Drama** playlist, grouped into seasons.

Anime/animation seasons are managed by the admin in the Admin app
(`animeSeasons` in the config) and appear only in the **Animation**
playlist in the app.

---

## 7. How to add a new channel

**Easy way (recommended):** open the **WatanFlix Admin app** →
**Channels** → paste the YouTube channel link (a `@handle` link works,
e.g. `https://www.youtube.com/@boxmoviesindia`) → choose the playlist →
**Save & Publish**. The bot picks it up on the next run and adds all
full movies from that channel automatically.

**By hand:** add one entry to `youtubeChannels` in `config.json`:

```json
"youtubeChannels": [
  {
    "channelId": "UCxxxxxxxxxxxxxxxxxxxxxx",
    "name": "My Channel",
    "url": "https://www.youtube.com/@mychannel",
    "category": "Action",
    "playlist": "HINDI"
  }
]
```

- `channelId` — the `UC...` id of the channel (a `PL...` playlist id also works).
- `playlist` — the playlist name shown in the app (e.g. `HINDI`).
- `category` — starting category; the bot corrects it per movie.

Then run the bot once (**Actions → WatanFlix Bots → Run workflow**)
or wait for the next automatic run (every 6 hours).

---

## 8. Is this public repo safe?

**Yes.** This repo is public on purpose, and it contains no secrets:

- ✅ Only public information: movie names, public YouTube links,
  poster links, playlists, categories, and app update settings.
- ✅ **No passwords, no API keys, no tokens** are stored here.
  Keys live only in GitHub Secrets (section 5), which nobody can read —
  not even from a fork.
- ✅ Other people can **read and copy** the bot code and the movie list,
  and use them in their own app. They **cannot change** anything here,
  cannot publish to WatanFlix, and cannot touch the Admin app or Supabase.
- ✅ The app code, Admin app code, and signing keys are in **private**
  repositories. Only this config list is public, because the app needs
  to read it for free without a server.

One honest note: because the list is public, anyone can see which
channels and movies WatanFlix uses. That is normal for this kind of
free setup, and it does not give anyone control over the app.

---

## 9. Files in this repo

| File | What it is |
| --- | --- |
| `config.json` | The live list the app reads: movies, channels, playlists, categories, seasons, banners, ads, notifications, force-update settings. |
| `bots/bot.py` | The bot (all bots in one Python file). |
| `.github/workflows/bots.yml` | Runs the bot every 6 hours on GitHub Actions. |
| `cloudflare/` | Optional free Cloudflare Worker that caches `config.json` so the app loads fast. |
| `SUPABASE_CLOUDFLARE_BACKUP.md` | Setup notes for Supabase + Cloudflare backup. |
| `README.md` | This guide. |

---

## 10. Run the bot on your own computer (optional)

```sh
python3 bots/bot.py --dry-run   # show what would change, write nothing
python3 bots/bot.py             # apply changes to config.json
```

Options: `--config PATH` (default: `config.json` in the repo root),
`--skip-link-check` (offline testing).
The file is only rewritten when something actually changed.

---

## Short summary

> The WatanFlix bot checks YouTube channels every 6 hours, adds only
> full movies (never shorts, clips, or duplicates), gives each movie its
> real English name, year, poster, hero and category, groups Korean
> drama episodes into seasons, removes deleted videos automatically,
> and saves the clean list in `config.json` for the app to read.
> It stores no secrets and downloads no videos.
