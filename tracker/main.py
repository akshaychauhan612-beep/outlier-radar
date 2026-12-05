"""Daily run: python -m tracker.main

Reads config/, calls the APIs, writes docs/data/latest.json (+ a dated copy for history)
which the dashboard in docs/index.html displays.
"""
from __future__ import annotations

import os
import sys

from . import instagram, notify, youtube
from .niche import Niche
from .common import CONFIG, DATA, IST, iso, load_json, read_lines, save_json, utcnow


def main(session=None, now=None) -> int:
    now = now or utcnow()
    s = load_json(CONFIG / "settings.json", {})
    errors: list[str] = []
    stats: dict = {}
    items: list[dict] = []
    ran_any = False

    cache = load_json(DATA / "cache" / "channels.json", {})
    previous = load_json(DATA / "latest.json", {})
    prev_views = {i["id"]: i["value"] for i in previous.get("items", [])}

    yt_key = os.environ.get("YOUTUBE_API_KEY", "").strip()
    if yt_key:
        yt = youtube.YouTube(yt_key, session=session)
        watch_ids: set[str] = set()
        try:
            lines = read_lines(CONFIG / "youtube_watchlist.txt")
            docs: dict = {}
            wl = youtube.run_watchlist(yt, lines, cache, s, now, errors, stats, docs_by_channel=docs)
            items += wl
            watch_ids = set(cache.values())  # channels you already follow aren't 'discoveries'
            ran_any = True
            manual = read_lines(CONFIG / "keywords.txt")
            niche = Niche(docs, manual) if docs else None
            prev_bg = load_json(DATA / "cache" / "background.json", None)
            auto = niche.keywords(s.get("auto_keywords", 10), manual, prev_bg) if niche else []
            stats["auto_keywords"] = auto
            kws = manual + auto
            bg = youtube.popular_background(yt) if niche else None
            if kws:
                items += youtube.run_discovery(yt, kws, watch_ids, s, now, errors, stats,
                                               niche=niche, background=bg)
            if niche and niche.weights:
                stats["niche_terms"] = niche.top_terms(30)
                save_json(DATA / "cache" / "background.json", niche.background())
                disc = [i for i in items if i["source"] == "discovery"]
                stats["off_topic_hidden"] = sum(1 for i in disc if i.get("on_topic") is False)
        except youtube.QuotaExceeded as e:
            errors.append(f"{e}. Results so far were kept; it resets daily around 1 PM IST.")
            ran_any = True
        except Exception as e:
            errors.append(f"YouTube: {e}")
        stats["yt_quota_used"] = yt.used
    else:
        errors.append("YouTube skipped: add the YOUTUBE_API_KEY secret.")

    ig_id = os.environ.get("IG_USER_ID", "").strip()
    ig_token = os.environ.get("IG_ACCESS_TOKEN", "").strip()
    ig_lines = read_lines(CONFIG / "instagram_watchlist.txt")
    if ig_id and ig_token and ig_lines:
        items += instagram.run_instagram(ig_lines, ig_id, ig_token, s, now, errors, stats, session=session)
        ran_any = True
    elif ig_lines:
        stats["ig_status"] = "not_connected"

    if not ran_any:
        print("Nothing ran:", *errors, sep="\n- ")
        return 1

    for it in items:
        if it["id"] in prev_views:
            it["gain"] = it["value"] - prev_views[it["id"]]
    items.sort(key=lambda x: x["score"], reverse=True)

    local = now.astimezone(IST)
    report = {
        "generated_at": iso(now),
        "date": local.strftime("%Y-%m-%d"),
        "date_label": local.strftime("%a %d %b %Y"),
        "previous_run": previous.get("generated_at"),
        "settings": {k: s.get(k) for k in ("lookback_days", "discovery_days", "small_creator_max_subs",
                                            "store_min_score", "baseline_videos")},
        "stats": stats,
        "errors": errors,
        "items": items,
    }
    save_json(DATA / "latest.json", report)
    save_json(DATA / "archive" / f"{report['date']}.json", report)
    save_json(DATA / "cache" / "channels.json", cache, pretty=True)

    index = load_json(DATA / "index.json", {"dates": []})
    dates = sorted(set(index["dates"]) | {report["date"]}, reverse=True)
    keep = s.get("keep_days_of_history", 60)
    for old in dates[keep:]:
        (DATA / "archive" / f"{old}.json").unlink(missing_ok=True)
    save_json(DATA / "index.json", {"dates": dates[:keep], "updated": report["generated_at"]}, pretty=True)

    tg_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    tg_chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if tg_token and tg_chat:
        try:
            dash = s.get("dashboard_url") or os.environ.get("DASHBOARD_URL", "")
            notify.send_telegram(tg_token, tg_chat, notify.build_message(report, s.get("telegram_top_n", 8), dash))
        except Exception as e:
            print("Telegram failed:", e)

    print(f"Done: {len(items)} outliers saved, quota used {stats.get('yt_quota_used', 0)}")
    for e in errors:
        print(" -", e)
    return 0


if __name__ == "__main__":
    sys.exit(main())
