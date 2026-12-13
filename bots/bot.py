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

MAX_VIDEOS = 500          # cap on config["videos"] (newest kept, see below)
MAX_NEW_PER_RUN = 50      # flood guard if many channels are added at once
MAX_NOTIFICATIONS = 20    # cap on config["notifications"]
HTTP_TIMEOUT = 10         # seconds, per request
MAX_FEED_BYTES = 2_000_000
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


def fetch_bytes(url):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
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
    return f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"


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


# ----------------------------------------------------------------- bots ---

def bot_youtube_upload(config, changes):
    """Bot 1: add new channel uploads. Returns the list of added videos."""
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
            feed_videos = fetch_channel_videos(channel)
        except Exception as e:  # one bad channel must not kill the run
            log(f"WARN youtube: channel {name!r} feed failed: {e}")
            continue
        log(f"youtube: channel {name!r}: {len(feed_videos)} videos in feed")
        for item in feed_videos:
            if item["url"] in known_urls or item["video_id"] in known_ids:
                continue
            if len(added) >= MAX_NEW_PER_RUN:
                log(f"youtube: hit MAX_NEW_PER_RUN={MAX_NEW_PER_RUN}, rest next run")
                break
            video = {
                "title": item["title"],
                "url": item["url"],
                "thumbnail": item["thumbnail"],
                "category": str(channel.get("category") or name or "General"),
                "playlist": str(channel.get("playlist") or ""),
                "featured": False,
                "subtitleUrl": "",
            }
            added.append(video)
            known_urls.add(item["url"])
            known_ids.add(item["video_id"])
            changes.append(f"youtube: added {item['title']!r} ({name})")

    if added:
        # Newest first: feeds are newest-first, and they go above the
        # existing list. The cap therefore trims from the tail (oldest).
        config["videos"] = added + videos
        if len(config["videos"]) > MAX_VIDEOS:
            dropped = len(config["videos"]) - MAX_VIDEOS
            config["videos"] = config["videos"][:MAX_VIDEOS]
            changes.append(f"youtube: capped videos at {MAX_VIDEOS} (dropped {dropped} oldest)")
    return added


def bot_thumbnails(config, changes):
    """Bot 2: fill missing thumbnails for YouTube videos."""
    for video in config["videos"]:
        if not isinstance(video, dict) or str(video.get("thumbnail") or "").strip():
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
    """Bot 5: check video + thumbnail links. Returns removed videos."""
    cache = {}
    kept, removed = [], []
    for video in config["videos"]:
        if not isinstance(video, dict):
            kept.append(video)
            continue
        title = video.get("title", "?")
        url = str(video.get("url") or "").strip()
        video_id = youtube_video_id(url)
        drop = False

        if url.startswith(("http://", "https://")):
            host = urllib.parse.urlparse(url).netloc.lower()
            if video_id:
                oembed = ("https://www.youtube.com/oembed?format=json&url="
                          + urllib.parse.quote(url, safe=""))
                status = check_url(oembed, cache)
                if status in (401, 404, 410):  # deleted / private video
                    if not video.get("broken"):
                        video["broken"] = True
                        changes.append(f"broken: marked YouTube video {title!r} broken (oEmbed {status})")
                elif status == 200 and video.get("broken"):
                    del video["broken"]
                    changes.append(f"broken: {title!r} is reachable again, cleared broken flag")
                else:
                    log(f"broken: YouTube check inconclusive for {title!r} (status {status}), leaving as-is")
            elif host in ("t.me", "telegram.me") or host.endswith(".t.me"):
                log(f"broken: skipping Telegram link for {title!r}")
            else:
                status = check_url(url, cache)
                if is_dead(status):
                    drop = True
                    removed.append(video)
                    changes.append(f"broken: removed dead direct link {title!r} ({status} {url})")
                elif status is None or status >= 400:
                    log(f"broken: direct link check inconclusive for {title!r} (status {status}), leaving as-is")
                elif video.get("broken"):
                    del video["broken"]
                    changes.append(f"broken: {title!r} is reachable again, cleared broken flag")

        if not drop:
            thumb = str(video.get("thumbnail") or "").strip()
            if thumb.startswith(("http://", "https://")):
                status = check_url(thumb, cache)
                if is_dead(status):
                    replacement = youtube_thumbnail(video_id) if video_id else ""
                    if replacement and replacement != thumb:
                        video["thumbnail"] = replacement
                        changes.append(f"broken: dead thumbnail for {title!r} reset to YouTube thumbnail")
                    elif not replacement:
                        video["thumbnail"] = ""
                        changes.append(f"broken: cleared dead thumbnail for {title!r} ({status})")
                    # replacement == thumb: the YouTube thumbnail itself is
                    # gone (deleted video); the oEmbed check above already
                    # flags the video, so leave the URL for the admin.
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
    return 0


if __name__ == "__main__":
    sys.exit(main())
