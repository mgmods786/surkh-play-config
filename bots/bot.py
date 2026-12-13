#!/usr/bin/env python3
"""WatanFlix config bots (stdlib only, no secrets, no API keys).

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
    return f"https://i.ytimg.com/vi/{video_id}/maxresdefault.jpg"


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
    ("Horror", r"horror|भूत|हॉरर|डरावन"),
    ("Thriller", r"thriller|suspense|थ्रिलर|सस्पेंस"),
    ("Comedy", r"comedy|कॉमेडी|मज़ेदार|मजेदार|हंसी"),
    ("Romance", r"romantic|romance|love story|रोमैंटिक|रोमांटिक|प्रेम"),
    ("Crime", r"crime|gangster|mafia|क्राइम|गैंगस्टर"),
    ("Action", r"action|एक्शन|धमाकेदार|खतरनाक"),
    ("Drama", r"drama|family|ड्रामा|परिवार"),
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
        return fetch_channel_videos(channel)

    items, seen_ids = [], set()
    filtered_ids = set()
    known_ids = set(known_ids or ())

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
            year = extract_year(item["title"])
            title = title_with_year(item["title"], year)
            if not title:
                filtered_ids.add(vid)
                continue
            items.append({
                "video_id": vid,
                "title": title,
                "year": year,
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
    while token and api_key and pages < MAX_PAGES_PER_CHANNEL:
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
    return items if items else fetch_channel_videos(channel)


# ----------------------------------------------------------------- bots ---

def bot_youtube_upload(config, changes):
    """Bot 1: add new channel uploads. Returns the list of added videos."""
    # Strict dedupe + fix already-uploaded entries first: never keep
    # the same video twice, clean titles to the real English movie
    # name, upgrade thumbnails to maxres, drop shorts/clips.
    deduped, seen_keys, seen_titles = [], set(), set()
    for v in config["videos"]:
        if not isinstance(v, dict):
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
            if year:
                v["year"] = int(year)
            cleaned = title_with_year(v.get("title", ""), year)
            if cleaned and cleaned != v.get("title"):
                changes.append(f"title: {v.get('title')!r} -> {cleaned!r}")
                v["title"] = cleaned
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
                if youtube_video_id(v.get("url", "")) not in filtered]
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
            }
            added.append(video)
            known_urls.add(item["url"])
            known_ids.add(item["video_id"])
            changes.append(f"youtube: added {item['title']!r} ({name})")

    if added:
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
        if not isinstance(video, dict):
            continue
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
        if not isinstance(video, dict):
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
                 if isinstance(v, dict) and youtube_video_id(v.get("url", ""))]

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
        if id(video) in dead_ids:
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
    added = bot_youtube_upload(config, changes)      # 1
    bot_thumbnails(config, changes)                  # 2
    bot_subtitles(config, changes)                   # 3
    if args.skip_link_check:
        log("broken: skipped (--skip-link-check)")
        removed = []
    else:
        removed = bot_broken_links(config, changes)  # 5
    surviving = [v for v in added if v in config["videos"]]
    bot_notifications(config, surviving, changes)    # 4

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
