"""YouTube: watchlist outliers (Idea 1) and small-creator discovery (Idea 2).

Uses the official YouTube Data API v3. Quota per day is 10,000 units by default:
search = 100 units each, everything else = 1 unit per call (up to 50 items per call).
"""
from __future__ import annotations

import datetime as dt
import re
import time

import requests

from .common import chunks, iso, score_items
from .niche import doc_text

API = "https://www.googleapis.com/youtube/v3"
COST = {"search": 100}


class QuotaExceeded(Exception):
    pass


class YouTube:
    def __init__(self, key: str, session=None):
        self.key = key
        self.s = session or requests.Session()
        self.used = 0

    def get(self, endpoint: str, **params):
        params["key"] = self.key
        last = ""
        for attempt in range(3):
            r = self.s.get(f"{API}/{endpoint}", params=params, timeout=30)
            self.used += COST.get(endpoint, 1)
            if r.status_code == 200:
                return r.json()
            if r.status_code == 404:
                return None
            body = r.text[:400]
            if r.status_code == 403 and ("quota" in body.lower() or "rateLimit" in body):
                raise QuotaExceeded("YouTube daily quota used up")
            if r.status_code >= 500 or r.status_code == 429:
                last = body
                time.sleep(2 * (attempt + 1))
                continue
            raise RuntimeError(f"YouTube {endpoint} error {r.status_code}: {body}")
        raise RuntimeError(f"YouTube {endpoint} kept failing: {last}")


# ---------- parsing ----------

def parse_input(line: str):
    """Turn any YouTube link into ('video'|'channel'|'handle', value)."""
    m = re.search(r"(?:[?&]v=|youtu\.be/|/shorts/|/live/|/embed/)([A-Za-z0-9_-]{11})", line)
    if m:
        return ("video", m.group(1))
    m = re.search(r"/channel/(UC[A-Za-z0-9_-]{22})", line)
    if m:
        return ("channel", m.group(1))
    m = re.search(r"@([\w.\-]+)", line)
    if m:
        return ("handle", m.group(1))
    if re.fullmatch(r"UC[A-Za-z0-9_-]{22}", line):
        return ("channel", line)
    return None


