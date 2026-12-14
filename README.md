# <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f3ac/512.gif" width="30" height="30" alt="movie"/> WatanFlix Bot — Free Movie, Korean Drama & Anime Season Config for Android

**WatanFlix Bot** is a free, automatic **YouTube movie bot** and public **config.json** for the **WatanFlix Android movie app**. It finds **full Hindi dubbed movies**, **Hollywood Hindi dubbed movies**, **Pashto dubbed movies**, **Korean drama Hindi/Urdu dubbed full episodes**, and **anime / animation seasons** on public YouTube channels, then adds clean English names, real release year, **TMDB real posters**, hero/cast pictures, real categories, and perfect season → episode grouping — automatically every 6 hours with **GitHub Actions** and **Python**.

> <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f50e/512.gif" width="24" height="24" alt="find"/> **Search keywords:** WatanFlix, WatanFlix Bot, free movie app config, Android movie app, Hindi dubbed movies, Hollywood Hindi dubbed, Pashto dubbed movies, Korean drama Hindi dubbed, K-drama full episodes, anime seasons, animation seasons, YouTube movie bot, auto upload bot, TMDB poster bot, movie poster API, GitHub Actions bot, Python bot, config.json, SurkhPlay config, mgmods786.

---

<div align="center">

<img src="https://capsule-render.vercel.app/api?type=waving&height=220&color=0:1a0000,50:e50914,100:000000&text=WatanFlix%20Bot&fontSize=64&fontColor=ffffff&fontAlignY=38&desc=Movies%20%E2%80%A2%20Korean%20Drama%20%E2%80%A2%20Animation%20%E2%80%A2%20Auto%20Updated&descAlignY=58&descSize=18&animation=fadeIn" width="100%" alt="WatanFlix Bot banner"/>

<div align="center">

<img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f3ac/512.gif" width="54" height="54" alt="movie"/> <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f916/512.gif" width="54" height="54" alt="bot"/> <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f4fa/512.gif" width="54" height="54" alt="tv"/> <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f3ad/512.gif" width="54" height="54" alt="drama"/> <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f39e/512.gif" width="54" height="54" alt="seasons"/> <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f4f8/512.gif" width="54" height="54" alt="poster"/> <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f514/512.gif" width="54" height="54" alt="bell"/> <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f525/512.gif" width="54" height="54" alt="fire"/>

</div>

<a href="https://readme-typing-svg.demolab.com">
<img src="https://readme-typing-svg.demolab.com?font=Fira+Code&weight=700&size=22&pause=900&color=E50914&center=true&vCenter=true&width=520&lines=Full+movies+only+%E2%80%94+never+shorts;Real+poster+%E2%80%A2+real+hero+%E2%80%A2+real+year;Korean+drama+seasons%2C+auto-grouped;Runs+every+6+hours+%E2%80%94+even+when+you+are+offline" alt="Animated typing text"/>
</a>

<br/>

