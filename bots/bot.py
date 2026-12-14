#!/usr/bin/env python3
"""WatanFlix config bots (stdlib only).

Metadata (real poster/year/hero/category) uses TMDB when a free key is
provided via env TMDB_API_KEY or TMDB_ACCESS_TOKEN (GitHub secrets);
with no key it falls back to the free no-key Wikipedia + Wikidata APIs,
and when neither finds a confident match the YouTube title/thumbnail
stay as-is. No key is ever stored in this repo or in config.json.

Run by .github/workflows/bots.yml every 6 hours (and manually).
It edits ../config.json in place, only writing when something changed.

Bots, in run order:
  1. YouTube auto-upload - fetch RSS for each config["youtubeChannels"]
     entry {channelId, name, category, playlist} and prepend new videos
     to config["videos"] (deduped by URL and by YouTube video id).
  2. Thumbnail bot       - fill a missing thumbnail on YouTube videos
     with https://i.ytimg.com/vi/<id>/hqdefault.jpg
  3. Subtitle bot        - make sure every video has "subtitleUrl";
     YouTube videos also get subtitles: "auto" (YouTube auto-captions)
     when no subtitles note is set yet.
  5. Broken-link checker - HEAD/GET-check direct mp4/hls/other links and
     thumbnails; YouTube links are checked via oEmbed, Telegram links
     are skipped. Only a definitive 404/410 acts: a dead direct-link
     video is removed, a dead YouTube video is marked broken: true, a
     dead thumbnail is cleared (or reset for YouTube). Timeouts, 403s,
     429s and 5xx are treated as "unknown" and change nothing, so a
     temporary outage or hotlink protection never deletes content.
  4. Notification bot    - if new videos survived the checks, prepend
     one entry to config["notifications"] (capped).
  9. Telegram bot        - post ONLY new movies (poster, name, year,
     category, app link) to @watanflixaf when TELEGRAM_BOT_TOKEN
     secret is set; posted IDs tracked, old catalogue never floods.

Usage:
  python3 bots/bot.py              # apply changes to config.json
  python3 bots/bot.py --dry-run    # print changes, write nothing
  python3 bots/bot.py --config /path/to/config.json --skip-link-check
"""

import argparse
import os
import time
from concurrent.futures import ThreadPoolExecutor
import copy
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

MAX_VIDEOS = 10000        # cap on config["videos"] (newest kept, see below)
MAX_NEW_PER_RUN = 10000   # backfill: all channel videos, not only new
MAX_PAGES_PER_CHANNEL = 1500  # 30 videos/page, early-stops when known
MIN_DURATION_SECONDS = 3600  # full movies only (>60 min); scenes/clips rejected
MAX_NOTIFICATIONS = 20    # cap on config["notifications"]
CURRENT_YEAR = datetime.now(timezone.utc).year
# "Latest" = this year + last year (2026 + 2025). Channels label old
# renamed movies "2026"/"New" all the time, so a claimed latest year
# is NEVER shown until TMDB/Wikidata verifies the real film year;
# until then it is kept only as hidden claimedYear (search hint).
LATEST_YEAR_MIN = CURRENT_YEAR - 1

# Official latest-movie channels (Bollywood + Hollywood Hindi dubbed).
# latestOnly: only the newest pages are scanned and, except for the
# Hollywood premiere channels (every upload is a new Hindi-dubbed
# premiere, titles carry no year), only full movies claiming a
# 2025/2026 year are accepted - so the old back catalogue of these
# studio channels never floods the app. The claimed year is stripped
# from the displayed title until metadata verifies it (no fake year);
# real 2026 movies get their year back from TMDB and, via the app's
# latest-banner year sort, are shown first.
LATEST_MOVIE_CHANNELS = [
    # Bollywood / Hindi (official studio/rights-holder channels)
    {"name": "Pen Movies", "url": "https://www.youtube.com/@penmovies",
     "channelId": "UC3ar28GS6o1p0m_wabfk2zw", "category": "Action",
     "playlist": "HINDI", "latestOnly": True, "maxPages": 12},
    {"name": "Ultra Movie Parlour",
     "url": "https://www.youtube.com/@ultramovieparlour",
     "channelId": "UCYauDsl-rswjQGpA0_-Z9Pw", "category": "Action",
     "playlist": "HINDI", "latestOnly": True, "maxPages": 8},
    {"name": "Shemaroo Movies",
     "url": "https://www.youtube.com/@shemaroomovies",
     "channelId": "UCBOmfqgTZi7yDp4-3Lr_3lA", "category": "Action",
     "playlist": "HINDI", "latestOnly": True, "maxPages": 6},
    {"name": "Goldmines Bollywood",
     "url": "https://www.youtube.com/@goldminesbollywood",
     "channelId": "UCOF23vGxkbhN4wl7ROrgXsA", "category": "Action",
     "playlist": "HINDI", "latestOnly": True, "maxPages": 6},
    {"name": "Rajshri", "url": "https://www.youtube.com/@rajshri",
     "channelId": "UCEKWXRsfUHkan-D_ljU8Asw", "category": "Drama",
     "playlist": "HINDI", "latestOnly": True, "maxPages": 6},
    {"name": "RDC South Dubbed",
     "url": "https://www.youtube.com/@rdcsouthdubbed",
     "channelId": "UCOOiD1QMZG8fwH9oGdGIuUQ", "category": "Action",
     "playlist": "HINDI", "latestOnly": True, "maxPages": 8},
    # Hollywood Hindi dubbed (licensed premiere channels)
    {"name": "Majestic Movies Hindi",
     "url": "https://www.youtube.com/@MajesticMoviesHindiOfficial",
     "channelId": "UCoW5h3YgntXgSi0S7hivtDA", "category": "Action",
     "playlist": "Hollywood Hindi Dubbed", "latestOnly": True,
     "premiere": True, "maxPages": 1},
    {"name": "Rising Nova Hindi",
     "url": "https://www.youtube.com/@RisingNovaHindi",
     "channelId": "UCZfLDmS1E0cq9_bhsg8X7Iw", "category": "Action",
     "playlist": "Hollywood Hindi Dubbed", "latestOnly": True,
     "premiere": True, "maxPages": 1},
    {"name": "Rising Nova Premiere",
     "url": "https://www.youtube.com/@RisingNovaPremiere",
     "channelId": "UCSAwCF_1A2p9IWq-4U1-D0w", "category": "Action",
     "playlist": "Hollywood Hindi Dubbed", "latestOnly": True,
     "premiere": True, "maxPages": 1},
]
METADATA_PER_RUN = 1500   # whole catalogue per run (TMDB key set)
METADATA_RETRY_DAYS = 30  # re-try a no-match movie after this long
HTTP_TIMEOUT = 10         # seconds, per request
MAX_FEED_BYTES = 8_000_000
USER_AGENT = "WatanFlixBot/1.0 (+https://github.com; config updater)"

YOUTUBE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{6,20}$")
CHANNEL_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")
YOUTUBE_URL_RES = [
    re.compile(r"(?:youtube\.com|youtube-nocookie\.com)/(?:watch\?[^#]*\bv=|shorts/|embed/|live/|v/)([A-Za-z0-9_-]{6,20})"),
    re.compile(r"youtu\.be/([A-Za-z0-9_-]{6,20})"),
]

ATOM = "{http://www.w3.org/2005/Atom}"
YT = "{http://www.youtube.com/xml/schemas/2015}"
MEDIA = "{http://search.yahoo.com/mrss/}"


def is_protected(video):
    """Pashto Dubbed movies are NEVER touched by any bot: no dedupe
    removal (even duplicates), no title/thumbnail/category/metadata
    change, no short/clip/fake filter, no broken-link auto-delete."""
    return isinstance(video, dict) and \
        str(video.get("playlist") or "").strip().lower() == "pashto dubbed"


def log(msg):
    print(f"[bot] {msg}", flush=True)


# ---------------------------------------------------------------- HTTP ---

def http_status(url, method="HEAD", range_get=False):
    """Return the HTTP status code, or None if the check is inconclusive
    (DNS failure, timeout, TLS error, ...). Never raises."""
    headers = {"User-Agent": USER_AGENT}
    if range_get:
        headers["Range"] = "bytes=0-0"
    req = urllib.request.Request(url, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as resp:
            if method == "GET":
                resp.read(1024)  # never download a whole video file
            return resp.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception:
        return None


def check_url(url, cache):
    """Status for a direct/thumbnail link: HEAD first, small ranged GET
    as fallback when HEAD is refused (403/405/501 are common on CDNs)."""
    if url in cache:
        return cache[url]
    status = http_status(url, "HEAD")
    if status in (403, 405, 501):
        get_status = http_status(url, "GET", range_get=True)
        if get_status is not None:
            status = get_status
    cache[url] = status
    return status


BROWSER_HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/126 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
    "Cookie": "CONSENT=YES+1",
}