def iso_duration(value: str) -> int:
    m = re.fullmatch(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", value or "")
    if not m:
        return 0
    d, h, mi, s = (int(x) if x else 0 for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def best_thumb(snippet: dict) -> str:
    th = snippet.get("thumbnails") or {}
    for k in ("medium", "high", "standard", "default"):
        if k in th:
            return th[k]["url"]
    return ""


# ---------- API helpers ----------

def resolve_channel_ids(yt: YouTube, lines: list[str], cache: dict, errors: list) -> list[str]:
    ids, videos = [], []
    for line in lines:
        parsed = parse_input(line)
        if not parsed:
            errors.append(f"Couldn't read this YouTube link: {line}")
            continue
        kind, val = parsed
        if kind == "channel":
            ids.append(val)
        elif kind == "handle":
            key = "@" + val.lower()
            if key not in cache:
                d = yt.get("channels", part="id", forHandle=val) or {}
                items = d.get("items") or []
                if not items:
                    errors.append(f"No YouTube channel found for @{val}")
                    continue
                cache[key] = items[0]["id"]
            ids.append(cache[key])
        else:
            videos.append(val)

    missing = [v for v in videos if "v:" + v not in cache]
    for part in chunks(missing, 50):
        d = yt.get("videos", part="snippet", id=",".join(part)) or {}
        for it in d.get("items", []):
            cache["v:" + it["id"]] = it["snippet"]["channelId"]
    for v in videos:
        if "v:" + v in cache:
            ids.append(cache["v:" + v])
        else:
            errors.append(f"Video {v} not found (deleted or private?)")
    return list(dict.fromkeys(ids))


def channel_info(yt: YouTube, ids) -> dict:
    out = {}
    for part in chunks(ids, 50):
        d = yt.get("channels", part="snippet,statistics,contentDetails", id=",".join(part)) or {}
        for it in d.get("items", []):
            sn, st = it["snippet"], it.get("statistics", {})
            handle = sn.get("customUrl", "")
            out[it["id"]] = {
                "id": it["id"],
                "name": sn.get("title", ""),
                "handle": handle,
                "url": f"https://www.youtube.com/{handle}" if handle else f"https://www.youtube.com/channel/{it['id']}",
                "avatar": best_thumb(sn),
                "subs": None if st.get("hiddenSubscriberCount") else int(st.get("subscriberCount", 0)),
                "uploads": it["contentDetails"]["relatedPlaylists"]["uploads"],
            }
    return out


def playlist_ids(yt: YouTube, playlist: str, n: int):
    d = yt.get("playlistItems", part="contentDetails", playlistId=playlist, maxResults=min(n, 50))
    if d is None:
        return None
    return [it["contentDetails"]["videoId"] for it in d.get("items", [])]


def video_details(yt: YouTube, ids) -> list[dict]:
    out = []
    for part in chunks(ids, 50):
        d = yt.get("videos", part="snippet,statistics,contentDetails", id=",".join(part)) or {}
        for it in d.get("items", []):
            sn, st = it["snippet"], it.get("statistics", {})
            if sn.get("liveBroadcastContent") in ("live", "upcoming"):
                continue
            out.append({
                "id": it["id"],
                "title": sn.get("title", ""),
                "channel_id": sn["channelId"],
                "published_at": sn["publishedAt"],
                "thumbnail": best_thumb(sn),
                "views": int(st.get("viewCount", 0)),
                "likes": int(st["likeCount"]) if "likeCount" in st else None,
                "comments": int(st["commentCount"]) if "commentCount" in st else None,
                "duration": iso_duration(it.get("contentDetails", {}).get("duration", "")),
                "tags": sn.get("tags") or [],
                "desc": (sn.get("description") or "")[:400],
            })
    return out


def channel_videos(yt: YouTube, ch: dict, s: dict, extra_ids=()) -> list[dict]:
    """Recent videos of a channel, each tagged 'short' or 'long'.

    YouTube keeps hidden per-channel playlists: UULF... = long videos, UUSH... = Shorts.
    That splits formats exactly. If they ever stop working we fall back to the normal
    uploads list and treat anything up to short_max_seconds as a Short.
    """
    n = s["baseline_videos"] + 8
    base = ch["id"][2:]
    longs = playlist_ids(yt, "UULF" + base, n)
    shorts = playlist_ids(yt, "UUSH" + base, n)
    fmt = {}
    if longs is not None or shorts is not None:
        for v in longs or []:
            fmt[v] = "long"
        for v in shorts or []:
            fmt[v] = "short"
        ids = list(fmt)
    else:
        ids = playlist_ids(yt, ch["uploads"], 50) or []
    ids += [v for v in extra_ids if v not in ids]
    vids = video_details(yt, ids)
    for v in vids:
        v["format"] = fmt.get(v["id"]) or ("short" if 0 < v["duration"] <= s["short_max_seconds"] else "long")
    return vids


def to_item(v: dict, ch: dict, source: str, keyword: str | None = None) -> dict:
    is_short = v["format"] == "short"
    return {
        "platform": "youtube",
        "source": source,
        "format": v["format"],
        "id": v["id"],
        "url": f"https://www.youtube.com/shorts/{v['id']}" if is_short else f"https://www.youtube.com/watch?v={v['id']}",
        "title": v["title"],
        "thumbnail": v["thumbnail"],
        "published_at": v["published_at"],
        "value": v["views"],
        "metric": "views",
        "views": v["views"],
        "likes": v["likes"],
        "comments": v["comments"],
        "duration": v["duration"],
        "keyword": keyword,
        "creator": {k: ch.get(k) for k in ("id", "name", "handle", "url", "avatar", "subs")},
    }


# ---------- background for the niche check ----------

def popular_background(yt: YouTube, regions=("IN", "US"), pages=2) -> list[str]:
    """Titles + tags of YouTube's most popular videos: a sample of 'any random video'."""
    texts = []
    for region in regions:
        token = None
        for _ in range(pages):
            params = dict(part="snippet", chart="mostPopular", regionCode=region, maxResults=50)
            if token:
                params["pageToken"] = token
            d = yt.get("videos", **params) or {}
            for it in d.get("items", []):
                sn = it.get("snippet", {})
                texts.append(doc_text({"title": sn.get("title", ""), "tags": sn.get("tags") or []}))
            token = d.get("nextPageToken")
            if not token:
                break
    return texts


# ---------- Idea 1 ----------

def run_watchlist(yt: YouTube, lines, cache, s, now, errors, stats, docs_by_channel=None) -> list[dict]:
    ids = resolve_channel_ids(yt, lines, cache, errors)
    chans = channel_info(yt, ids)
    stats["yt_channels"] = len(chans)
    results, scanned = [], 0
    for cid in ids:
        ch = chans.get(cid)
        if not ch:
            continue
        try:
            vids = channel_videos(yt, ch, s)
        except QuotaExceeded:
            raise
        except Exception as e:  # one broken channel shouldn't stop the run
            errors.append(f"{ch['name']}: {e}")
            continue
        scanned += len(vids)
        if docs_by_channel is not None:
            docs_by_channel[cid] = vids
        items = [to_item(v, ch, "watchlist") for v in vids]
        results += score_items(items, now, s)
    stats["yt_videos_scanned"] = scanned
    return [r for r in results if r["score"] >= s["store_min_score"]]


# ---------- Idea 2 ----------

def run_discovery(yt: YouTube, keywords, skip_channels: set, s, now, errors, stats, niche=None,
                  background=None) -> list[dict]:
    after = iso(now - dt.timedelta(days=s["discovery_days"]))
    found: dict[str, str] = {}
    searches = 0
    for kw in keywords:
        if searches >= s["max_searches_per_day"]:
            errors.append(f"Search cap reached; skipped {len(keywords) - searches} keyword(s). Raise max_searches_per_day to include them.")
            break
        params = dict(part="snippet", q=kw, type="video", order="viewCount",
                      publishedAfter=after, maxResults=50)
        if s.get("discovery_region"):
            params["regionCode"] = s["discovery_region"]
        d = yt.get("search", **params) or {}
        searches += 1
        for it in d.get("items", []):
            vid = (it.get("id") or {}).get("videoId")
            if vid:
                found.setdefault(vid, kw)
    stats["searches"] = searches
    stats["discovery_videos_seen"] = len(found)

    all_vids = video_details(yt, list(found))
    if niche is not None:
        niche.calibrate(background or [doc_text(v) for v in all_vids])
    vids = [v for v in all_vids if v["views"] >= s["discovery_min_views"]]
    chans = channel_info(yt, {v["channel_id"] for v in vids})
    small = {cid: c for cid, c in chans.items()
             if c["subs"] is not None and c["subs"] < s["small_creator_max_subs"] and cid not in skip_channels}
    stats["small_channels_checked"] = len(small)

    results = []
    for cid, ch in small.items():
        cands = {v["id"] for v in vids if v["channel_id"] == cid}
        try:
            history = channel_videos(yt, ch, s, extra_ids=cands)
        except QuotaExceeded:
            raise
        except Exception as e:
            errors.append(f"{ch['name']}: {e}")
            continue
        by_id = {v["id"]: v for v in history}
        items = [to_item(v, ch, "discovery", found.get(v["id"])) for v in history]
        for r in score_items(items, now, s):
            if r["id"] in cands and r["score"] >= s["store_min_score"]:
                r["tags"] = (by_id[r["id"]].get("tags") or [])[:12]   # kept for tuning the niche check
                if niche is not None:
                    r["match"] = niche.match(doc_text(by_id[r["id"]]))
                    r["on_topic"] = r["match"] >= s.get("min_niche_match", 0.35)
                results.append(r)
    return results
