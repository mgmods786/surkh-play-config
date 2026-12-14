#!/usr/bin/env python3
"""WatanFlix Facebook bot.

Posts ONE new/latest movie per run to the WatanFlix Facebook Page
(WatanflixOffiicial) via the official Graph API: poster photo,
name/year/category and the download link. No hashtags.

Runs 5x/day from .github/workflows/facebook.yml
(09/12/15/18/21 Asia/Kabul).

Secrets (GitHub repo secrets, never hardcode, never send in chat):
  FACEBOOK_PAGE_TOKEN  - Page access token for the WatanFlix Page
  FACEBOOK_PAGE_ID     - numeric Facebook Page ID
If either secret is missing the bot skips safely (exit 0, no post).

Dedupe: posted movie IDs are stored in config.json as
"facebookPostedIds", so a movie is never posted twice.
Stdlib only. Use --dry-run to preview without posting or saving.
"""
import argparse
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config.json"
APP_LINK = "https://watanflix.pages.dev/"
GRAPH_VERSION = "v21.0"
MAX_PER_RUN = 1


def movie_id(video):
    url = str(video.get("url") or "")
    m = re.search(r"(?:v=|youtu\.be/|/shorts/)([A-Za-z0-9_-]{6,})", url)
    return m.group(1) if m else url.strip().lower()


def pick_movie(config):
    """Newest unposted movie. config videos are latest-first; prefer
    verified recent years, then catalogue order."""
    posted = set(config.get("facebookPostedIds") or [])
    videos = [v for v in config.get("videos") or []
              if isinstance(v, dict) and movie_id(v) and movie_id(v) not in posted
              and str(v.get("title") or "").strip()]
    if not videos:
        return None
    def rank(item):
        idx, v = item
        year = v.get("year") if isinstance(v.get("year"), int) else 0
        if year > 2026:  # future/unreleased: never promote first
            year = 0
        return (-year, idx)
    return min(enumerate(videos), key=rank)[1]


def caption(video):
    title = str(video.get("title") or "New Movie").strip()
    year = video.get("year")
    if year and not title.endswith(f"({year})"):
        title = f"{title} ({year})"
    cat = str(video.get("category") or video.get("playlist") or "Movie").strip()
    return (f"🎬 {title}\n"
            f"📂 {cat}\n"
            f"▶️ Watch on WatanFlix\n"
            f"Download: {APP_LINK}")


def post_to_facebook(page_id, token, video):
    text = caption(video)
    photo = str(video.get("thumbnail") or "")
    if photo.startswith("https://"):
        endpoint = f"https://graph.facebook.com/{GRAPH_VERSION}/{page_id}/photos"
        payload = {"url": photo, "caption": text, "access_token": token}
    else:
        endpoint = f"https://graph.facebook.com/{GRAPH_VERSION}/{page_id}/feed"
        payload = {"message": text, "link": APP_LINK, "access_token": token}
    req = urllib.request.Request(
        endpoint,
        data=urllib.parse.urlencode(payload).encode(),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        result = json.loads(resp.read().decode())
    if not (result.get("id") or result.get("post_id")):
        raise RuntimeError(f"Facebook API returned no post id: {result}")
    return result.get("post_id") or result.get("id")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true",
                        help="preview the next post; do not post or save state")
    args = parser.parse_args()

    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    video = pick_movie(config)
    if not video:
        print("facebook: no unposted movie, nothing to do")
        return 0

    if args.dry_run:
        print("facebook: DRY RUN, would post 1 movie:")
        print(caption(video))
        print("poster:", video.get("thumbnail") or "(none, text post)")
        return 0

    token = os.environ.get("FACEBOOK_PAGE_TOKEN", "").strip()
    page_id = os.environ.get("FACEBOOK_PAGE_ID", "").strip()
    if not token or not page_id:
        missing = [n for n, v in (("FACEBOOK_PAGE_TOKEN", token),
                                  ("FACEBOOK_PAGE_ID", page_id)) if not v]
        print(f"facebook: skipping safely, secret(s) not set: {', '.join(missing)}")
        return 0

    post_id = post_to_facebook(page_id, token, video)
    posted = sorted(set(config.get("facebookPostedIds") or []) | {movie_id(video)})
    config["facebookPostedIds"] = posted
    CONFIG_PATH.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    print(f"facebook: posted {video.get('title')!r} post_id={post_id}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