def fetch_bytes(url, headers=None, data=None):
    req = urllib.request.Request(url, data=data,
                                 headers=headers or {"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as resp:
        return resp.read(MAX_FEED_BYTES + 1)


# -------------------------------------------------------------- YouTube ---

def youtube_video_id(url):
    if not isinstance(url, str):
        return None
    for pattern in YOUTUBE_URL_RES:
        m = pattern.search(url)
        if m:
            return m.group(1)
    return None


def youtube_thumbnail(video_id):
    return f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"  # maxres 404s on some videos (e.g. Liger)


def fetch_channel_videos(channel):
    """Return [{video_id, title, url, thumbnail}] newest-first from the
    channel's public RSS feed. No API key needed. Raises on failure."""
    channel_id = str(channel.get("channelId", "")).strip()
    if not CHANNEL_ID_RE.match(channel_id):
        raise ValueError(f"invalid channelId: {channel_id!r}")
    # A playlist id (PL...) works through the same feed endpoint.
    param = "playlist_id" if channel_id.startswith("PL") else "channel_id"
    feed_url = f"https://www.youtube.com/feeds/videos.xml?{param}={channel_id}"
    root = ET.fromstring(fetch_bytes(feed_url))

    videos = []
    for entry in root.findall(f"{ATOM}entry"):
        video_id = (entry.findtext(f"{YT}videoId") or "").strip()
        title = (entry.findtext(f"{ATOM}title") or "").strip()
        if not YOUTUBE_ID_RE.match(video_id) or not title:
            continue
        thumb = ""
        group = entry.find(f"{MEDIA}group")
        if group is not None:
            thumb_el = group.find(f"{MEDIA}thumbnail")
            if thumb_el is not None:
                thumb = (thumb_el.get("url") or "").strip()
        videos.append({
            "video_id": video_id,
            "title": title,
            "url": f"https://www.youtube.com/watch?v={video_id}",
            "thumbnail": thumb or youtube_thumbnail(video_id),
        })
    return videos



# ------------------------------------------------------- title cleaning ---

_CLIP_WORDS = re.compile(
    r"(#shorts?\b|\bshorts\b|\bclips?\b|\bscenes?\b|\bsongs?\b|"
    r"\btrailers?\b|\bteasers?\b|\bpromos?\b|\bstatus\b|\bwhatsapp\b|"
    r"\breels?\b|\bcompilation\b|\bjukebox\b|\bmashup\b|\bbest of\b|"
    r"\bback to back\b|\btribute\b|\bcomedy special\b|\bdialogues?\b|"
    r"\bbirthday special\b.*\bcomedy\b)", re.I)
_JUNK = re.compile(
    r"(watch now.*$|full movie.*$|hindi dubbed.*$|dubbed movie.*$|"
    r"on goldmines.*$|goldmines.*$|subscribe.*$)", re.I)


def clean_title(raw):
    """Real movie name only, English only.

    'Psycho (Hindi) | Udhayanidhi Stalin | Watch Now On #Goldmines'
    -> 'Psycho'.  Drops hashtags, emoji/non-English script, bracket
    tags like (Hindi)/(2024)/[HD], actor lists after | or -, and
    marketing tails. Returns '' if nothing English remains.
    """
    t = str(raw or "")
    t = re.sub(r"#(\w+)", r"\1", t)  # #Jackpot -> Jackpot (name!)
    # "Actor Birthday Special | Real Movie Name | ..." -> movie name
    parts = [x.strip() for x in t.split("|")]
    if len(parts) > 1 and re.search(r"birthday|special|presents", parts[0], re.I) \
            and parts[1] and not re.search(r"hindi|dubbed|movie", parts[1], re.I):
        t = parts[1]
    else:
        t = parts[0]                                 # actors / channel tail
    t = re.sub(r"\b(new released|new release|just released|superhit|"
               r"blockbuster|youtube|first time)\b", " ", t, flags=re.I)
    t = re.sub(r"\((?:[^)]*)\)", " ", t)            # (Hindi) (2024) ...
    t = re.sub(r"\[(?:[^\]]*)\]", " ", t)           # [HD] ...
    t = _JUNK.sub(" ", t)
    # "Movie Name - Actor, Actor" / "Movie Name : Hindi ..." tails
    t = re.split(r"\s[-–—:]\s", t)[0] if len(t.split()) > 2 else t
    t = re.sub(r"[^\x20-\x7E]", " ", t)              # English only
    t = re.sub(r"\b(Hindi|Dubbed|Movie|Full|HD|4K|1080p|720p|Watch|Now|"
               r"Goldmines|Official|Video|South|New|Special|Birthday|"
               r"Superhit|Blockbuster|Released|Release)\b", " ", t, flags=re.I)
    t = re.sub(r"[^A-Za-z0-9'&.:!?,/ -]", " ", t)
    t = re.sub(r"\s+", " ", t).strip(" -–—:|.,")
    return t[:80].strip()


_GENRES = [
    ("Horror", r"horror|bhoot|भूत|हॉरर|डरावन"),
    ("Thriller", r"thriller|suspense|murder mystery|थ्रिलर|सस्पेंस"),
    ("Comedy", r"comedy|funny|कॉमेडी|मज़ेदार|मजेदार|हंसी"),
    ("Romance", r"romantic|romance|love story|ishq|pyaar|mohabbat|रोमैंटिक|रोमांटिक|प्रेम"),
    ("Crime", r"crime|gangster|mafia|क्राइम|गैंगस्टर"),
    ("Action", r"action|fight|एक्शन|धमाकेदार|खतरनाक"),
    ("Drama", r"drama|family|parivar|ड्रामा|परिवार"),
]


def detect_genre(raw_title, fallback="Action"):
    """Real genre from title keywords (English + Hindi script)."""
    t = str(raw_title or "")
    for genre, pattern in _GENRES:
        if re.search(pattern, t, re.I):
            return genre
    return fallback or "Action"


def has_non_english_name(raw):
    """True when the movie name itself is in non-English script
    (e.g. Devanagari first segment) so no real English name exists."""
    first = str(raw or "").split("|")[0]
    return bool(re.search(r"[^\x00-\x7F]", first)) and \
        len(re.findall(r"[A-Za-z]{3,}", first)) <= 2


def extract_year(raw):
    m = re.search(r"\b(19\d{2}|20[0-2]\d)\b", str(raw or ""))
    return int(m.group(1)) if m else None


def title_with_year(title, year):
    title = clean_title(title)
    if not title:
        return ""
    if year and f"({year})" not in title:
        title = re.sub(rf"\b{year}\b", "", title).strip(" -")
        title = f"{title} ({year})"
    return title


def is_clip_title(raw):
    return bool(_CLIP_WORDS.search(str(raw or "")))


_GENERIC_TITLE_WORDS = {
    "indian", "south", "hollywood", "bollywood", "action", "thriller",
    "thrilller", "thirller", "suspense", "horror", "comedy", "drama",
    "romantic", "romance", "mystery", "family", "mass", "blockbuster",
    "superhit", "movie", "movies", "full", "new", "latest", "release",
    "released", "in", "the", "a", "an", "2025", "2026", "2027",
}


def clean_latest_title(title):
    """Cleaned title for a claimed-latest movie: bare claimed year and
    trailing genre/marketing words removed ('Surrender SUSPENSE
    THRILLER' -> 'Surrender', 'Will 2026 Indian' -> 'Will').
    Returns '' for generic-only titles with no real movie name
    ('2026 SUSPENSE THRILLER', 'Indian', 'Latest')."""
    t = clean_title(title)
    t = re.sub(r"\b(2025|2026|2027)\b", " ", t)
    t = re.sub(r"\s+", " ", t).strip(" -–—:|.,")
    words = t.split()
    while len(words) > 1 and \
            words[-1].lower().strip(".,'") in _GENERIC_TITLE_WORDS:
        words.pop()
    t = " ".join(words).strip(" -–—:|.,")
    if not t or all(w.lower().strip(".,'") in _GENERIC_TITLE_WORDS
                    for w in t.split()):
        return ""
    return t


_FAKE_WORDS = re.compile(
    r"(\bfake\b|\bprank\b|\breaction\b|\breview\b|\brecap\b|"
    r"explained|explanation|coming soon|\bannouncement\b|"
    r"\bgameplay\b|\bwalkthrough\b|\bblank\b|\btest video\b|"
    r"\bno audio\b|\bblack screen\b|\bwhite screen\b|"
    r"\bdeleted scene\b|\bbehind the scenes\b|\bmaking of\b)", re.I)


def is_real_movie_title(raw, cleaned=None):
    """Never fake/blank: cleaned name must exist, contain letters
    (or be a real numeric title like '96'), and not be a fake /
    reaction / recap / announcement video."""
    if _FAKE_WORDS.search(str(raw or "")):
        return False
    title = clean_title(cleaned if cleaned is not None else raw)
    if not title:
        return False
    letters = re.sub(r"[^A-Za-z]", "", title)
    if len(letters) >= 2:
        return True
    return bool(re.fullmatch(r"\d{1,4}", title.strip()))


def playable_oembed(video_id):
    """True only when YouTube oEmbed confirms the video exists and
    is embeddable/playable (200). Dead/private (401/404/410) and
    inconclusive answers both mean: do not add this run."""
    url = f"https://www.youtube.com/watch?v={video_id}"
    oembed = ("https://www.youtube.com/oembed?format=json&url="
              + urllib.parse.quote(url, safe=""))
    return check_url(oembed, {}) == 200


def parse_duration(text):
    """'1:23:45'/'12:34' -> seconds, else None."""
    m = re.fullmatch(r"(?:(\d+):)?(\d{1,2}):(\d{2})", str(text or "").strip())
    if not m:
        return None
    h, mi, sec = int(m.group(1) or 0), int(m.group(2)), int(m.group(3))
    return h * 3600 + mi * 60 + sec


def _walk(obj, key):
    if isinstance(obj, dict):
        if key in obj:
            yield obj[key]
        for v in obj.values():
            yield from _walk(v, key)
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk(v, key)


def _lockup_items(data):
    """Yield {video_id,title,duration} from lockupViewModel/videoRenderer."""
    seen = set()
    for lock in _walk(data, "lockupViewModel"):
        if not isinstance(lock, dict):
            continue
        vid = str(lock.get("contentId") or "")
        if lock.get("contentType") not in (None, "LOCKUP_CONTENT_TYPE_VIDEO"):
            continue
        if not YOUTUBE_ID_RE.match(vid) or vid in seen:
            continue
        title = ""
        meta = (lock.get("metadata") or {}).get("lockupMetadataViewModel") or {}
        title = str((meta.get("title") or {}).get("content") or "")
        duration = None
        for badge in _walk(lock, "thumbnailBadgeViewModel"):
            duration = parse_duration(badge.get("text"))
            if duration is not None:
                break
        seen.add(vid)
        yield {"video_id": vid, "title": title, "duration": duration}
    for rend in _walk(data, "videoRenderer"):
        if not isinstance(rend, dict):
            continue
        vid = str(rend.get("videoId") or "")
        if not YOUTUBE_ID_RE.match(vid) or vid in seen:
            continue
        runs = (rend.get("title") or {}).get("runs") or []
        title = "".join(str(r.get("text") or "") for r in runs)
        duration = parse_duration((rend.get("lengthText") or {}).get("simpleText"))
        seen.add(vid)
        yield {"video_id": vid, "title": title, "duration": duration}
    for rend in _walk(data, "playlistVideoRenderer"):
        if not isinstance(rend, dict):
            continue
        vid = str(rend.get("videoId") or "")
        if not YOUTUBE_ID_RE.match(vid) or vid in seen:
            continue
        runs = (rend.get("title") or {}).get("runs") or []
        title = "".join(str(r.get("text") or "") for r in runs)
        duration = parse_duration((rend.get("lengthText") or {}).get("simpleText"))
        seen.add(vid)
        yield {"video_id": vid, "title": title, "duration": duration}


def _continuation_token(data):
    for item in _walk(data, "continuationItemRenderer"):
        token = ((item.get("continuationEndpoint") or {})
                 .get("continuationCommand") or {}).get("token")
        if token:
            return token
    return None


def fetch_all_channel_videos(channel, known_ids=None):
    """ALL videos of a channel/playlist via the public Videos page +
    browse continuation pagination (RSS only has the latest ~15).
    Falls back to RSS on any failure. Strictly deduped by video id,
    Shorts/clips (<3 min or clip-like title) filtered out, titles
    cleaned to the real English movie name, maxres thumbnails."""
    channel_id = str(channel.get("channelId", "")).strip()
    if not CHANNEL_ID_RE.match(channel_id):
        raise ValueError(f"invalid channelId: {channel_id!r}")
    if channel_id.startswith("PL"):
        page_url = f"https://www.youtube.com/playlist?list={channel_id}"
    else:
        page_url = f"https://www.youtube.com/channel/{channel_id}/videos"
    try:
        html = fetch_bytes(page_url, headers=BROWSER_HEADERS).decode("utf-8", "ignore")
        m = re.search(r"var ytInitialData = (\{.*?\});</script>", html, re.S)
        if not m:
            raise ValueError("ytInitialData not found")
        data = json.loads(m.group(1))
        key_m = re.search(r'"INNERTUBE_API_KEY":"([^"]+)"', html)
        ver_m = re.search(r'"INNERTUBE_CLIENT_VERSION":"([^"]+)"', html)
        api_key = key_m.group(1) if key_m else ""
        client_ver = ver_m.group(1) if ver_m else "2.20250101.00.00"
    except Exception as e:
        log(f"WARN youtube: all-videos page failed ({e}); RSS fallback")
        return [] if channel.get("latestOnly") else \
            fetch_channel_videos(channel)

    items, seen_ids = [], set()
    filtered_ids = set()
    known_ids = set(known_ids or ())
    latest_only = bool(channel.get("latestOnly"))
    premiere = bool(channel.get("premiere"))
    max_pages = int(channel.get("maxPages") or MAX_PAGES_PER_CHANNEL)

    def collect(page_data):
        added = unknown = 0
        for item in _lockup_items(page_data):
            vid = item["video_id"]
            if vid in seen_ids:            # strict dedupe, never twice
                continue
            seen_ids.add(vid)
            if vid not in known_ids:
                unknown += 1
            if item["duration"] is not None and item["duration"] < MIN_DURATION_SECONDS:
                filtered_ids.add(vid)      # Short / clip
                continue
            if is_clip_title(item["title"]):
                filtered_ids.add(vid)
                continue
            if has_non_english_name(item["title"]):
                filtered_ids.add(vid)      # no real English movie name
                continue
            claimed_year = extract_year(item["title"])
            if latest_only and not premiere and not (
                    claimed_year and claimed_year >= LATEST_YEAR_MIN):
                # Not a claimed 2025/2026 movie: skip, but never mark
                # filtered (the same film may already be in the
                # catalogue from another channel and must stay).
                continue
            if claimed_year and claimed_year >= LATEST_YEAR_MIN:
                # No fake year: hide the claimed latest year until
                # TMDB/Wikidata verifies the real film year.
                year, title = None, clean_latest_title(item["title"])
            elif latest_only:
                year = claimed_year
                title = clean_latest_title(item["title"])
                if year and title:
                    title = f"{title} ({year})"
            else:
                year = claimed_year
                title = title_with_year(item["title"], year)
            if not title:
                filtered_ids.add(vid)
                continue
            items.append({
                "video_id": vid,
                "title": title,
                "year": year,
                **({"claimedYear": claimed_year}
                   if claimed_year and claimed_year >= LATEST_YEAR_MIN
                   else {}),
                "genre": detect_genre(item["title"],
                                      str(channel.get("category") or "Action")),
                "url": f"https://www.youtube.com/watch?v={vid}",
                "thumbnail": youtube_thumbnail(vid),
            })
            added += 1
        return added, unknown

    collect(data)
    token = _continuation_token(data)
    pages = 1
    known_pages = 0
    while token and api_key and pages < max_pages:
        body = json.dumps({
            "context": {"client": {"clientName": "WEB",
                                   "clientVersion": client_ver,
                                   "hl": "en", "gl": "US"}},
            "continuation": token,
        }).encode()
        page_data = None
        for attempt in range(3):
            try:
                raw = fetch_bytes(
                    f"https://www.youtube.com/youtubei/v1/browse?key={api_key}&prettyPrint=false",
                    headers={**BROWSER_HEADERS, "Content-Type": "application/json"},
                    data=body)
                page_data = json.loads(raw.decode("utf-8", "ignore"))
                break
            except Exception as e:
                log(f"WARN youtube: continuation page {pages + 1} "
                    f"attempt {attempt + 1} failed: {e}")
                time.sleep(2 * (attempt + 1))
        if page_data is None:
            break
        pages += 1
        _, unknown = collect(page_data)
        # Backfill done: stop after 3 straight pages with nothing new.
        known_pages = known_pages + 1 if unknown == 0 else 0
        if known_pages >= 3:
            log("youtube: 3 known pages in a row, backfill complete")
            break
        new_token = _continuation_token(page_data)
        if not new_token or new_token == token:
            break
        token = new_token
    log(f"youtube: fetched {len(items)} videos over {pages} page(s) "
        f"(shorts/clips filtered, deduped)")
    # Remember filtered ids so already-uploaded shorts/clips are removed.
    channel["_filteredIds"] = sorted(filtered_ids)
    if latest_only:
        return items  # RSS fallback has no duration filter; never use it
    return items if items else fetch_channel_videos(channel)


# ------------------------------------------------------------- metadata ---
# Real poster / year / hero (lead actor) / genre for each movie.
#   1. TMDB (https://www.themoviedb.org) when a free key is in env:
#      TMDB_API_KEY (v3 key) or TMDB_ACCESS_TOKEN (v4 read token).
#      Get one free: themoviedb.org -> Settings -> API. Store it only
#      as a GitHub Actions secret; never in this repo/config.
#   2. Free no-key fallback: Wikipedia search + Wikidata claims
#      (poster from the article image, cast/genre/year from claims,
#      hero picture from the actor's Wikidata image on Commons).
#   3. No confident match -> keep the YouTube title/thumbnail/genre.
# Matching is conservative: exact movie name + film + (Indian/language
# context or matching year or a unique candidate), so e.g. the Tamil
# "Psycho" (2020) never gets Hitchcock's 1960 poster/hero.

_GENRE_MAP = {
    "action": "Action", "comedy": "Comedy", "drama": "Drama",
    "horror": "Horror", "thriller": "Thriller", "romance": "Romance",
    "crime": "Crime", "adventure": "Adventure", "fantasy": "Fantasy",
    "science fiction": "Sci-Fi", "sci-fi": "Sci-Fi",
    "mystery": "Mystery", "family": "Family", "animation": "Animation",
    "war": "War", "western": "Western", "history": "History",
    "biographical": "Biography", "biography": "Biography",
    "musical": "Musical", "sport": "Sport", "sports": "Sport",
    "soundtrack": "Musical", "spy": "Thriller", "gangster": "Crime",
    "heroic bloodshed": "Crime", "ghost": "Horror", "slasher": "Horror",
    "masala": "Action", "political": "Drama", "epic": "Adventure",
    "speculative fiction": "Sci-Fi", "children's": "Family",
    "superhero": "Action", "martial arts": "Action",
    "psychological horror": "Horror", "psychological thriller": "Thriller",
    "romantic comedy": "Comedy", "romantic drama": "Romance",
    "action thriller": "Action", "action comedy": "Comedy",
    "crime thriller": "Crime", "crime drama": "Crime",
    "comedy drama": "Comedy", "drama film": "Drama",
}


def map_genre(label):
    g = re.sub(r"\s+film$", "", str(label or "").strip().lower())
    if g in _GENRE_MAP:
        return _GENRE_MAP[g]
    for key, value in _GENRE_MAP.items():
        if key in g:
            return value
    return g.title() if g else ""


def _norm_name(name):
    return re.sub(r"[^a-z0-9]", "", clean_title(name).lower())


def _http_json(url, headers=None):
    # Polite retry on 429/5xx (Wikipedia/Wikidata/TMDB rate limits).
    for attempt in range(4):
        req = urllib.request.Request(
            url, headers=headers or {"User-Agent": USER_AGENT,
                                     "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as resp:
                return json.loads(
                    resp.read(MAX_FEED_BYTES).decode("utf-8", "ignore"))
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503) or attempt == 3:
                raise
            time.sleep(3 * (attempt + 1) ** 2)
    raise RuntimeError("unreachable")


def _claim_values(entity, prop):
    out = []
    for claim in (entity.get("claims") or {}).get(prop) or []:
        value = ((claim.get("mainsnak") or {}).get("datavalue") or {}).get("value")
        if value is not None:
            ordinal = None
            for qual in (claim.get("qualifiers") or {}).get("P1545") or []:
                ordinal = ((qual.get("datavalue") or {}).get("value"))
            out.append((ordinal, value))
    return out


def _wd_entities(ids, props="claims|labels|descriptions"):
    ids = [i for i in dict.fromkeys(ids) if i][:50]
    if not ids:
        return {}
    url = ("https://www.wikidata.org/w/api.php?action=wbgetentities"
           "&format=json&languages=en&props=" + props +
           "&ids=" + "|".join(ids))
    return _http_json(url).get("entities") or {}


def _wd_label(entity):
    return str(((entity.get("labels") or {}).get("en") or {}).get("value") or "")


def _commons_image(filename, width=400):
    """Direct upload.wikimedia.org URL for a Commons/Wikipedia file."""
    if not filename:
        return ""
    name = str(filename).replace(" ", "_")
    for host in ("en.wikipedia.org", "commons.wikimedia.org"):
        try:
            url = (f"https://{host}/w/api.php?action=query&format=json"
                   "&prop=imageinfo&iiprop=url&iiurlwidth=" + str(width) +
                   "&titles=" + urllib.parse.quote("File:" + name))
            pages = (_http_json(url).get("query") or {}).get("pages") or {}
            for page in pages.values():
                info = (page.get("imageinfo") or [{}])[0]
                thumb = str(info.get("thumburl") or info.get("url") or "")
                if thumb.startswith(("https://upload.wikimedia.org/",
                                     "https://thumb.wikimedia.org/")):
                    return thumb.split("?")[0]
        except Exception:
            continue
    return ""


_INDIAN_CONTEXT = re.compile(
    r"\b(indian|india|tamil|telugu|hindi|kannada|malayalam|bengali|"
    r"punjabi|marathi|gujarati|odia|assamese|bollywood|kollywood|"
    r"tollywood|sandalwood|mollywood)\b", re.I)



def _infobox_cast(page_title):
    """Lead cast in billing order from the article infobox
    `starring =` field (Wikidata P161 order is unreliable)."""
    try:
        url = ("https://en.wikipedia.org/w/api.php?action=parse&format=json"
               "&prop=wikitext&section=0&page=" +
               urllib.parse.quote(page_title))
        wikitext = (_http_json(url).get("parse") or {}).get("wikitext") or {}
        text = str(wikitext.get("*") or "")
    except Exception:
        return []
    m = re.search(r"\|\s*starring\s*=\s*(.+?)(?:\n\||\n\}\})",
                  text, re.S | re.I)
    if not m:
        return []
    raw = m.group(1)
    raw = re.sub(r"\{\{\s*(?:plainlist|ubl|unbulleted list)\s*\|?",
                 "", raw, flags=re.I)
    # Protect [[target|display]] links from the | split below.
    raw = re.sub(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]",
                 lambda mm: "\x00" + (mm.group(2) or mm.group(1)) + "\x00",
                 raw)
    names = []
    for part in re.split(r"<br\s*/?>|\n|\|", raw):
        part = part.strip(" *\t{}")
        link = re.search(r"\x00([^\x00]+)\x00", part)
        if link:
            name = link.group(1).strip()
        else:
            name = re.sub(r"\{\{[^}]*\}\}", "", part).strip()
        name = re.sub(r"\s+", " ", name).strip(" ,")
        if name and len(name) <= 60 and name not in names and \
                not re.search(r"\d{4}|ref|http", name, re.I):
            names.append(name)
    return names[:5]


def _actor_image(name):
    """Real actor picture: Wikipedia page image for the actor."""
    if not name:
        return ""
    try:
        url = ("https://en.wikipedia.org/w/api.php?action=query&format=json"
               "&prop=pageimages&piprop=thumbnail&pithumbsize=300&titles=" +
               urllib.parse.quote(name))
        pages = (_http_json(url).get("query") or {}).get("pages") or {}
        for page in pages.values():
            thumb = str((page.get("thumbnail") or {}).get("source") or "")
            if thumb.startswith(("https://upload.wikimedia.org/",
                                 "https://thumb.wikimedia.org/")):
                return thumb.split("?")[0]
    except Exception:
        pass
    return ""


def wikidata_metadata(title, year):
    """Free no-key lookup. Returns dict or None (no confident match)."""
    name = clean_title(title)
    if not name:
        return None
    queries = [f"{name} film"]
    if year:
        queries.insert(0, f"{name} {year} film")
    candidates = {}
    for query in queries:
        url = ("https://en.wikipedia.org/w/api.php?action=query&format=json"
               "&list=search&srlimit=8&srsearch=" +
               urllib.parse.quote(query))
        for hit in (_http_json(url).get("query") or {}).get("search") or []:
            page_title = str(hit.get("title") or "")
            base = re.sub(r"\s*\([^)]*\)\s*$", "", page_title)
            if _norm_name(base) != _norm_name(name):
                continue
            candidates.setdefault(page_title, hit)
    if not candidates:
        return None
    # Page props: wikibase item + poster file + short description.
    url = ("https://en.wikipedia.org/w/api.php?action=query&format=json"
           "&prop=pageprops&titles=" +
           urllib.parse.quote("|".join(list(candidates)[:20])))
    pages = (_http_json(url).get("query") or {}).get("pages") or {}
    scored = []
    for page in pages.values():
        props = page.get("pageprops") or {}
        page_title = str(page.get("title") or "")
        desc = str(props.get("wikibase-shortdesc") or "")
        snippet = re.sub(r"<[^>]+>", " ",
                         str((candidates.get(page_title) or {})
                             .get("snippet") or ""))
        desc = desc + " " + snippet
        if "film" not in desc.lower() and "film" not in page_title.lower():
            continue
        score = 0
        if _INDIAN_CONTEXT.search(desc):
            score += 4
        page_year = extract_year(page_title) or extract_year(desc)
        if year and page_year:
            diff = abs(page_year - year)
            # Dubbed-release years in titles are unreliable, but a
            # same-name film decades away is a different movie.
            score += 4 if diff <= 1 else 3 if diff <= 3 else \
                1 if diff <= 5 else -6 if diff > 8 else 0
        if "(" not in page_title:
            score += 1
        scored.append((score, page_year, page_title, props))
    if not scored:
        return None
    scored.sort(key=lambda s: -s[0])
    best = scored[0]
    # Confident only: clear winner (Indian/language context and/or
    # year proximity), or a single exact-film candidate overall.
    if len(scored) > 1 and (best[0] < 4 or best[0] <= scored[1][0]):
        return None
    _, page_year, page_title, props = best
    qid = str(props.get("wikibase_item") or "")
    meta = {"source": "wikidata", "id": qid or page_title,
            "title": clean_title(page_title), "year": page_year,
            "poster": _commons_image(props.get("page_image"), 500)}
    if qid:
        entity = _wd_entities([qid]).get(qid) or {}
        years = [extract_year(str(v.get("time") or ""))
                 for _, v in _claim_values(entity, "P577")
                 if isinstance(v, dict)]
        years = [y for y in years if y]
        if years:
            meta["year"] = min(years)
        genre_ids = [v.get("id") for _, v in _claim_values(entity, "P136")
                     if isinstance(v, dict) and v.get("id")]
        cast_claims = [(o, v.get("id")) for o, v in
                       _claim_values(entity, "P161")
                       if isinstance(v, dict) and v.get("id")]
        cast_claims.sort(key=lambda c: (int(c[0]) if str(c[0]).isdigit()
                                        else 999))
        cast_ids = [cid for _, cid in cast_claims[:5]]
        related = _wd_entities(genre_ids[:3] + cast_ids)
        genres = [map_genre(_wd_label(related[g])) for g in genre_ids[:3]
                  if g in related]
        meta["genre"] = next((g for g in genres if g), "")
        cast = [_wd_label(related[c]) for c in cast_ids if c in related]
        meta["cast"] = [c for c in cast if c]
        if meta["cast"]:
            meta["hero"] = meta["cast"][0]
            hero_entity = related.get(cast_ids[0]) or {}
            images = [v for _, v in _claim_values(hero_entity, "P18")
                      if isinstance(v, str)]
            if images:
                meta["heroImage"] = _commons_image(images[0], 300)
        if not meta["poster"]:
            images = [v for _, v in _claim_values(entity, "P18")
                      if isinstance(v, str)]
            if images:
                meta["poster"] = _commons_image(images[0], 500)
    infobox_cast = _infobox_cast(page_title)
    if infobox_cast:
        if meta.get("hero") != infobox_cast[0]:
            meta.pop("heroImage", None)
        meta["cast"] = infobox_cast
        meta["hero"] = infobox_cast[0]
    if meta.get("hero") and not meta.get("heroImage"):
        meta["heroImage"] = _actor_image(meta["hero"])
    return meta


def tmdb_metadata(title, year):
    """TMDB lookup; only called when TMDB_API_KEY/TMDB_ACCESS_TOKEN set."""
    name = clean_title(title)
    api_key = os.environ.get("TMDB_API_KEY", "").strip()
    token = os.environ.get("TMDB_ACCESS_TOKEN", "").strip()
    if not name or not (api_key or token):
        return None
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    def api(path, params):
        if api_key and not token:
            params = {**params, "api_key": api_key}
        return _http_json("https://api.themoviedb.org/3" + path + "?" +
                          urllib.parse.urlencode(params), headers)

    # Search variants: strip actor possessive ("Vijay Antony's X")
    # and marketing tails ("X Indian Action In", "X Action Dub").
    variants = [name]
    v = re.sub(r"^[A-Za-z .]+?'s\s+", "", name)
    v = re.sub(r"\b(Indian|Action|Adventure|Comedy|Drama|Horror|"
               r"Thriller|Romance|Dub|In)\b\s*$", "", v, flags=re.I)
    v = re.sub(r"\s+", " ", v).strip()
    if v and v.lower() != name.lower():
        variants.append(v)
    results, seen_ids = [], set()
    for variant in variants:
        for params in ([{"query": variant, "include_adult": "false",
                         "year": year}] if year else []) + \
                [{"query": variant, "include_adult": "false"}]:
            for r in api("/search/movie", params).get("results") or []:
                if r.get("id") not in seen_ids:
                    seen_ids.add(r.get("id")); results.append(r)
            if results:
                break
    best, best_score = None, -1
    for r in results[:10]:
        score = 0
        titles = [_norm_name(r.get("title")),
                  _norm_name(r.get("original_title"))]
        if any(t == _norm_name(v) for t in titles for v in variants):
            score += 4
        else:
            # Fuzzy: most title words shared (renamed dubbed titles).
            words = set(_norm_name(variants[-1]).split())
            for t in titles:
                tw = set(t.split())
                if words and tw and len(words & tw) / max(len(words), len(tw)) >= 0.75:
                    score += 3
                    break
        r_year = extract_year(r.get("release_date"))
        if year and r_year == year:
            score += 3
        elif year and r_year:
            score -= 1
        if str(r.get("original_language") or "") in (
                "hi", "ta", "te", "kn", "ml", "bn", "pa", "mr"):
            score += 2
        if score > best_score:
            best, best_score = r, score
    if not best or best_score < 4:
        return None
    detail = api(f"/movie/{best['id']}",
                 {"append_to_response": "credits"})
    cast = [c for c in (detail.get("credits") or {}).get("cast") or []
            if c.get("name")][:5]
    meta = {
        "source": "tmdb", "id": str(detail.get("id") or best["id"]),
        "title": clean_title(detail.get("title") or name),
        "year": extract_year(detail.get("release_date")),
        "poster": ("https://image.tmdb.org/t/p/w500" + detail["poster_path"]
                   if detail.get("poster_path") else ""),
        "genre": map_genre(((detail.get("genres") or [{}])[0]).get("name")),
        "cast": [str(c["name"]) for c in cast],
    }
    if cast:
        meta["hero"] = str(cast[0]["name"])
        if cast[0].get("profile_path"):
            meta["heroImage"] = ("https://image.tmdb.org/t/p/w185" +
                                 cast[0]["profile_path"])
    return meta


def fetch_metadata(title, year):
    """TMDB first (when key set), else free Wikipedia/Wikidata."""
    title = re.sub(r"\b(Pashto|Urdu|Hindi|Dubbed)\b", " ",
                   str(title or ""), flags=re.I)
    if os.environ.get("TMDB_API_KEY") or os.environ.get("TMDB_ACCESS_TOKEN"):
        try:
            meta = tmdb_metadata(title, year)
            if meta:
                return meta
        except Exception as e:
            log(f"WARN metadata: TMDB failed for {title!r}: {e}")
    return wikidata_metadata(title, year)


def bot_metadata(config, changes, limit=METADATA_PER_RUN):
    """Bot 6: real poster/year/hero/category. Fallback = YouTube data
    already on the video. Enriched movies are marked metadataSource so
    they are never re-fetched; no-match movies retry after 30 days."""
    today = datetime.now(timezone.utc).date()
    todo = []
    for video in config["videos"]:
        if not isinstance(video, dict) or is_protected(video) or \
                not youtube_video_id(video.get("url", "")):
            continue
        has_tmdb = bool(os.environ.get("TMDB_API_KEY") or
                        os.environ.get("TMDB_ACCESS_TOKEN"))
        if video.get("metadataSource") == "tmdb":
            continue
        if video.get("metadataSource") and not has_tmdb:
            continue
        # A Wikipedia-era check must not block TMDB: only a check made
        # WITH TMDB counts towards the 30-day no-match retry wait.
        if not has_tmdb or video.get("metadataCheckedSource") == "tmdb":
            checked = str(video.get("metadataCheckedAt") or "")[:10]
            try:
                checked_date = datetime.strptime(checked, "%Y-%m-%d").date()
                if (today - checked_date).days < METADATA_RETRY_DAYS and not os.environ.get("FORCE_METADATA"):
                    continue
            except ValueError:
                pass
        todo.append(video)
        if len(todo) >= limit:
            break
    if not todo:
        log("metadata: nothing to enrich")
        return
    source = "TMDB" if (os.environ.get("TMDB_API_KEY") or
                        os.environ.get("TMDB_ACCESS_TOKEN")) \
        else "Wikipedia/Wikidata (free, no key)"
    log(f"metadata: enriching {len(todo)} movie(s) via {source}")

    def work(video):
        # claimedYear is only a search hint; the verified meta year
        # (real film year) is what gets displayed.
        year = video.get("year") or video.get("claimedYear") or \
            extract_year(video.get("title", ""))
        try:
            return video, fetch_metadata(video.get("title", ""), year), False
        except Exception as e:
            log(f"WARN metadata: {video.get('title')!r} failed: {e}")
            return video, None, True  # transient: retry next run

    enriched = 0
    with ThreadPoolExecutor(max_workers=4) as pool:
        for video, meta, failed in pool.map(work, todo):
            if failed:
                continue
            if not meta or not (meta.get("hero") or meta.get("genre")):
                # No hero and no genre: too weak to trust (wrong-film
                # risk) - keep YouTube data, retry in 30 days.
                video["metadataCheckedAt"] = today.isoformat()
                video["metadataCheckedSource"] = meta["source"] if meta else (
                    "tmdb" if (os.environ.get("TMDB_API_KEY") or
                               os.environ.get("TMDB_ACCESS_TOKEN"))
                    else "wikidata")
                continue
            enriched += 1
            video["metadataSource"] = meta["source"]
            video["metadataId"] = meta.get("id", "")
            video.pop("metadataCheckedAt", None)
            if meta.get("year"):
                video["year"] = int(meta["year"])
                video.pop("claimedYear", None)
            title = title_with_year(meta.get("title") or video["title"],
                                    video.get("year"))
            if title:
                video["title"] = title
            if meta.get("poster"):
                video["thumbnail"] = meta["poster"]
            if meta.get("genre"):
                video["category"] = meta["genre"]
                cats = config.get("categories")
                if isinstance(cats, list) and meta["genre"] not in cats:
                    cats.append(meta["genre"])
            if meta.get("hero"):
                video["hero"] = meta["hero"]
            if meta.get("heroImage"):
                video["heroImage"] = meta["heroImage"]
            if meta.get("cast"):
                video["cast"] = meta["cast"]
            changes.append(
                f"metadata[{meta['source']}]: {video['title']!r} "
                f"hero={video.get('hero', '-')} "
                f"genre={video.get('category', '-')} "
                f"poster={'yes' if meta.get('poster') else 'youtube'}")
    log(f"metadata: enriched {enriched}/{len(todo)} "
        f"(rest keep YouTube title/thumbnail)")
    # Real names can reveal duplicates the raw titles hid
    # (e.g. 'Seethakaathi (2022)' + 'Seethakaathi' -> one movie).
    seen, deduped = set(), []
    for video in config["videos"]:
        key = _norm_name(video.get("title", "")) if isinstance(video, dict) else ""
        if key and not is_protected(video) and \
                youtube_video_id(video.get("url", "")) and key in seen:
            changes.append(f"dedupe: removed same movie {video.get('title')!r}")
            continue
        if key:
            seen.add(key)
        deduped.append(video)
    config["videos"] = deduped


# ------------------------------------------------------- Korean drama --
KOREAN_DRAMA_CHANNELS = [
    {"name": "Korean Crazy Drama", "handle": "@KoreanCrazyDrama",
     "channelId": "UCKra4xrZaDg74Vph3fbxPIQ"},
    {"name": "Dubbing House India", "handle": "@DubbingHouseIndia",
     "channelId": "UCSZSqj-HrTxRKrj-lNkVWcw"},
    {"name": "F Now Officials", "handle": "@fnowofficials",
     "channelId": "UCYFIQNsPhE2v2HtuKd4VyuQ"},
    {"name": "Korean Drama World", "handle": "@KoreanDramaWorld-b5k",
     "channelId": "UCR4yxnIoyD8b5YRvKP1phcA"},
    {"name": "Korean Web Drama", "handle": "@KoreanWebDrama",
     "channelId": "UCBPS7qaQi0Qq_3RPYTTf0YA"},
    {"name": "KahaniVerse", "handle": "@KahaniVerse-g8i",
     "channelId": "UC1EIdVXSjmoaYZuifze_5KA"},
    {"name": "KdramaCove", "handle": "@KdramaCove1",
     "channelId": "UCI4NL9PK6YttxQtMc9lHtKQ"},
]

# Complete-season YouTube playlists (public). Channel Videos pages
# hide unlisted playlist episodes, so playlists are fetched directly.
# kind: korean -> koreanDramaSeasons, anime -> animeSeasons (Animation).
# season None = read SxxExx / Season N from each title.
SEASON_PLAYLISTS = [
    # Korean drama, Hindi/Urdu dubbed, full episodes
    {"kind": "korean", "name": "Welcome to Waikiki", "season": 1,
     "playlistId": "PLtUSP1qmJLD5CbLTOHzLfofk84Q-zPD70"},
    {"kind": "korean", "name": "Clean with Passion for Now", "season": 1,
     "playlistId": "PLmbi06U7SLozYRwspwQ_05A2qfS6DD87J"},
    {"kind": "korean", "name": "Crazy Love", "season": 1,
     "playlistId": "PLOtTaNLXjLqWIp2LPAMXgP0Oj3uLs5MRm"},
    {"kind": "korean", "name": "My Love From The Star", "season": 1,
     "playlistId": "PLOtTaNLXjLqU1prGJ4j8c-u0BeBNiEXTC"},
    {"kind": "korean", "name": "Destined With You", "season": 1,
     "playlistId": "PLaC1dFhk-cxVxHfpCSsoExRcvSc-B7S2-"},
    {"kind": "korean", "name": "Rain or Shine", "season": 1,
     "playlistId": "PLdF89bK-aBHhJbA8aWFdRXpC_zI-1GKbV"},
    # Anime, official Muse India Hindi dub (region may block fetch/play)
    {"kind": "anime", "name": "Fairy Tail", "season": None,
     "playlistId": "PLpm1VVK4UL1527GtQ-Un5MCIQ7HX8DhoH"},
    {"kind": "anime", "name": "I Parry Everything", "season": 1,
     "playlistId": "PLpm1VVK4UL16-iDOlu33co3uSs1DyMNLN"},
    {"kind": "anime", "name": "Tokyo Revengers", "season": 1,
     "playlistId": "PLpm1VVK4UL16O9kFPHnb5CLsN2YEpVfRE"},
    {"kind": "anime", "name": "Mushoku Tensei", "season": 1,
     "playlistId": "PLpm1VVK4UL17_GoSaunqB9MFvvES607w7"},
    {"kind": "anime", "name": "The 100 Girlfriends Hindi Dubbed",
     "season": 1, "playlistId": "PLpm1VVK4UL16_x2orxkJgEQ-XPSXN6A6d"},
    # Anime, official Muse Asia English sub
    {"kind": "anime", "name": "JoJo's Bizarre Adventure", "season": 1,
     "playlistId": "PLwLSw1_eDZl0CVpnjetepbYfC4ZuePqo6"},
    {"kind": "anime", "name": "Zom 100", "season": 1,
     "playlistId": "PLwLSw1_eDZl0cJyc_zkaS2wgBge7kdPcF"},
    {"kind": "anime", "name": "Re:ZERO", "season": 2,
     "playlistId": "PLwLSw1_eDZl2vNHSDbAPDD-nel6lYx7kR"},
    {"kind": "anime", "name": "Iroduku", "season": 1,
     "playlistId": "PLwLSw1_eDZl0RAmNIrodPyAf8t3iNWd0q"},
]
_EP_BAD = re.compile(
    r"#shorts|\b(shorts?|trailer|teaser|review|ost|behind|moments?|"
    r"funny|clip|scene|song|promo|announcement|coming soon|live stream|"
    r"explained|explanation|recap|chinese|novel|audiobook)\b",
    re.I)
_EP_RE = re.compile(
    r"^(.+?)\s+(?:season\s*(\d+)\s*)?(?:episode|ep\.?)\s*[-:]?\s*(\d+)\b",
    re.I)
_SXE_RE = re.compile(r"^(.+?)\s+s(\d+)\s*e(\d+)\b", re.I)


def parse_drama_episode(title):
    """(drama name, season, episode) for a Hindi/Urdu dubbed full
    episode title, else None. Shorts/trailers/reviews rejected."""
    t = str(title or "").strip()
    if _EP_BAD.search(t):
        return None
    if not re.search(r"\b(hindi|urdu)\b", t, re.I):
        return None
    if re.search(r"\b(?:episode|ep\.?)\s*\d+\s*(?:&|-|to)\s*\d+\b", t, re.I):
        return None  # combined episodes are not a single full episode
    for segment in t.split("|"):
        seg = re.sub(r"#\w+", " ", segment).strip(" -–—")
        m = _EP_RE.match(seg) or _SXE_RE.match(seg)
        if not m:
            continue
        name = re.sub(r"[^\w\s'&.:-]", " ", m.group(1), flags=re.UNICODE)
        name = re.sub(r"\s+", " ", name).strip(" -–—:\"'")
        name = re.sub(r"\b(new|latest)\s+(chinese|korean)\s+drama\b", "",
                      name, flags=re.I).strip(" -–—")
        if len(name) < 2 or has_non_english_name(name):
            continue
        return name.title() if name.isupper() else name, \
            int(m.group(2) or 1), int(m.group(3))
    return None


def fetch_channel_raw(channel, known_ids, max_pages=MAX_PAGES_PER_CHANNEL):
    """All channel videos (id/title/duration), paginated like the
    movie backfill, no movie filters applied."""
    channel_id = str(channel.get("channelId", "")).strip()
    handle = str(channel.get("handle", "")).strip()
    if channel_id:
        page_url = f"https://www.youtube.com/channel/{channel_id}/videos"
    else:
        page_url = f"https://www.youtube.com/{handle}/videos"
    html = fetch_bytes(page_url, headers=BROWSER_HEADERS).decode(
        "utf-8", "ignore")
    m = re.search(r"var ytInitialData = (\{.*?\});</script>", html, re.S)
    if not m:
        raise ValueError("ytInitialData not found")
    data = json.loads(m.group(1))
    key_m = re.search(r'"INNERTUBE_API_KEY":"([^"]+)"', html)
    ver_m = re.search(r'"INNERTUBE_CLIENT_VERSION":"([^"]+)"', html)
    api_key = key_m.group(1) if key_m else ""
    client_ver = ver_m.group(1) if ver_m else "2.20250101.00.00"
    items, seen = [], set()

    def collect(page_data):
        unknown = 0
        for item in _lockup_items(page_data):
            vid = item["video_id"]
            if vid in seen:
                continue
            seen.add(vid)
            items.append(item)
            if vid not in known_ids:
                unknown += 1
        return unknown

    collect(data)
    token = _continuation_token(data)
    pages, known_pages = 1, 0
    while token and api_key and pages < max_pages:
        body = json.dumps({
            "context": {"client": {"clientName": "WEB",
                                   "clientVersion": client_ver,
                                   "hl": "en", "gl": "US"}},
            "continuation": token}).encode()
        page_data = None
        for attempt in range(3):
            try:
                raw = fetch_bytes(
                    "https://www.youtube.com/youtubei/v1/browse"
                    f"?key={api_key}&prettyPrint=false",
                    headers={**BROWSER_HEADERS,
                             "Content-Type": "application/json"},
                    data=body)
                page_data = json.loads(raw.decode("utf-8", "ignore"))
                break
            except Exception as e:
                log(f"WARN korean: page {pages + 1} attempt "
                    f"{attempt + 1} failed: {e}")
                time.sleep(2 * (attempt + 1))
        if page_data is None:
            break
        pages += 1
        unknown = collect(page_data)
        known_pages = known_pages + 1 if unknown == 0 else 0
        if known_pages >= 3:
            break
        new_token = _continuation_token(page_data)
        if not new_token or new_token == token:
            break
        token = new_token
    log(f"korean: {channel.get('name')} fetched {len(items)} videos "
        f"over {pages} page(s)")
    return items


def tmdb_tv_poster(name):
    """Real drama poster from TMDB TV search (key in env), else ''."""
    api_key = os.environ.get("TMDB_API_KEY", "").strip()
    token = os.environ.get("TMDB_ACCESS_TOKEN", "").strip()
    if not api_key and not token:
        return ""
    from urllib.parse import quote
    url = ("https://api.themoviedb.org/3/search/tv?query="
           + quote(name) + "&include_adult=false")
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    elif api_key:
        url += f"&api_key={api_key}"
    try:
        data = json.loads(fetch_bytes(url, headers=headers))
        for hit in data.get("results") or []:
            if hit.get("poster_path"):
                return "https://image.tmdb.org/t/p/w500" + hit["poster_path"]
    except Exception as e:
        log(f"WARN korean: TMDB poster {name!r} failed: {e}")
    return ""


def _episode_number(ep, index):
    """Episode number from field, else title, else position (1-based).
    Admin-added episodes may have no episode field; never drop them."""
    try:
        n = int(ep.get("episode") or 0)
    except (TypeError, ValueError):
        n = 0
    if n > 0:
        return n
    m = re.search(r"(?:episode|ep\.?)\s*[-:]?\s*(\d+)",
                  str(ep.get("title") or ""), re.I)
    return int(m.group(1)) if m else index + 1


def fetch_playlist_raw(playlist_id):
    """All videos of a public playlist (id/title/duration), paginated."""
    page_url = f"https://www.youtube.com/playlist?list={playlist_id}"
    html = fetch_bytes(page_url, headers=BROWSER_HEADERS).decode(
        "utf-8", "ignore")
    m = re.search(r"var ytInitialData = (\{.*?\});</script>", html, re.S)
    if not m:
        raise ValueError("ytInitialData not found")
    data = json.loads(m.group(1))
    key_m = re.search(r'"INNERTUBE_API_KEY":"([^"]+)"', html)
    ver_m = re.search(r'"INNERTUBE_CLIENT_VERSION":"([^"]+)"', html)
    api_key = key_m.group(1) if key_m else ""
    client_ver = ver_m.group(1) if ver_m else "2.20250101.00.00"
    items, seen = [], set()

    def collect(page_data):
        for item in _lockup_items(page_data):
            if item["video_id"] not in seen:
                seen.add(item["video_id"])
                items.append(item)

    collect(data)
    token = _continuation_token(data)
    pages = 1
    while token and api_key and pages < 20:
        body = json.dumps({
            "context": {"client": {"clientName": "WEB",
                                   "clientVersion": client_ver,
                                   "hl": "en", "gl": "US"}},
            "continuation": token}).encode()
        try:
            raw = fetch_bytes(
                "https://www.youtube.com/youtubei/v1/browse"
                f"?key={api_key}&prettyPrint=false",
                headers={**BROWSER_HEADERS,
                         "Content-Type": "application/json"},
                data=body)
            page_data = json.loads(raw.decode("utf-8", "ignore"))
        except Exception as e:
            log(f"WARN playlist {playlist_id}: page failed: {e}")
            break
        pages += 1
        collect(page_data)
        new_token = _continuation_token(page_data)
        if not new_token or new_token == token:
            break
        token = new_token
    return items


def parse_playlist_episode(title, entry):
    """(season, episode) for a forced-name playlist video, else None.
    Title must contain the show name; shorts/trailers/recaps rejected."""
    t = str(title or "").strip()
    if _EP_BAD.search(t):
        return None
    if re.search(r"\b(?:episode|ep\.?)\s*\d+\s*(?:&|-|to)\s*\d+\b", t, re.I):
        return None
    name_words = [w for w in re.findall(r"[a-z0-9]+", entry["name"].lower())
                  if w not in ("the", "hindi", "dubbed")]
    low = t.lower()
    if name_words and not all(w in low for w in name_words[:3]):
        return None
    m = re.search(r"\bs(\d+)\s*e(\d+)\b", t, re.I)
    if m:
        return int(m.group(1)), int(m.group(2))
    m = re.search(r"season\s*(\d+).*?(?:episode|ep\.?)\s*[-:]?\s*(\d+)",
                  t, re.I)
    if m:
        return int(m.group(1)), int(m.group(2))
    m = re.search(r"(?:episode|ep\.?)\s*[-:]?\s*(\d+)", t, re.I)
    if m:
        return int(entry.get("season") or 1), int(m.group(1))
    m = re.search(r"\b(\d+)\s*\[last episode\]", t, re.I)
    if m:
        return int(entry.get("season") or 1), int(m.group(1))
    return None


def bot_season_playlists(config, changes):
    """Complete seasons from public YouTube playlists, all kinds:
    Korean drama -> koreanDramaSeasons, anime -> animeSeasons.
    Movie Part 1/2/... stay in videos[] (app groups parts; dedupe
    name key keeps the part number, so parts are never dropped)."""
    targets = {"korean": "koreanDramaSeasons", "anime": "animeSeasons"}
    min_dur = {"korean": 1200, "anime": 600}
    for kind, field in targets.items():
        seasons = {}
        for s in config.get(field) or []:
            if not isinstance(s, dict):
                continue
            key = (str(s.get("name", "")).lower(),
                   int(s.get("season") or 1))
            seasons[key] = {
                "name": s.get("name", ""), "season": key[1],
                "picture": s.get("picture", ""),
                "episodes": {_episode_number(e, i): e for i, e in
                             enumerate(s.get("episodes") or [])}}
        before = sum(len(s["episodes"]) for s in seasons.values())
        for entry in SEASON_PLAYLISTS:
            if entry["kind"] != kind:
                continue
            try:
                items = fetch_playlist_raw(entry["playlistId"])
            except Exception as e:
                log(f"WARN seasons: {entry['name']} failed: {e}")
                continue
            added = 0
            for item in items:
                if (item["duration"] is not None
                        and item["duration"] < min_dur[kind]):
                    continue
                parsed = parse_playlist_episode(item["title"], entry)
                if not parsed:
                    continue
                season, episode = parsed
                if episode <= 0 or episode > 500:
                    continue
                key = (entry["name"].lower(), season)
                slot = seasons.setdefault(key, {
                    "name": entry["name"], "season": season,
                    "picture": "", "episodes": {}})
                if episode in slot["episodes"]:
                    continue
                slot["episodes"][episode] = {
                    "url": "https://www.youtube.com/watch?v="
                           + item["video_id"],
                    "title": f"Episode {episode}",
                    "episode": episode,
                    "thumbnail": youtube_thumbnail(item["video_id"]),
                }
                added += 1
            log(f"seasons: {entry['name']} playlist {len(items)} videos, "
                f"{added} new episode(s)")
        out = []
        for key in sorted(seasons):
            s = seasons[key]
            eps = []
            for n in sorted(s["episodes"]):
                if n <= 0:
                    continue
                ep = dict(s["episodes"][n])
                ep.setdefault("episode", n)
                ep.setdefault("title", f"Episode {n}")
                eps.append(ep)
            if not eps:
                continue
            picture = s["picture"]
            if "image.tmdb.org" not in picture:
                picture = tmdb_tv_poster(s["name"]) or picture or \
                    eps[0].get("thumbnail", "")
            out.append({"name": s["name"], "season": s["season"],
                        "picture": picture, "episodes": eps})
        config[field] = out
        total = sum(len(s["episodes"]) for s in out)
        if total != before:
            changes.append(f"{kind} seasons: {total} episodes in "
                           f"{len(out)} season(s)")
        log(f"{kind} seasons: {total} episodes, {len(out)} season(s): "
            + ", ".join(f"{s['name']} S{s['season']} "
                        f"({len(s['episodes'])})" for s in out))


def bot_korean_drama(config, changes):
    """Korean Drama playlist: Hindi/Urdu dubbed full episodes grouped
    drama -> season -> episodes sorted. New episodes auto-join the
    correct season every run. Perfect poster per season (TMDB TV
    poster, else first episode thumbnail)."""
    channels = config.setdefault("koreanDramaChannels",
                                 [dict(c) for c in KOREAN_DRAMA_CHANNELS])
    have = {c.get("channelId") for c in channels if isinstance(c, dict)}
    for c in KOREAN_DRAMA_CHANNELS:
        if c["channelId"] not in have:
            channels.append(dict(c))
    seasons = {}
    known_ids = set()
    for s in config.get("koreanDramaSeasons") or []:
        if not isinstance(s, dict):
            continue
        key = (str(s.get("name", "")).lower(), int(s.get("season") or 1))
        eps = {}
        for e in s.get("episodes") or []:
            vid = youtube_video_id(e.get("url", ""))
            if vid:
                known_ids.add(vid)
            eps[_episode_number(e, len(eps))] = e
        seasons[key] = {"name": s.get("name", ""),
                        "season": key[1],
                        "picture": s.get("picture", ""),
                        "episodes": eps}
    before = sum(len(s["episodes"]) for s in seasons.values())
    for channel in channels:
        if not isinstance(channel, dict):
            continue
        try:
            items = fetch_channel_raw(channel, known_ids)
        except Exception as e:
            log(f"WARN korean: {channel.get('name')} failed: {e}")
            continue
        for item in items:
            if item["duration"] is not None and item["duration"] < 1200:
                continue  # full episodes only (>=20 min)
            parsed = parse_drama_episode(item["title"])
            if not parsed:
                continue
            name, season, episode = parsed
            key = (name.lower(), season)
            entry = seasons.setdefault(key, {
                "name": name, "season": season, "picture": "",
                "episodes": {}})
            if episode in entry["episodes"]:
                continue  # never twice; first copy wins
            entry["episodes"][episode] = {
                "url": f"https://www.youtube.com/watch?v={item['video_id']}",
                "title": f"Episode {episode}",
                "episode": episode,
                "thumbnail": youtube_thumbnail(item["video_id"]),
            }
            known_ids.add(item["video_id"])
    out = []
    for key in sorted(seasons):
        s = seasons[key]
        eps = [s["episodes"][n] for n in sorted(s["episodes"]) if n > 0]
        if not eps:
            continue
        picture = s["picture"]
        if "image.tmdb.org" not in picture:
            picture = tmdb_tv_poster(s["name"]) or picture or \
                eps[0].get("thumbnail", "")
        out.append({"name": s["name"], "season": s["season"],
                    "picture": picture, "episodes": eps})
    config["koreanDramaSeasons"] = out
    total = sum(len(s["episodes"]) for s in out)
    if out:
        images = config.setdefault("playlistImages", {})
        if isinstance(images, dict) and not images.get("Korean Drama"):
            images["Korean Drama"] = out[0]["picture"]
        cats = config.setdefault("categories", [])
        if isinstance(cats, list) and "Korean Drama" not in cats:
            cats.append("Korean Drama")
    if total != before:
        changes.append(f"korean drama: {total} episodes in "
                       f"{len(out)} season(s)")
    log(f"korean drama: {total} episodes, {len(out)} season(s): " +
        ", ".join(f"{s['name']} S{s['season']} ({len(s['episodes'])})"
                  for s in out[:10]))



# ------------------------------------------- Pakistan/Turkish/Indian --
# Official broadcaster channels only. Every drama is its own season
# card, episodes sorted, new episodes auto-join their own drama on
# every run. Full episodes only: shorts/promos/teasers/trailers/
# highlights/best scenes/recaps/OST/clips are rejected by title AND
# by minimum duration.
DRAMA_CATEGORIES = [
    {"playlist": "Pakistan Drama", "field": "pakistanDramaSeasons",
     "channelsField": "pakistanDramaChannels", "minDuration": 1200,
     "maxPages": 60,
     "channels": [
         {"name": "HUM TV", "handle": "@HUMTV"},
         {"name": "HAR PAL GEO", "handle": "@HarPalGeoOfficial"},
         {"name": "ARY Digital HD", "handle": "@ARYDigitalasia"},
         {"name": "Green TV Entertainment",
          "handle": "@GreenEntertainmentTV"},
         {"name": "Express TV", "handle": "@ExpressEntertainment"},
         {"name": "A Plus Entertainment",
          "handle": "@aplusentertainmenttv"},
     ]},
    {"playlist": "Turkish Drama", "field": "turkishDramaSeasons",
     "channelsField": "turkishDramaChannels", "minDuration": 1200,
     "maxPages": 60,
     "channels": [
         {"name": "Urdu1", "handle": "@urdu1officialchannel"},
         {"name": "Arafta Hindi Dub", "handle": "@Arafta-hindidub"},
     ]},
    {"playlist": "Pashto Drama", "field": "pashtoDramaSeasons",
     "channelsField": "pashtoDramaChannels", "minDuration": 1200,
     "maxPages": 60, "single": True,
     "channels": [
         {"name": "HUM PASHTO 1",
          "channelId": "UCogdh6tiqIiH9rjiM0arEMg"},
         {"name": "Qarar Production",
          "channelId": "UCN2HTXa3XHqATG3sCjA-Gsw"},
     ]},
    {"playlist": "Indian Drama", "field": "indianDramaSeasons",
     "channelsField": "indianDramaChannels", "minDuration": 900,
     "maxPages": 60,
     "channels": [
         {"name": "StarPlus", "handle": "@StarPlus"},
         {"name": "Colors TV", "handle": "@ColorsTV"},
         {"name": "Zee TV", "handle": "@ZeeTV"},
         {"name": "Sony SAB",
          "channelId": "UC6-F5tO8uklgE9Zy8IvbdFw"},
         {"name": "SET India", "handle": "@SETIndia"},
         {"name": "And TV", "handle": "@andtvchannel"},
         {"name": "Dangal TV", "handle": "@DangalTVChannel"},
         {"name": "Star Bharat", "handle": "@starbharat"},
     ]},
]
_DRAMA_BAD = re.compile(
    r"#shorts|\b(shorts?|promo|teaser|trailer|highlights?|best\s+"
    r"(moment|scene)s?|recap|ost|song|clip|webisode|sneak\s*peek|"
    r"behind\s+the\s+scenes|coming\s+soon|announcement|review|"
    r"explained|part\s*0?[12]\b|mega\s+episode|marathon|"
    r"full\s+movie|telefilm|members\s+only)\b", re.I)
_DRAMA_NAME_DROP = re.compile(
    r"\b(eng(lish)?\s*sub(titles?)?|subtitles?|hindi\s+dubbed|"
    r"urdu\s+dubbed|turkish\s+drama|latest\s+pakistani\s+drama|"
    r"new\s+pakistani\s+drama(\s+\d{4})?|pakistani\s+drama|"
    r"digitally\s+presented\s+by.*|presented\s+by.*|"
    r"sponsored\s+by.*|ft\..*|feat\..*)\b", re.I)


def _clean_drama_name(raw):
    name = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", str(raw or ""))
    name = re.sub(r"#\w+", " ", name)
    name = _DRAMA_NAME_DROP.sub(" ", name)
    name = re.sub(r"[^\w\s'&.:-]", " ", name, flags=re.UNICODE)
    name = re.sub(r"\s+", " ", name).strip(" -–—:|\"'")
    name = re.sub(r"\b(season|s)\s*\d+\s*$", "", name, flags=re.I)
    name = name.strip(" -–—:|\"'")
    if len(name) < 2 or len(name) > 70:
        return ""
    if has_non_english_name(name):
        return ""
    if re.search(r"\b(episode|ep|promo|teaser|full|streaming|"
                 r"jiohotstar|hotstar|brands?)\b", name, re.I):
        return ""
    if name[0].isdigit():
        return ""
    return name.title() if name.isupper() else name


def parse_general_drama_episode(title):
    """(drama name, season, episode) for a full-episode title from an
    official Pakistan/Turkish/Indian drama channel, else None."""
    t = str(title or "").strip()
    if not t or _DRAMA_BAD.search(t):
        return None
    if re.search(r"\b(?:episode|ep\.?)\s*[-:]?\s*\d+\s*(?:&|-|to)\s*\d+\b",
                 t, re.I):
        return None  # combined episodes
    season = 1
    sm = re.search(r"\bseason\s*(\d+)\b|\bs(\d+)\s*(?:episode|ep\.?)\b",
                   t, re.I)
    if sm:
        season = int(sm.group(1) or sm.group(2) or 1)
    # StarPlus style: "... | Full Ep. 590 | Pandya Store"
    m = re.search(r"\bfull\s+(?:episode|ep\.?)\s*[-:]?\s*(\d+)\b"
                   r"\s*(?:\||-|–)\s*([^|]+)$", t, re.I)
    if m:
        name = _clean_drama_name(m.group(2))
        if name:
            return name, season, int(m.group(1))
    # SAB style: "Ep 2968 - Full Episode" with name before/after |
    # General: "Name - Episode 12 ...", "Name | Ep. 110 | ...",
    # "Name Episode 56 (Subtitles) date | actors | channel"
    segments = t.split("|")
    for i, segment in enumerate(segments):
        seg = segment.strip(" -–—")
        bare = re.match(r"^(?:full\s+)?(?:episode|ep\.?)\s*[-:]?\s*(\d+)\b",
                        seg, re.I)
        if bare and i > 0:
            name = _clean_drama_name(segments[i - 1])
            if name:
                return name, season, int(bare.group(1))
        m = re.match(
            r"^(.+?)\s*[-–—:]?\s*(?:last\s+)?(?:full\s+)?"
            r"(?:episode|ep\.?)\s*[-:]?\s*(\d+)\b", seg, re.I)
        if not m:
            # "Name Ep 15" without separator handled above; also
            # "Name - Ep - 318" (Zee)
            m = re.match(r"^(.+?)\s*[-–—]\s*(?:episode|ep\.?)\s*"
                         r"[-:]?\s*(\d+)\b", seg, re.I)
        if not m:
            continue
        name = _clean_drama_name(m.group(1))
        if name:
            return name, season, int(m.group(2))
    return None


def bot_drama_category(config, changes, spec):
    playlist, field = spec["playlist"], spec["field"]
    channels = config.setdefault(
        spec["channelsField"], [dict(c) for c in spec["channels"]])
    have = {(c.get("channelId") or c.get("handle", "").lower())
            for c in channels if isinstance(c, dict)}
    for c in spec["channels"]:
        key = c.get("channelId") or c.get("handle", "").lower()
        if key not in have:
            channels.append(dict(c))
    seasons, known_ids = {}, set()
    for s in config.get(field) or []:
        if not isinstance(s, dict):
            continue
        key = (str(s.get("name", "")).lower(),
               int(s.get("season") or 1))
        eps = {}
        for e in s.get("episodes") or []:
            vid = youtube_video_id(e.get("url", ""))
            if vid:
                known_ids.add(vid)
            eps[_episode_number(e, len(eps))] = e
        seasons[key] = {"name": s.get("name", ""), "season": key[1],
                        "picture": s.get("picture", ""),
                        "episodes": eps}
    before = sum(len(s["episodes"]) for s in seasons.values())
    for channel in channels:
        if not isinstance(channel, dict):
            continue
        try:
            # First run backfills deep; later runs only scan the
            # newest pages, where new episodes appear.
            pages = spec["maxPages"] if before == 0 else 12
            items = fetch_channel_raw(channel, known_ids,
                                      max_pages=pages)
        except Exception as e:
            log(f"WARN {playlist}: {channel.get('name')} failed: {e}")
            continue
        added = 0
        for item in items:
            if (item["duration"] is not None
                    and item["duration"] < spec["minDuration"]):
                continue
            parsed = parse_general_drama_episode(item["title"])
            if not parsed and spec.get("single") \
                    and "pashto" in item["title"].lower() \
                    and (item["duration"] or 0) >= 1800:
                # Qarar-style single full drama (no episode number):
                # its own drama card, Episode 1.
                first = re.split(r"\|\|?", item["title"])[0]
                nm = _clean_drama_name(first)
                if nm:
                    parsed = (nm, 1, 1)
            if not parsed:
                continue
            name, season, episode = parsed
            if episode <= 0 or episode > 9999:
                continue
            key = (name.lower(), season)
            entry = seasons.setdefault(key, {
                "name": name, "season": season, "picture": "",
                "episodes": {}})
            if episode in entry["episodes"]:
                continue
            entry["episodes"][episode] = {
                "url": "https://www.youtube.com/watch?v="
                       + item["video_id"],
                "title": f"Episode {episode}",
                "episode": episode,
                "thumbnail": youtube_thumbnail(item["video_id"]),
            }
            known_ids.add(item["video_id"])
            added += 1
        log(f"{playlist}: {channel.get('name')} +{added} episode(s)")
    out = []
    for key in sorted(seasons):
        s = seasons[key]
        eps = [s["episodes"][n] for n in sorted(s["episodes"]) if n > 0]
        if not eps:
            continue
        picture = s["picture"] or eps[0].get("thumbnail", "")
        out.append({"name": s["name"], "season": s["season"],
                    "picture": picture, "episodes": eps})
    # Keep the biggest dramas if a category ever floods.
    if len(out) > 200:
        out = sorted(out, key=lambda s: -len(s["episodes"]))[:200]
        out.sort(key=lambda s: (s["name"].lower(), s["season"]))
    config[field] = out
    total = sum(len(s["episodes"]) for s in out)
    if out:
        images = config.setdefault("playlistImages", {})
        if isinstance(images, dict) and not images.get(playlist):
            images[playlist] = out[0]["picture"]
        cats = config.setdefault("categories", [])
        if isinstance(cats, list) and playlist not in cats:
            cats.append(playlist)
    if total != before:
        changes.append(f"{playlist.lower()}: {total} episodes in "
                       f"{len(out)} drama(s)")
    log(f"{playlist}: {total} episodes, {len(out)} drama(s): " +
        ", ".join(f"{s['name']} S{s['season']} ({len(s['episodes'])})"
                  for s in out[:15]))


# ----------------------------------------------------------------- bots ---

def ensure_latest_movie_channels(config, changes):
    """Official Bollywood + Hollywood latest-movie channels are always
    present (Admin/Supabase merges can never drop them)."""
    channels = config.setdefault("youtubeChannels", [])
    by_id = {str(c.get("channelId")): c for c in channels
             if isinstance(c, dict)}
    for spec in LATEST_MOVIE_CHANNELS:
        existing = by_id.get(spec["channelId"])
        if existing is None:
            channels.append(dict(spec))
            changes.append(
                f"youtube: added latest channel {spec['name']!r} "
                f"({spec['playlist']})")
        else:
            for key in ("latestOnly", "premiere", "maxPages", "playlist"):
                if key in spec and existing.get(key) != spec[key]:
                    existing[key] = spec[key]


def bot_youtube_upload(config, changes):
    """Bot 1: add new channel uploads. Returns the list of added videos."""
    ensure_latest_movie_channels(config, changes)
    # Strict dedupe + fix already-uploaded entries first: never keep
    # the same video twice, clean titles to the real English movie
    # name, upgrade thumbnails to maxres, drop shorts/clips.
    deduped, seen_keys, seen_titles = [], set(), set()
    for v in config["videos"]:
        if not isinstance(v, dict):
            continue
        if is_protected(v):
            deduped.append(v)
            continue
        vid = youtube_video_id(v.get("url", ""))
        key = vid or str(v.get("url") or "").strip().lower()
        if not key or key in seen_keys:
            changes.append(f"dedupe: removed duplicate {v.get('title', key)!r}")
            continue
        seen_keys.add(key)
        if vid and not is_real_movie_title(v.get("title", "")):
            changes.append(
                f"filter: removed fake/blank {v.get('title')!r}")
            continue
        # Dedupe by real movie name too (Psycho x3 -> one Psycho).
        name_key = re.sub(r"[^a-z0-9]", "", clean_title(
            v.get("title", "")).lower())
        if vid and name_key and name_key in seen_titles:
            changes.append(
                f"dedupe: removed same movie {v.get('title')!r}")
            continue
        if name_key:
            seen_titles.add(name_key)
        if vid and is_clip_title(v.get("title", "")):
            changes.append(f"filter: removed short/clip {v.get('title')!r}")
            continue
        if vid:
            year = v.get("year") or extract_year(v.get("title", ""))
            if year and int(year) >= LATEST_YEAR_MIN and \
                    v.get("metadataSource") not in ("tmdb", "wikidata"):
                # No fake year: a claimed 2025/2026 (or future) year
                # with no TMDB/Wikidata verification is hidden until
                # the metadata bot confirms the real film year.
                v["claimedYear"] = int(year)
                v.pop("year", None)
                year = None
                changes.append(
                    f"year: hid unverified {v['claimedYear']} on "
                    f"{v.get('title')!r} (no fake year)")
            if year:
                v["year"] = int(year)
            cleaned = (clean_latest_title(v.get("title", ""))
                       or title_with_year(v.get("title", ""), None)) \
                if v.get("claimedYear") else \
                title_with_year(v.get("title", ""), year)
            if cleaned and cleaned != v.get("title"):
                changes.append(f"title: {v.get('title')!r} -> {cleaned!r}")
                v["title"] = cleaned
            if not v.get("metadataSource"):
                genre = detect_genre(v.get("title", ""), "")
                if genre and genre != v.get("category"):
                    v["category"] = genre
                    changes.append(f"genre: {v.get('title')!r} -> {genre}")
                thumb = youtube_thumbnail(vid)
                if v.get("thumbnail") != thumb:
                    v["thumbnail"] = thumb
                    changes.append(f"thumbnail: maxres for {v.get('title')!r}")
        deduped.append(v)
    config["videos"] = deduped
    videos = config["videos"]
    known_urls = {v.get("url", "").strip() for v in videos if isinstance(v, dict)}
    known_ids = {youtube_video_id(v.get("url", "")) for v in videos if isinstance(v, dict)}
    known_ids.discard(None)

    added = []
    for channel in config.get("youtubeChannels") or []:
        if not isinstance(channel, dict):
            continue
        name = str(channel.get("name") or channel.get("channelId") or "?")
        try:
            feed_videos = fetch_all_channel_videos(channel, known_ids)
        except Exception as e:  # one bad channel must not kill the run
            log(f"WARN youtube: channel {name!r} feed failed: {e}")
            continue
        log(f"youtube: channel {name!r}: {len(feed_videos)} videos in feed")
        filtered = set(channel.pop("_filteredIds", []) or [])
        if filtered:
            before = len(config["videos"])
            config["videos"] = [
                v for v in config["videos"]
                if is_protected(v)
                or youtube_video_id(v.get("url", "")) not in filtered]
            removed_shorts = before - len(config["videos"])
            if removed_shorts:
                changes.append(
                    f"filter: removed {removed_shorts} already-uploaded "
                    f"short(s)/clip(s) from {name}")
                videos = config["videos"]
                known_urls = {v.get("url", "").strip() for v in videos}
                known_ids = {youtube_video_id(v.get("url", ""))
                             for v in videos}
                known_ids.discard(None)
        for item in feed_videos:
            if item["url"] in known_urls or item["video_id"] in known_ids:
                continue
            name_key = re.sub(r"[^a-z0-9]", "", item["title"].lower())
            if name_key and name_key in seen_titles:
                continue
            if name_key:
                seen_titles.add(name_key)
            if not is_real_movie_title(item["title"]):
                changes.append(
                    f"filter: skipped fake/blank {item['title']!r}")
                continue
            if not playable_oembed(item["video_id"]):
                changes.append(
                    f"filter: skipped not playable {item['title']!r}")
                continue
            if len(added) >= MAX_NEW_PER_RUN:
                log(f"youtube: hit MAX_NEW_PER_RUN={MAX_NEW_PER_RUN}, rest next run")
                break
            video = {
                "title": item["title"],
                "url": item["url"],
                "thumbnail": item["thumbnail"],
                "category": str(item.get("genre") or channel.get("category")
                                or name or "General"),
                "playlist": str(channel.get("playlist") or ""),
                "featured": False,
                "subtitleUrl": "",
                **({"year": item["year"]} if item.get("year") else {}),
                **({"claimedYear": item["claimedYear"]}
                   if item.get("claimedYear") else {}),
            }
            added.append(video)
            known_urls.add(item["url"])
            known_ids.add(item["video_id"])
            changes.append(f"youtube: added {item['title']!r} ({name})")

    if added:
        # 2026 real-latest priority: claimed/verified 2026 first,
        # then 2025, then no-year premieres (stable within a year).
        added.sort(key=lambda v: int(v.get("claimedYear")
                                     or v.get("year") or 0),
                   reverse=True)
        cats = config.get("categories")
        if isinstance(cats, list):
            for v in added:
                if v["category"] not in cats:
                    cats.append(v["category"])
        # Newest first: feeds are newest-first, and they go above the
        # existing list. The cap therefore trims from the tail (oldest).
        config["videos"] = added + videos
        if len(config["videos"]) > MAX_VIDEOS:
            dropped = len(config["videos"]) - MAX_VIDEOS
            config["videos"] = config["videos"][:MAX_VIDEOS]
            changes.append(f"youtube: capped videos at {MAX_VIDEOS} (dropped {dropped} oldest)")
    # Latest first, old last (stable: channel order is newest-first).
    config["videos"].sort(
        key=lambda v: str(v.get("publishedAt") or v.get("date") or ""),
        reverse=True)
    return added


def bot_thumbnails(config, changes):
    """Bot 2: fill missing thumbnails for YouTube videos."""
    for video in config["videos"]:
        if not isinstance(video, dict) or is_protected(video):
            continue
        if video.get("metadataSource") and \
                str(video.get("thumbnail") or "").strip():
            continue  # real poster from TMDB/Wikidata, never overwrite
        if str(video.get("thumbnail") or "").strip() and \
                "hqdefault" not in str(video.get("thumbnail")):
            continue
        video_id = youtube_video_id(video.get("url", ""))
        if video_id:
            video["thumbnail"] = youtube_thumbnail(video_id)
            changes.append(f"thumbnail: filled for {video.get('title', video_id)!r}")


def bot_subtitles(config, changes):
    """Bot 3: ensure subtitleUrl exists; note YouTube auto-captions."""
    for video in config["videos"]:
        if not isinstance(video, dict) or is_protected(video):
            continue
        if "subtitleUrl" not in video:
            video["subtitleUrl"] = ""
            changes.append(f"subtitles: added subtitleUrl to {video.get('title', '?')!r}")
        if youtube_video_id(video.get("url", "")) and not video.get("subtitles"):
            video["subtitles"] = "auto"
            changes.append(f"subtitles: marked auto-captions for {video.get('title', '?')!r}")


def is_dead(status):
    """Only a definitive gone/not-found counts as dead."""
    return status in (404, 410)


def bot_broken_links(config, changes):
    """Bot 5: auto-delete deleted/private YouTube videos (oEmbed
    401/404/410, checked in parallel) and dead direct links.
    Timeouts/403/429/5xx are inconclusive and change nothing."""
    cache = {}
    yt_videos = [v for v in config["videos"]
                 if isinstance(v, dict) and not is_protected(v)
                 and youtube_video_id(v.get("url", ""))]

    def oembed_status(video):
        url = str(video.get("url") or "").strip()
        oembed = ("https://www.youtube.com/oembed?format=json&url="
                  + urllib.parse.quote(url, safe=""))
        return video, check_url(oembed, {})

    dead_ids = set()
    if yt_videos:
        with ThreadPoolExecutor(max_workers=12) as pool:
            for video, status in pool.map(oembed_status, yt_videos):
                if status in (401, 404, 410):
                    dead_ids.add(id(video))
                    changes.append(
                        f"broken: auto-deleted deleted/private "
                        f"{video.get('title')!r} (oEmbed {status})")
                elif status == 200 and video.get("broken"):
                    del video["broken"]
    kept, removed = [], []
    for video in config["videos"]:
        if not isinstance(video, dict):
            kept.append(video)
            continue
        if id(video) in dead_ids and not is_protected(video):
            removed.append(video)
            continue
        title = video.get("title", "?")
        url = str(video.get("url") or "").strip()
        video_id = youtube_video_id(url)
        drop = False
        if url.startswith(("http://", "https://")) and not video_id:
            host = urllib.parse.urlparse(url).netloc.lower()
            if host in ("t.me", "telegram.me") or host.endswith(".t.me"):
                pass
            else:
                status = check_url(url, cache)
                if is_dead(status):
                    drop = True
                    removed.append(video)
                    changes.append(
                        f"broken: removed dead direct link {title!r} ({status})")
        if not drop:
            kept.append(video)
    config["videos"] = kept
    return removed


def bot_notifications(config, added, changes):
    """Bot 4: one notification per run when new videos were added."""
    if not added:
        return
    titles = ", ".join(v["title"] for v in added[:3])
    if len(added) > 3:
        titles += f", and {len(added) - 3} more"
    body = f"{len(added)} new video{'s' if len(added) != 1 else ''} added: {titles}"
    notification = {
        "title": "New videos on WatanFlix",
        "body": body[:300],
        "date": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    config["notifications"] = ([notification] + config["notifications"])[:MAX_NOTIFICATIONS]
    changes.append(f"notification: prepended {body[:80]!r}")



# ------------------------------------------------------------- Telegram ---

TELEGRAM_CHANNEL = "@watanflixaf"
TELEGRAM_APP_LINK = "https://watanflix.pages.dev/"
MAX_TELEGRAM_PER_RUN = 10

def _telegram_id(video):
    return youtube_video_id(video.get("url", "")) or str(video.get("url") or "").strip().lower()

def bot_telegram(config, added, changes, dry_run=False):
    """Post only NEW movies to Telegram. First run seeds all existing
    IDs as already-posted so the old catalogue never floods."""
    posted = config.get("telegramPostedIds")
    if not isinstance(posted, list):
        config["telegramPostedIds"] = sorted({_telegram_id(v) for v in config.get("videos") or [] if isinstance(v, dict) and _telegram_id(v)})
        changes.append(f"telegram: seeded {len(config['telegramPostedIds'])} existing movie(s), no old flood")
        return
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    seen = set(posted)
    fresh = [v for v in added if _telegram_id(v) and _telegram_id(v) not in seen][:MAX_TELEGRAM_PER_RUN]
    # One-time test: config flag posts exactly ONE existing movie,
    # then the flag removes itself after a successful post.
    test_id = None
    if config.get("telegramTestPostOnce"):
        for v in config.get("videos") or []:
            if isinstance(v, dict) and str(v.get("thumbnail") or "").startswith("https://"):
                test_id = _telegram_id(v)
                if all(_telegram_id(x) != test_id for x in fresh):
                    fresh = [v] + fresh
                break
    if not fresh:
        return
    if dry_run or not token:
        log(f"telegram: {len(fresh)} new movie(s) waiting (token {'set' if token else 'not set'})")
        return
    import html as _html
    for v in fresh:
        title = _html.escape(str(v.get("title") or "New Movie"))
        year = v.get("year") or ""
        cat = _html.escape(str(v.get("category") or v.get("playlist") or "Movie"))
        year_txt = f" ({year})" if year and not title.endswith(f"({year})") else ""
        caption = f"🎬 <b>{title}</b>{year_txt}\n📂 {cat}\n▶️ Watch on WatanFlix: {TELEGRAM_APP_LINK}"
        photo = str(v.get("thumbnail") or "")
        ok = False
        for method, payload in (("sendPhoto", {"chat_id": TELEGRAM_CHANNEL, "photo": photo, "caption": caption, "parse_mode": "HTML"}) if photo.startswith("https://") else (None, None),
                                ("sendMessage", {"chat_id": TELEGRAM_CHANNEL, "text": caption, "parse_mode": "HTML"})):
            if not method:
                continue
            try:
                req = urllib.request.Request(f"https://api.telegram.org/bot{token}/{method}",
                    data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as resp:
                    ok = json.loads(resp.read().decode()).get("ok", False)
            except Exception as e:
                log(f"WARN telegram: {method} failed for {v.get('title')!r}: {e}")
            if ok:
                break
        if ok:
            seen.add(_telegram_id(v))
            if test_id and _telegram_id(v) == test_id:
                config.pop("telegramTestPostOnce", None)
                changes.append(f"telegram: TEST posted {v.get('title')!r} to {TELEGRAM_CHANNEL}, flag removed")
            else:
                changes.append(f"telegram: posted {v.get('title')!r} to {TELEGRAM_CHANNEL}")
    config["telegramPostedIds"] = sorted(seen)


# ------------------------------------------------------------- Supabase ---

def _supabase_base(config):
    url = str(config.get("supabaseUrl") or "").rstrip("/")
    anon = str(config.get("supabaseAnonKey") or "")
    return (url, anon) if url.startswith("https://") and anon else ("", "")


def merge_supabase_catalogue(config, changes):
    """Live catalogue lives in Supabase (Admin publishes there);
    GitHub config.json is bootstrap/backup. Merge the live row's
    content into config (strict dedupe) so the bot sees the real
    channels/videos and never re-adds duplicates."""
    url, anon = _supabase_base(config)
    if not url:
        return
    try:
        req = urllib.request.Request(
            f"{url}/rest/v1/watanflix_config?id=eq.1&select=config",
            headers={"apikey": anon, "Authorization": f"Bearer {anon}"})
        with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as resp:
            rows = json.loads(resp.read().decode("utf-8", "ignore"))
        live = rows[0]["config"] if rows else None
    except Exception as e:
        log(f"WARN supabase: live row fetch failed: {e}")
        return
    if not isinstance(live, dict):
        return
    # Channels: union by channelId.
    known = {str(c.get("channelId")) for c in config.get("youtubeChannels") or []
             if isinstance(c, dict)}
    for ch in live.get("youtubeChannels") or []:
        if isinstance(ch, dict) and str(ch.get("channelId")) not in known:
            config.setdefault("youtubeChannels", []).append(ch)
            known.add(str(ch.get("channelId")))
            changes.append(f"supabase: merged channel {ch.get('name')!r}")
    # Videos: union, strict dedupe by YouTube id / normalized URL.
    def vkey(v):
        return youtube_video_id(v.get("url", "")) or \
            str(v.get("url") or "").strip().lower()
    known_v = {vkey(v) for v in config.get("videos") or [] if isinstance(v, dict)}
    merged_videos = 0
    for v in live.get("videos") or []:
        if isinstance(v, dict) and vkey(v) and vkey(v) not in known_v:
            config["videos"].append(v)
            known_v.add(vkey(v))
            merged_videos += 1
    if merged_videos:
        changes.append(f"supabase: merged {merged_videos} live video(s)")
    # Other content fields: live wins when local is empty.
    for field in ("animeSeasons", "categories", "notifications",
                  "playlistImages", "homeBanner", "ads", "about"):
        if not config.get(field) and live.get(field):
            config[field] = live[field]
            changes.append(f"supabase: merged {field}")


def publish_supabase(config):
    """Write merged catalogue back to Supabase when a service-role
    key is provided via env (GitHub secret SUPABASE_SERVICE_ROLE_KEY).
    Without it the app keeps reading the Admin-published row, so this
    is the one secret needed for bot videos to appear in the app."""
    url, anon = _supabase_base(config)
    service = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if not url or not service:
        log("supabase: no SUPABASE_SERVICE_ROLE_KEY; config.json only "
            "(add the GitHub secret so bot videos reach the app)")
        return False
    body = json.dumps({"id": "1", "config": config}).encode()
    req = urllib.request.Request(
        f"{url}/rest/v1/watanflix_config?on_conflict=id", data=body,
        method="POST",
        headers={"apikey": service, "Authorization": f"Bearer {service}",
                 "Content-Type": "application/json",
                 "Prefer": "resolution=merge-duplicates"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            log(f"supabase: published catalogue (HTTP {resp.status}, "
                f"{len(config.get('videos') or [])} videos)")
            return True
    except Exception as e:
        log(f"WARN supabase: publish failed: {e}")
        return False


# ----------------------------------------------------------------- main ---

def main(argv=None):
    parser = argparse.ArgumentParser(description="WatanFlix config bots")
    parser.add_argument("--dry-run", action="store_true",
                        help="print changes without writing config.json")
    parser.add_argument("--config", type=Path,
                        default=Path(__file__).resolve().parent.parent / "config.json",
                        help="path to config.json (default: repo root config.json)")
    parser.add_argument("--skip-link-check", action="store_true",
                        help="skip the broken-link checker (offline testing)")
    parser.add_argument("--metadata-limit", type=int,
                        default=METADATA_PER_RUN,
                        help="movies to enrich with real poster/year/hero "
                             "per run (0 = skip metadata bot)")
    args = parser.parse_args(argv)

    try:
        config = json.loads(args.config.read_text(encoding="utf-8"))
    except Exception as e:
        log(f"ERROR: cannot read {args.config}: {e}")
        return 1
    if not isinstance(config, dict):
        log("ERROR: config.json root is not an object")
        return 1
    original = copy.deepcopy(config)

    changes = []
    # Schema defaults the bots (and the app) rely on.
    if not isinstance(config.get("videos"), list):
        config["videos"] = []
        changes.append("schema: added empty videos[]")
    if not isinstance(config.get("notifications"), list):
        config["notifications"] = []
        changes.append("schema: added empty notifications[]")
    merge_supabase_catalogue(config, changes)
    # Admin-deleted playlists/categories never resurrect via bot.
    _deleted = {str(x).lower() for x in
                (config.get("deletedPlaylists") or []) +
                (config.get("deletedCategories") or [])}
    if _deleted:
        config["categories"] = [c for c in config.get("categories") or []
                                if str(c).lower() not in _deleted]
        if isinstance(config.get("playlistImages"), dict):
            config["playlistImages"] = {
                k: v for k, v in config["playlistImages"].items()
                if str(k).lower() not in _deleted}
        for v in config["videos"]:
            if str(v.get("playlist") or "").lower() in _deleted:
                v["playlist"] = ""
            if str(v.get("category") or "").lower() in _deleted:
                v["category"] = ""
        if _deleted & {"anime", "animation"}:
            config["animeSeasons"] = []
    added = bot_youtube_upload(config, changes)      # 1
    if args.metadata_limit > 0:
        bot_metadata(config, changes, args.metadata_limit)  # 6
    bot_korean_drama(config, changes)  # 7 Korean Drama seasons
    for _spec in DRAMA_CATEGORIES:  # Pakistan / Turkish / Indian
        if _spec["playlist"].lower() not in _deleted:
            bot_drama_category(config, changes, _spec)
    if not (_deleted & {"anime", "animation"}):
        bot_season_playlists(config, changes)  # 8 all season playlists
    bot_thumbnails(config, changes)                  # 2
    bot_subtitles(config, changes)                   # 3
    if args.skip_link_check:
        log("broken: skipped (--skip-link-check)")
        removed = []
    else:
        removed = bot_broken_links(config, changes)  # 5
    surviving = [v for v in added if v in config["videos"]]
    bot_notifications(config, surviving, changes)    # 4
    bot_telegram(config, surviving, changes, dry_run=args.dry_run)  # 9

    log(f"summary: {len(surviving)} new, {len(removed)} removed, "
        f"{len(config['videos'])} videos total, {len(changes)} change(s)")
    for change in changes:
        log(f"  {'would change' if args.dry_run else 'change'}: {change}")

    if config == original:
        log("no changes; config.json untouched")
        return 0
    if args.dry_run:
        log("dry-run: config.json NOT written")
        return 0

    tmp = args.config.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(config, indent=2, ensure_ascii=False) + "\n",
                   encoding="utf-8")
    tmp.replace(args.config)  # atomic on the same filesystem
    log(f"wrote {args.config}")
    publish_supabase(config)
    return 0


if __name__ == "__main__":
    sys.exit(main())
