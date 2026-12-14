# 🎬 WatanFlix Bot — Free Movie, Korean Drama & Anime Season Config for Android

**WatanFlix Bot** is a free, automatic **YouTube movie bot** and public **config.json** for the **WatanFlix Android movie app**. It finds **full Hindi dubbed movies**, **Hollywood Hindi dubbed movies**, **Pashto dubbed movies**, **Korean drama Hindi/Urdu dubbed full episodes**, and **anime / animation seasons** on public YouTube channels, then adds clean English names, real release year, **TMDB real posters**, hero/cast pictures, real categories, and perfect season → episode grouping — automatically every 6 hours with **GitHub Actions** and **Python**.

> 🔎 **Search keywords:** WatanFlix, WatanFlix Bot, free movie app config, Android movie app, Hindi dubbed movies, Hollywood Hindi dubbed, Pashto dubbed movies, Korean drama Hindi dubbed, K-drama full episodes, anime seasons, animation seasons, YouTube movie bot, auto upload bot, TMDB poster bot, movie poster API, GitHub Actions bot, Python bot, config.json, SurkhPlay config, mgmods786.

---

<div align="center">

<img src="https://capsule-render.vercel.app/api?type=waving&height=220&color=0:1a0000,50:e50914,100:000000&text=WatanFlix%20Bot&fontSize=64&fontColor=ffffff&fontAlignY=38&desc=Movies%20%E2%80%A2%20Korean%20Drama%20%E2%80%A2%20Animation%20%E2%80%A2%20Auto%20Updated&descAlignY=58&descSize=18&animation=fadeIn" width="100%" alt="WatanFlix Bot banner"/>

<a href="https://readme-typing-svg.demolab.com">
<img src="https://readme-typing-svg.demolab.com?font=Fira+Code&weight=700&size=22&pause=900&color=E50914&center=true&vCenter=true&width=760&lines=%F0%9F%8E%AC+Full+movies+only+%E2%80%94+never+shorts;%F0%9F%96%BC%EF%B8%8F+Real+poster+%E2%80%A2+real+hero+%E2%80%A2+real+year;%F0%9F%87%B0%F0%9F%87%B7+Korean+drama+seasons%2C+auto-grouped;%F0%9F%A4%96+Runs+every+6+hours+%E2%80%94+even+when+you+are+offline" alt="Animated typing text"/>
</a>

<br/>