![Version](https://img.shields.io/badge/WatanFlix-v1.1.4-e50914?style=for-the-badge)
![Bot](https://img.shields.io/badge/Bot-Runs_Every_6_Hours-e50914?style=for-the-badge)
![Movies](https://img.shields.io/badge/Movies-Full_Only-000000?style=for-the-badge)
![Poster](https://img.shields.io/badge/Poster-TMDB_Real-e50914?style=for-the-badge)
![Safe](https://img.shields.io/badge/Secrets-None_Public-16a34a?style=for-the-badge)

<br/>

![Python](https://img.shields.io/badge/Python-3-3776AB?style=flat-square&logo=python&logoColor=white)
![GitHub Actions](https://img.shields.io/badge/GitHub_Actions-Auto_Run-2088FF?style=flat-square&logo=githubactions&logoColor=white)
![YouTube](https://img.shields.io/badge/YouTube-Public_Links-FF0000?style=flat-square&logo=youtube&logoColor=white)
![TMDB](https://img.shields.io/badge/TMDB-Poster_%2B_Hero-01B4E4?style=flat-square&logo=themoviedatabase&logoColor=white)
![Android](https://img.shields.io/badge/Android-WatanFlix_App-3DDC84?style=flat-square&logo=android&logoColor=white)

### <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f37f/512.gif" width="30" height="30" alt="play"/> Public config for the **WatanFlix** Android movie app

**No app code. No movie files. No secrets.**  
Only a clean list of public video links — kept fresh by a bot.

</div>

---

## <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f31f/512.gif" width="30" height="30" alt="star"/> What is this?

### <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f916/512.gif" width="30" height="30" alt="robot"/> The Bot
One Python file: **`bots/bot.py`**  
Python 3, standard library only — nothing extra to install.

GitHub Actions runs it:
- <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/23f0/512.gif" width="24" height="24" alt="clock"/> **Every 6 hours** automatically
- <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f37f/512.gif" width="24" height="24" alt="play"/> Or by hand: **Actions → WatanFlix Bots → Run workflow**

### <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f4bb/512.gif" width="30" height="30" alt="app"/> The App
The WatanFlix app reads **`config.json`** and shows the movies.

<img src="https://fonts.gstatic.com/s/e/notoemoji/latest/2705/512.gif" width="24" height="24" alt="yes"/> **No new APK needed for new movies** — only the list changes.

> <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f3ac/512.gif" width="24" height="24" alt="movie"/> The bot never downloads a video.  
> It saves only the public YouTube link.  
> Playback happens from YouTube.

<div align="center">

```mermaid
flowchart TB
    A["YouTube Channels"] --> B["WatanFlix Bot"]
    B --> C["Clean Name + Year"]
    B --> D["TMDB Poster + Hero"]
    B --> E["Drama Seasons"]
    C --> F["config.json"]
    D --> F
    E --> F
    F --> G["WatanFlix App"]
```

</div>

---

## <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f9e0/512.gif" width="30" height="30" alt="bots"/> Meet the bots

- <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f4fa/512.gif" width="30" height="30" alt="tv"/> **YouTube auto-upload** — Reads **all** videos from every channel and adds the full movies automatically.
- <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/270d/512.gif" width="30" height="30" alt="write"/> **Clean name** — “Psycho (Hindi) | Actors | Watch Now #Goldmines” → **Psycho**
- <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/23f3/512.gif" width="30" height="30" alt="year"/> **Real year** — Shows the year with the name — `Liger Pashto (2022)`. Never invented.
- <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f4f8/512.gif" width="30" height="30" alt="poster"/> **Real poster** — Real TMDB poster first, YouTube thumbnail as fallback.
- <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f31f/512.gif" width="30" height="30" alt="star"/> **Hero / cast** — Hero name, real actor picture, cast — searchable in the app.
- <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f3af/512.gif" width="30" height="30" alt="category"/> **Real category** — Action, Comedy, Drama, Thriller, Horror, Romance, Crime…
- <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f3ad/512.gif" width="30" height="30" alt="korean drama"/> **Korean Drama** — Hindi/Urdu dubbed full episodes → drama → season → episode, in order.
- <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f39e/512.gif" width="30" height="30" alt="seasons"/> **All seasons** — Anime, drama and movie parts grouped into perfect seasons.
- <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f4ac/512.gif" width="30" height="30" alt="subtitle"/> **Subtitle** — Every video gets a subtitle setting (YouTube auto-captions).
- <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f514/512.gif" width="30" height="30" alt="bell"/> **Notification** — New movies → one notification entry for app users.
- <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/26d3/512.gif" width="30" height="30" alt="link"/> **Broken-link checker** — Deleted/private on YouTube → **removed from app automatically**.
- <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/274c/512.gif" width="30" height="30" alt="no"/> **Duplicate remover** — The same movie can **never** appear two times.

---

## <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f4da/512.gif" width="30" height="30" alt="rules"/> The rules

### <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/2705/512.gif" width="30" height="30" alt="yes"/> Adds only
- <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f3ac/512.gif" width="24" height="24" alt="movie"/> **Full movies** — longer than **60 minutes**
- <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f3ad/512.gif" width="24" height="24" alt="korean drama"/> Drama **full episodes** — at least **20 minutes**
- <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f37f/512.gif" width="24" height="24" alt="play"/> Videos YouTube confirms are **playable**
- <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/270d/512.gif" width="24" height="24" alt="english"/> Movies with a **clean English name**

### <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/274c/512.gif" width="30" height="30" alt="no"/> Never adds
- <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/274c/512.gif" width="24" height="24" alt="no"/> Shorts, clips, scenes, songs
- <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/274c/512.gif" width="24" height="24" alt="no"/> Trailers, teasers, reviews, recaps
- <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/274c/512.gif" width="24" height="24" alt="no"/> Fake, blank or picture-only videos
- <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/274c/512.gif" width="24" height="24" alt="no"/> 7–8 minute “movies”
- <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/274c/512.gif" width="24" height="24" alt="no"/> The same movie a second time

> ### <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f512/512.gif" width="24" height="24" alt="shield"/> Special protection
> - <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/2764/512.gif" width="24" height="24" alt="pashto"/> **Pashto Dubbed is never touched** — not deleted, not renamed, not deduped. Only the admin controls it.
> - <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f195/512.gif" width="24" height="24" alt="new"/> Movies sorted **latest first, oldest last**.
> - <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f5d1/512.gif" width="24" height="24" alt="delete"/> Channel deletes a video → bot deletes it from the app too.

---

## <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/274c/512.gif" width="30" height="30" alt="no"/> No duplicates — 3 checks

- <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f31e/512.gif" width="24" height="24" alt="one"/> **Video ID** — same video = once
- <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/2728/512.gif" width="24" height="24" alt="two"/> **Link (URL)** — same link = once
- <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f525/512.gif" width="24" height="24" alt="three"/> **Real movie name** — same movie, any channel = once

**Three channels upload “Psycho” → app shows ONE Psycho.** <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/2705/512.gif" width="24" height="24" alt="yes"/>

---

## <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f4f8/512.gif" width="30" height="30" alt="poster"/> TMDB — real poster, hero, year

<div align="center">

![TMDB](https://img.shields.io/badge/TMDB-Real_Poster-01B4E4?style=for-the-badge&logo=themoviedatabase&logoColor=white)
![Hero](https://img.shields.io/badge/Hero-Real_Picture-e50914?style=for-the-badge)
![No Fake](https://img.shields.io/badge/No_Fake_Posters-Ever-000000?style=for-the-badge)

</div>

1. <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f50e/512.gif" width="24" height="24" alt="search"/> Bot searches TMDB with the clean name (+ year if known).
2. <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/2705/512.gif" width="24" height="24" alt="yes"/> Accepts only a **confident** match — never a wrong poster.
3. <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f4f8/512.gif" width="24" height="24" alt="poster"/> No match → keeps the YouTube thumbnail. **No fake posters, ever.**
4. <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f308/512.gif" width="24" height="24" alt="web"/> No TMDB key → free **Wikipedia + Wikidata** fallback.

<details>
<summary><b><img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f512/512.gif" width="24" height="24" alt="lock"/> Secrets needed — names only, never values</b></summary>

<br/>

- `TMDB_API_KEY` — free TMDB API key (v3). **One of these two.**
- `TMDB_ACCESS_TOKEN` — free TMDB read token (v4). **One of these two.**
- `SUPABASE_SERVICE_ROLE_KEY` — publish list to Supabase too. **Optional.**

Add at: **Repo → Settings → Secrets and variables → Actions → New repository secret**  
<img src="https://fonts.gstatic.com/s/e/notoemoji/latest/26a0/512.gif" width="24" height="24" alt="warning"/> Never paste a key into chat, code, or `config.json`.

</details>

---

## <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f4fa/512.gif" width="30" height="30" alt="tv"/> Channels the bot watches

### <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f3ac/512.gif" width="24" height="24" alt="movie"/> HINDI playlist
- Goldmines
- Box Movies
- South Dub Movies
- Pen Movies (latest 2025/2026 only)
- Ultra Movie Parlour (latest 2025/2026 only)
- Shemaroo Movies (latest 2025/2026 only)
- Goldmines Bollywood (latest 2025/2026 only)
- Rajshri (latest 2025/2026 only)
- RDC South Dubbed (latest 2025/2026 only)

> **No fake year:** a claimed 2025/2026 year is hidden until TMDB/Wikidata verifies the real film year. Real 2026 movies are shown first.

### <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f525/512.gif" width="24" height="24" alt="hollywood"/> Hollywood Hindi Dubbed playlist
- Hollywood English Movies Dubbed in Hindi
- Hollywood Express
- Hollywood Express - New
- Majestic Movies Hindi (newest premieres)
- Rising Nova Hindi (newest premieres)
- Rising Nova Premiere (newest premieres)

### <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f3ad/512.gif" width="24" height="24" alt="korean drama"/> Korean Drama seasons
- Korean drama channels

### <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f39e/512.gif" width="24" height="24" alt="seasons"/> Animation only
- Anime seasons (Admin)

---

## <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/2795/512.gif" width="30" height="30" alt="add"/> Add a new channel

### <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f4bb/512.gif" width="30" height="30" alt="app"/> Easy way — Admin app
1. Open **WatanFlix Admin**
2. **Channels** → paste channel link  
   `@handle` links work <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/2705/512.gif" width="24" height="24" alt="yes"/>
3. Choose playlist
4. **Save & Publish**

<img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f916/512.gif" width="24" height="24" alt="robot"/> Bot adds all full movies on the next run.

### <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/270d/512.gif" width="30" height="30" alt="write"/> By hand — `config.json`

```json
{
  "channelId": "UCxxxxxxxxxxxx",
  "name": "My Channel",
  "url": "https://www.youtube.com/@mychannel",
  "category": "Action",
  "playlist": "HINDI"
}
```

Then **Actions → Run workflow**, or wait ≤ 6 hours.

---

## <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f512/512.gif" width="30" height="30" alt="lock"/> Is this public repo safe?

<div align="center">

![Safe](https://img.shields.io/badge/Public-But_Safe-16a34a?style=for-the-badge)
![No Keys](https://img.shields.io/badge/Keys-Not_Here-e50914?style=for-the-badge)
![Private Code](https://img.shields.io/badge/App_Code-Private-000000?style=for-the-badge)

</div>

- <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/2705/512.gif" width="24" height="24" alt="yes"/> Only public info: names, public links, posters, playlists, settings.
- <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f512/512.gif" width="24" height="24" alt="key"/> **No passwords, API keys or tokens** — keys live in GitHub Secrets.
- <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f440/512.gif" width="24" height="24" alt="eyes"/> Others can read/copy the list. They **cannot change** WatanFlix.
- <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f512/512.gif" width="24" height="24" alt="lock"/> App code, Admin code and signing keys stay in **private** repos.

> <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f4a1/512.gif" width="24" height="24" alt="idea"/> Honest note: anyone can see which channels/movies are used.  
> That is normal for a free setup — it gives nobody control over the app.

---

## <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f4e6/512.gif" width="30" height="30" alt="files"/> Files in this repo

- <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f4da/512.gif" width="24" height="24" alt="file"/> `config.json` — Live list the app reads
- <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f916/512.gif" width="24" height="24" alt="robot"/> `bots/bot.py` — The bot — all bots in one file
- <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/23f0/512.gif" width="24" height="24" alt="clock"/> `.github/workflows/bots.yml` — Runs every 6 hours
- <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/2601/512.gif" width="24" height="24" alt="cloud"/> `cloudflare/` — Optional cache so the app loads fast
- <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/270d/512.gif" width="24" height="24" alt="notes"/> `SUPABASE_CLOUDFLARE_BACKUP.md` — Setup notes
- <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f4da/512.gif" width="24" height="24" alt="guide"/> `README.md` — This guide

---

## <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f4bb/512.gif" width="30" height="30" alt="computer"/> Run it yourself (optional)

```sh
python3 bots/bot.py --dry-run   # preview only, write nothing
python3 bots/bot.py             # apply to config.json
```

Options: `--config PATH` · `--skip-link-check`  
The file is rewritten only when something actually changed.

---

<div align="center">

<img src="https://capsule-render.vercel.app/api?type=waving&height=140&color=0:000000,50:e50914,100:1a0000&section=footer&animation=fadeIn" width="100%" alt="Footer wave"/>

### <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f3ac/512.gif" width="30" height="30" alt="movie"/> WatanFlix Bot — clean movies, real posters, perfect seasons, automatically.

![Made with](https://img.shields.io/badge/Made_with_Love_in_Afghanistan-e50914?style=for-the-badge)

</div>

---

## <img src="https://fonts.gstatic.com/s/e/notoemoji/latest/1f50e/512.gif" width="30" height="30" alt="find"/> Keywords / Find this repo easily

`watanflix` · `watanflix-bot` · `movie-bot` · `youtube-bot` · `hindi-dubbed-movies` · `hollywood-hindi-dubbed` · `pashto-dubbed` · `korean-drama` · `kdrama` · `anime-seasons` · `animation` · `tmdb` · `movie-poster` · `android-movie-app` · `github-actions` · `python-bot` · `config-json` · `free-movies` · `full-movies` · `surkh-play-config`

**Topics to set on GitHub:** `watanflix`, `movie-bot`, `youtube-bot`, `hindi-dubbed-movies`, `korean-drama`, `anime`, `animation`, `tmdb`, `android`, `github-actions`, `python`, `config`, `free-movies`, `pashto`, `kdrama`



## Telegram auto-post

Only **new** movies are posted automatically to [@watanflixaf](https://t.me/watanflixaf) — poster, name, year, category and the WatanFlix app link. Old movies are never posted (first run marks the existing catalogue as already posted, and posted IDs are tracked so nothing repeats).

Setup: create a bot with @BotFather, add it as admin to the channel, and add its token as the GitHub secret `TELEGRAM_BOT_TOKEN` (never put the token in the repo or chat).

## Facebook auto-post

One **new/latest** movie is posted automatically to the WatanFlix Facebook Page **5 times a day** (09:00, 12:00, 15:00, 18:00, 21:00 Asia/Kabul) — poster, name, year, category and the download link https://watanflix.pages.dev/. No hashtags. Posted movie IDs are tracked in `config.json` (`facebookPostedIds`) so nothing repeats, max 1 post per run.

Setup: add these GitHub repo secrets (Settings → Secrets and variables → Actions), never put them in the repo or chat:

- `FACEBOOK_PAGE_TOKEN` — Facebook Page access token
- `FACEBOOK_PAGE_ID` — numeric Facebook Page ID

Without the secrets the Facebook workflow skips safely and posts nothing. Preview locally: `python3 bots/facebook_bot.py --dry-run`
