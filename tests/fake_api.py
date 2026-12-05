"""A fake YouTube + Instagram API with fictional creators, for offline tests and the demo data.
None of these channels, names or numbers are real."""
from __future__ import annotations

import datetime as dt
import random
from urllib.parse import urlparse

NOW = dt.datetime(2026, 12, 6, 3, 30, tzinfo=dt.timezone.utc)

TITLES_LONG = [
    "I built an AI agent that answers every client email",
    "n8n for absolute beginners: your first automation in 20 minutes",
    "The 5 AI tools I actually pay for",
    "How I edit a talking-head video in 15 minutes",
    "This after effects trick replaced 3 plugins",
    "Building a lead-gen machine with Claude and Google Sheets",
    "I tried every AI video generator so you don't have to",
    "Motion graphics that make viewers stay: 7 rules",
    "Faceless channel case study: 0 to 40K in 60 days",
    "Selling AI automation to local businesses (full process)",
    "My entire editing workflow, start to finish",
    "Why your thumbnails get ignored",
]
TITLES_SHORT = [
    "This AI tool edits for you",
    "One prompt, full ad",
    "Stop doing this in Premiere",
    "AI se 1 minute mein video",
    "The cleanest text reveal",
    "3D camera in 30 seconds",
    "This automation saves 10 hours a week",
    "Glow effect without plugins",
]


class Resp:
    def __init__(self, data=None, status=200):
        self._d, self.status_code = data, status
        self.text = "" if data is None else str(data)[:200]

    def json(self):
        return self._d


def vid_id(n: int) -> str:
    return f"Vd{n:09d}"


def ch_id(n: int) -> str:
    return "UC" + f"demo{n:018d}"