![Bot](https://img.shields.io/badge/%F0%9F%A4%96_Bot-Runs_Every_6_Hours-e50914?style=for-the-badge)
![Movies](https://img.shields.io/badge/%F0%9F%8E%AC_Movies-Full_Only-000000?style=for-the-badge)
![Poster](https://img.shields.io/badge/%F0%9F%96%BC%EF%B8%8F_Poster-TMDB_Real-e50914?style=for-the-badge)
![Safe](https://img.shields.io/badge/%F0%9F%94%90_Secrets-None_Public-16a34a?style=for-the-badge)

<br/>

![Python](https://img.shields.io/badge/Python-3-3776AB?style=flat-square&logo=python&logoColor=white)
![GitHub Actions](https://img.shields.io/badge/GitHub_Actions-Auto_Run-2088FF?style=flat-square&logo=githubactions&logoColor=white)
![YouTube](https://img.shields.io/badge/YouTube-Public_Links-FF0000?style=flat-square&logo=youtube&logoColor=white)
![TMDB](https://img.shields.io/badge/TMDB-Poster_%2B_Hero-01B4E4?style=flat-square&logo=themoviedatabase&logoColor=white)
![Android](https://img.shields.io/badge/Android-WatanFlix_App-3DDC84?style=flat-square&logo=android&logoColor=white)

### ▶️ Public config for the **WatanFlix** Android movie app

**No app code. No movie files. No secrets.**  
Only a clean list of public video links — kept fresh by a bot.

</div>

---

## 🌟 What is this?

<table>
<tr>
<td width="50%" valign="top">

### 🤖 The Bot
One Python file: **`bots/bot.py`**  
Python 3, standard library only — nothing extra to install.

GitHub Actions runs it:
- ⏰ **Every 6 hours** automatically
- ▶️ Or by hand: **Actions → WatanFlix Bots → Run workflow**

</td>
<td width="50%" valign="top">

### 📱 The App
The WatanFlix app reads **`config.json`** and shows the movies.

✅ **No new APK needed for new movies** — only the list changes.

> 🎬 The bot never downloads a video.  
> It saves only the public YouTube link.  
> Playback happens from YouTube.

</td>
</tr>
</table>

<div align="center">

```mermaid
flowchart LR
    A["📺 YouTube Channels"] --> B["🤖 WatanFlix Bot"]
    B --> C["🧹 Clean Name + Year"]
    B --> D["🖼️ TMDB Poster + Hero"]
    B --> E["🇰🇷 Drama Seasons"]
    C --> F["📄 config.json"]
    D --> F
    E --> F
    F --> G["📱 WatanFlix App"]
```

</div>

---

## 🧩 Meet the bots

| | Bot | What it does |
|:--:|---|---|
| 📺 | **YouTube auto-upload** | Reads **all** videos from every channel and adds the full movies automatically. |
| ✍️ | **Clean name** | `Psycho (Hindi) \| Actors \| Watch Now #Goldmines` → **`Psycho`** |
| 📅 | **Real year** | Shows the year with the name — `Liger Pashto (2022)`. Never invented. |
| 🖼️ | **Real poster** | Real TMDB poster first, YouTube thumbnail as fallback. |
| 🌟 | **Hero / cast** | Hero name, real actor picture, cast — searchable in the app. |
| 🏷️ | **Real category** | Action, Comedy, Drama, Thriller, Horror, Romance, Crime… |
| 🇰🇷 | **Korean Drama** | Hindi/Urdu dubbed full episodes → drama → season → episode, in order. |
| 🎞️ | **All seasons** | Anime, drama and movie parts grouped into perfect seasons. |
| 💬 | **Subtitle** | Every video gets a subtitle setting (YouTube auto-captions). |
| 🔔 | **Notification** | New movies → one notification entry for app users. |
| 🔗 | **Broken-link checker** | Deleted/private on YouTube → **removed from app automatically**. |
| 🚫 | **Duplicate remover** | The same movie can **never** appear two times. |

---

## 📜 The rules

<table>
<tr>
<td width="50%" valign="top">

### ✅ Adds only
- 🎬 **Full movies** — longer than **60 minutes**
- 🇰🇷 Drama **full episodes** — at least **20 minutes**
- ▶️ Videos YouTube confirms are **playable**
- 🔤 Movies with a **clean English name**

</td>
<td width="50%" valign="top">

### ❌ Never adds
- 🚫 Shorts, clips, scenes, songs
- 🚫 Trailers, teasers, reviews, recaps
- 🚫 Fake, blank or picture-only videos
- 🚫 7–8 minute “movies”
- 🚫 The same movie a second time

</td>
</tr>
</table>

> ### 🛡️ Special protection
> - 🇦🇫 **Pashto Dubbed is never touched** — not deleted, not renamed, not deduped. Only the admin controls it.
> - 🆕 Movies sorted **latest first, oldest last**.
> - 🗑️ Channel deletes a video → bot deletes it from the app too.

---

## 🚫 No duplicates — 3 checks

<div align="center">

| 1️⃣ Video ID | 2️⃣ Link (URL) | 3️⃣ Real movie name |
|:---:|:---:|:---:|
| Same video = once | Same link = once | Same movie, any channel = once |

**Three channels upload “Psycho” → app shows ONE Psycho.** ✅

</div>

---

## 🖼️ TMDB — real poster, hero, year

<div align="center">

![TMDB](https://img.shields.io/badge/TMDB-Real_Poster-01B4E4?style=for-the-badge&logo=themoviedatabase&logoColor=white)
![Hero](https://img.shields.io/badge/Hero-Real_Picture-e50914?style=for-the-badge)
![No Fake](https://img.shields.io/badge/No_Fake_Posters-Ever-000000?style=for-the-badge)

</div>

1. 🔍 Bot searches TMDB with the clean name (+ year if known).
2. ✅ Accepts only a **confident** match — never a wrong poster.
3. 🖼️ No match → keeps the YouTube thumbnail. **No fake posters, ever.**
4. 🌐 No TMDB key → free **Wikipedia + Wikidata** fallback.

<details>
<summary><b>🔐 Secrets needed — names only, never values</b></summary>

<br/>

| Secret name | What it is | Required? |
|---|---|---|
| `TMDB_API_KEY` | Free TMDB API key (v3) | One of these two |
| `TMDB_ACCESS_TOKEN` | Free TMDB read token (v4) | One of these two |
| `SUPABASE_SERVICE_ROLE_KEY` | Publish list to Supabase too | Optional |

Add at: **Repo → Settings → Secrets and variables → Actions → New repository secret**  
⚠️ Never paste a key into chat, code, or `config.json`.

</details>

---

## 📺 Channels the bot watches

<div align="center">

| 🎬 Channel | 📂 Playlist in app |
|---|---|
| Goldmines | **HINDI** |
| Box Movies | **HINDI** |
| South Dub Movies | **HINDI** |
| Hollywood English Movies Dubbed in Hindi | **Hollywood Hindi Dubbed** |
| Hollywood Express | **Hollywood Hindi Dubbed** |
| Hollywood Express - New | **Hollywood Hindi Dubbed** |
| 🇰🇷 Korean drama channels | **Korean Drama** seasons |
| 🎞️ Anime seasons (Admin) | **Animation** only |

</div>

---

## ➕ Add a new channel

<table>
<tr>
<td width="50%" valign="top">

### 📱 Easy way — Admin app
1. Open **WatanFlix Admin**
2. **Channels** → paste channel link  
   `@handle` links work ✅
3. Choose playlist
4. **Save & Publish**

🤖 Bot adds all full movies on the next run.

</td>
<td width="50%" valign="top">

### ✍️ By hand — `config.json`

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

</td>
</tr>
</table>

---

## 🔐 Is this public repo safe?

<div align="center">

![Safe](https://img.shields.io/badge/%E2%9C%85_Public-But_Safe-16a34a?style=for-the-badge)
![No Keys](https://img.shields.io/badge/%F0%9F%94%91_Keys-Not_Here-e50914?style=for-the-badge)
![Private Code](https://img.shields.io/badge/App_Code-Private-000000?style=for-the-badge)

</div>

- ✅ Only public info: names, public links, posters, playlists, settings.
- 🔑 **No passwords, API keys or tokens** — keys live in GitHub Secrets.
- 👀 Others can read/copy the list. They **cannot change** WatanFlix.
- 🔒 App code, Admin code and signing keys stay in **private** repos.

> 💡 Honest note: anyone can see which channels/movies are used.  
> That is normal for a free setup — it gives nobody control over the app.

---

## 🗂️ Files in this repo

| File | What it is |
|---|---|
| 📄 `config.json` | Live list the app reads |
| 🤖 `bots/bot.py` | The bot — all bots in one file |
| ⏰ `.github/workflows/bots.yml` | Runs every 6 hours |
| ☁️ `cloudflare/` | Optional cache so the app loads fast |
| 📝 `SUPABASE_CLOUDFLARE_BACKUP.md` | Setup notes |
| 📖 `README.md` | This guide |

---

## 💻 Run it yourself (optional)

```sh
python3 bots/bot.py --dry-run   # preview only, write nothing
python3 bots/bot.py             # apply to config.json
```

Options: `--config PATH` · `--skip-link-check`  
The file is rewritten only when something actually changed.

---

<div align="center">

<img src="https://capsule-render.vercel.app/api?type=waving&height=140&color=0:000000,50:e50914,100:1a0000&section=footer&animation=fadeIn" width="100%" alt="Footer wave"/>

### 🎬 WatanFlix Bot — clean movies, real posters, perfect seasons, automatically.

![Made with](https://img.shields.io/badge/Made_with-%E2%9D%A4%EF%B8%8F_in_Afghanistan-e50914?style=for-the-badge)

</div>

---

## 🔎 Keywords / Find this repo easily

`watanflix` · `watanflix-bot` · `movie-bot` · `youtube-bot` · `hindi-dubbed-movies` · `hollywood-hindi-dubbed` · `pashto-dubbed` · `korean-drama` · `kdrama` · `anime-seasons` · `animation` · `tmdb` · `movie-poster` · `android-movie-app` · `github-actions` · `python-bot` · `config-json` · `free-movies` · `full-movies` · `surkh-play-config`

**Topics to set on GitHub:** `watanflix`, `movie-bot`, `youtube-bot`, `hindi-dubbed-movies`, `korean-drama`, `anime`, `animation`, `tmdb`, `android`, `github-actions`, `python`, `config`, `free-movies`, `pashto`, `kdrama`

