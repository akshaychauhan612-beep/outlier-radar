"""Shared helpers: time, files and the outlier scoring used by every platform."""
from __future__ import annotations

import datetime as dt
import json
import re
import statistics
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config"
DATA = ROOT / "docs" / "data"
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))


def utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def parse_time(value: str) -> dt.datetime:
    # Handles "2026-12-05T10:00:00Z" and "2026-12-05T10:00:00+0000"
    value = value.replace("Z", "+00:00")
    if re.search(r"[+-]\d{4}$", value):
        value = value[:-2] + ":" + value[-2:]
    return dt.datetime.fromisoformat(value)


def iso(t: dt.datetime) -> str:
    return t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def age_hours(item: dict, now: dt.datetime) -> float:
    return (now - parse_time(item["published_at"])).total_seconds() / 3600


def chunks(seq, n):
    seq = list(seq)
    for i in range(0, len(seq), n):
        yield seq[i:i + n]


def read_lines(path: Path) -> list[str]:
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            out.append(line)
    return out


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def save_json(path: Path, data, pretty: bool = False):
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, indent=2 if pretty else None,
                      separators=None if pretty else (",", ":"))
    path.write_text(text, encoding="utf-8")


def score_items(items: list[dict], now: dt.datetime, s: dict) -> list[dict]:
    """Score recent items against the creator's normal performance.

    Every item needs: id, format, published_at, value (the number we compare, e.g. views).
    The baseline ("normal") is the median value of the creator's most recent items of the
    SAME format (Shorts vs Shorts, long vs long) that are old enough to have settled
    (baseline_min_age_hours), never including the item being scored.
    Returns only items inside the lookback window that have enough history to judge.
    """
    lookback_h = s["lookback_days"] * 24
    min_age = s["baseline_min_age_hours"]
    by_format = defaultdict(list)
    for it in items:
        by_format[it["format"]].append(it)

    scored = []
    for fmt_items in by_format.values():
        fmt_items.sort(key=lambda x: x["published_at"], reverse=True)
        mature = [x for x in fmt_items if age_hours(x, now) >= min_age][: s["baseline_videos"] + 1]
        for it in fmt_items:
            age = age_hours(it, now)
            if age > lookback_h:
                continue
            base = [x["value"] for x in mature if x["id"] != it["id"]][: s["baseline_videos"]]
            if len(base) < s["baseline_min_videos"]:
                continue
            median = max(statistics.median(base), s["baseline_floor"])
            out = dict(it)
            out["baseline"] = round(median)
            out["baseline_n"] = len(base)
            out["score"] = round(it["value"] / median, 2)
            out["age_hours"] = round(age, 1)
            out["per_hour"] = round(it["value"] / max(age, 1))
            scored.append(out)
    return scored