class World:
    def __init__(self, seed=7):
        rnd = random.Random(seed)
        self.channels, self.videos, self.handles = {}, {}, {}
        n_vid = 0
        specs = [
            # name, handle, subs, long_base, short_base, outliers [(fmt, hours_ago, multiplier)]
            ("Automate with Riya", "automatewithriya", 182000, 24000, 9000, [("long", 30, 14.2)]),
            ("NodeCraft", "nodecraft", 64000, 8000, 3000, [("short", 20, 6.3)]),
            ("Frame by Kabir", "framebykabir", 310000, 41000, 22000, [("long", 70, 6.6), ("short", 12, 11.8)]),
            ("Studio Halcyon", "studiohalcyon", 29000, 3500, 1800, []),
            ("Pixel Forge", "pixelforge", 845000, 120000, 60000, [("short", 50, 7.9)]),
            ("Agent Notes", "agentnotes", 12000, 1500, 900, [("long", 90, 23.5)]),
            ("Motion Mela", "motionmela", 97000, 11000, 5200, [("short", 40, 3.6)]),
            ("Tool Tuesday", "tooltuesday", 450000, 52000, 30000, []),
            # small creators found by search
            ("Edits by Meher", "editsbymeher", 480, 0, 1100, [("short", 26, 92.0)]),
            ("Rohan Automates", "rohanautomates", 2100, 900, 600, [("long", 60, 41.0)]),
            ("Clip Theory", "cliptheory", 3700, 2200, 1500, [("short", 18, 12.5)]),
            ("Desi AI Lab", "desiailab", 4600, 2600, 1700, [("long", 44, 8.2), ("short", 80, 5.6)]),
            ("Quiet Render", "quietrender", 950, 400, 300, [("short", 34, 215.0)]),
            ("Big Search Channel", "bigsearch", 2_400_000, 900000, 400000, []),
        ]
        for ci, (name, handle, subs, lb, sb, outs) in enumerate(specs):
            cid = ch_id(ci)
            self.handles[handle.lower()] = cid
            ch = {"id": cid, "name": name, "handle": "@" + handle, "subs": subs, "long": [], "short": []}
            for fmt, base in (("long", lb), ("short", sb)):
                if not base:
                    continue
                count = 24 if fmt == "long" else 30
                gap = 72 if fmt == "long" else 26
                for k in range(count):
                    hours = 6 + k * gap + rnd.randint(0, 10)
                    views = int(base * rnd.uniform(0.45, 1.7) * min(1, hours / 60) ** 0.5)
                    n_vid += 1
                    v = {"id": vid_id(n_vid), "channel": cid, "fmt": fmt, "hours": hours, "views": views,
                         "title": rnd.choice(TITLES_LONG if fmt == "long" else TITLES_SHORT),
                         "duration": rnd.randint(420, 1500) if fmt == "long" else rnd.randint(15, 59)}
                    self.videos[v["id"]] = v
                    ch[fmt].append(v["id"])
            for fmt, hours, mult in outs:
                base = lb if fmt == "long" else sb
                n_vid += 1
                v = {"id": vid_id(n_vid), "channel": cid, "fmt": fmt, "hours": hours, "views": int(base * mult),
                     "title": rnd.choice(TITLES_LONG if fmt == "long" else TITLES_SHORT),
                     "duration": rnd.randint(420, 1500) if fmt == "long" else rnd.randint(15, 59)}
                self.videos[v["id"]] = v
                ch[fmt].append(v["id"])
            for fmt in ("long", "short"):
                ch[fmt].sort(key=lambda i: self.videos[i]["hours"])
            self.channels[cid] = ch
        self.search_pool = [v for v in self.videos.values() if v["hours"] <= 96]

    # --- YouTube endpoints ---
    def yt(self, ep, p):
        ids = p.get("id", "").split(",") if p.get("id") else []
        if ep == "channels":
            if "forHandle" in p:
                cid = self.handles.get(p["forHandle"].lower())
                return {"items": [{"id": cid}] if cid else []}
            return {"items": [self._channel(i) for i in ids if i in self.channels]}
        if ep == "playlistItems":
            pid = p["playlistId"]
            pref, rest = pid[:4], pid[4:]
            cid = "UC" + rest if pref in ("UULF", "UUSH") else "UC" + pid[2:]
            ch = self.channels.get(cid)
            if not ch:
                return None
            if pref == "UULF":
                lst = ch["long"]
            elif pref == "UUSH":
                lst = ch["short"]
            else:
                lst = sorted(ch["long"] + ch["short"], key=lambda i: self.videos[i]["hours"])
            if not lst:
                return None
            n = int(p.get("maxResults", 5))
            return {"items": [{"contentDetails": {"videoId": i}} for i in lst[:n]]}
        if ep == "videos":
            return {"items": [self._video(i) for i in ids if i in self.videos]}
        if ep == "search":
            q = p["q"].lower()
            pool = [v for v in self.search_pool if (sum(map(ord, q)) + int(v["id"][2:])) % 3 == 0 or v["views"] > 20000]
            pool.sort(key=lambda v: -v["views"])
            return {"items": [{"id": {"videoId": v["id"]}} for v in pool[:50]]}
        return None

    def _channel(self, cid):
        ch = self.channels[cid]
        return {"id": cid,
                "snippet": {"title": ch["name"], "customUrl": ch["handle"],
                            "thumbnails": {"default": {"url": ""}}},
                "statistics": {"subscriberCount": str(ch["subs"]), "hiddenSubscriberCount": False},
                "contentDetails": {"relatedPlaylists": {"uploads": "UU" + cid[2:]}}}

    def _video(self, i):
        v = self.videos[i]
        ch = self.channels[v["channel"]]
        pub = NOW - dt.timedelta(hours=v["hours"])
        d = v["duration"]
        return {"id": i,
                "snippet": {"title": v["title"], "channelId": v["channel"], "channelTitle": ch["name"],
                            "publishedAt": pub.strftime("%Y-%m-%dT%H:%M:%SZ"),
                            "thumbnails": {"medium": {"url": ""}}, "liveBroadcastContent": "none"},
                "statistics": {"viewCount": str(v["views"]), "likeCount": str(v["views"] // 25),
                               "commentCount": str(v["views"] // 400)},
                "contentDetails": {"duration": f"PT{d // 60}M{d % 60}S"}}

    # --- Instagram ---
    def ig(self, username):
        rnd = random.Random(username)
        base = rnd.randint(4000, 60000)
        media = []
        for k in range(30):
            hours = 10 + k * 40
            mult = rnd.uniform(0.5, 1.6)
            if k == 1 and username in ("reelsbyaanya", "cutcraft"):
                mult = 9.5 if username == "cutcraft" else 17.0
            reel = k % 3 != 2
            m = {"id": f"ig{username}{k}", "caption": rnd.choice(TITLES_SHORT), "media_type": "VIDEO" if reel else "IMAGE",
                 "media_product_type": "REELS" if reel else "FEED",
                 "permalink": f"https://www.instagram.com/p/demo{k}/",
                 "timestamp": (NOW - dt.timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%S+0000"),
                 "like_count": int(base * mult / 20), "comments_count": int(base * mult / 300)}
            if reel:
                m["view_count"] = int(base * mult)
            media.append(m)
        return {"business_discovery": {"username": username, "name": username.title(),
                                       "followers_count": base * 6, "media": {"data": media}}}


class FakeSession:
    def __init__(self, world=None):
        self.world = world or World()
        self.calls = []

    def get(self, url, params=None, timeout=None):
        params = dict(params or {})
        self.calls.append((url, params))
        u = urlparse(url)
        if "googleapis.com" in u.netloc:
            ep = u.path.rsplit("/", 1)[-1]
            data = self.world.yt(ep, params)
            return Resp(data, 200) if data is not None else Resp({"error": "notFound"}, 404)
        if "graph.facebook.com" in u.netloc:
            f = params["fields"]
            username = f.split("username(")[1].split(")")[0]
            return Resp(self.world.ig(username))
        return Resp({"error": "unknown"}, 404)
