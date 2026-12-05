"""Instagram watchlist outliers via the official Business Discovery API.

Needs your own Instagram Business/Creator account connected to a Meta app:
  IG_USER_ID      - your Instagram professional account ID
  IG_ACCESS_TOKEN - a long-lived token with instagram_basic + pages permissions
It can read other Business/Creator accounts only (not personal accounts).
Reels are scored on views; photo/carousel posts are scored on likes.
"""
from __future__ import annotations

import re
import time

import requests

from .common import score_items


def parse_username(line: str) -> str | None:
    m = re.search(r"instagram\.com/([A-Za-z0-9._]+)", line)
    if m:
        return m.group(1).lower()
    m = re.fullmatch(r"@?([A-Za-z0-9._]+)", line.strip())
    return m.group(1).lower() if m else None


def fetch_account(session, version, user_id, token, username, limit):
    media = ("id,caption,media_type,media_product_type,permalink,timestamp,"
             "like_count,comments_count,view_count,thumbnail_url,media_url")
    fields = (f"business_discovery.username({username})"
              f"{{username,name,followers_count,profile_picture_url,media.limit({limit}){{{media}}}}}")
    for attempt in range(3):
        r = session.get(f"https://graph.facebook.com/{version}/{user_id}",
                        params={"fields": fields, "access_token": token}, timeout=30)
        if r.status_code == 200:
            return r.json().get("business_discovery")
        if r.status_code >= 500:
            time.sleep(2 * (attempt + 1))
            continue
        try:
            msg = r.json().get("error", {}).get("message", r.text[:200])
        except ValueError:
            msg = r.text[:200]
        raise RuntimeError(msg)
    raise RuntimeError("Instagram kept failing")


def run_instagram(lines, user_id, token, s, now, errors, stats, session=None) -> list[dict]:
    session = session or requests.Session()
    results, accounts = [], 0
    for line in lines:
        username = parse_username(line)
        if not username:
            errors.append(f"Couldn't read this Instagram link: {line}")
            continue
        try:
            acc = fetch_account(session, s["instagram_api_version"], user_id, token,
                                username, s["instagram_media_per_account"])
        except Exception as e:
            errors.append(f"Instagram @{username}: {e}")
            continue
        if not acc:
            continue
        accounts += 1
        creator = {
            "id": username,
            "name": acc.get("name") or username,
            "handle": "@" + acc.get("username", username),
            "url": f"https://www.instagram.com/{acc.get('username', username)}/",
            "avatar": acc.get("profile_picture_url", ""),
            "subs": acc.get("followers_count"),
        }
        items = []
        for m in (acc.get("media") or {}).get("data", []):
            is_reel = m.get("media_product_type") == "REELS" or m.get("media_type") == "VIDEO"
            views = m.get("view_count")
            likes = m.get("like_count")
            if is_reel and views is not None:
                fmt, metric, value = "reel", "views", views
            elif likes is not None:
                fmt, metric, value = ("reel" if is_reel else "post"), "likes", likes
            else:
                continue  # likes hidden and no views: nothing to compare
            if is_reel and metric == "likes":
                fmt = "reel_likes"  # keep separate baseline from view-scored reels
            caption = (m.get("caption") or "").strip()
            items.append({
                "platform": "instagram",
                "source": "watchlist",
                "format": fmt,
                "id": m["id"],
                "url": m.get("permalink", creator["url"]),
                "title": caption.split("\n")[0][:140] or "(no caption)",
                "thumbnail": m.get("thumbnail_url") or m.get("media_url") or "",
                "published_at": m["timestamp"],
                "value": value,
                "metric": metric,
                "views": views,
                "likes": likes,
                "comments": m.get("comments_count"),
                "duration": None,
                "keyword": None,
                "creator": creator,
            })
        for r in score_items(items, now, s):
            if r["format"] == "reel_likes":
                r["format"] = "reel"
            if r["score"] >= s["store_min_score"]:
                results.append(r)
    stats["ig_accounts"] = accounts
    return results
