"""Offline end-to-end test: python -m tests.test_run [--demo OUT_DIR]
Runs the real pipeline against the fake API and checks the results."""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

from tracker import common, main as main_mod, youtube
from tests.fake_api import NOW, FakeSession


def setup(tmp: Path):
    cfg = tmp / "config"
    cfg.mkdir()
    real = common.CONFIG
    (cfg / "settings.json").write_text((real / "settings.json").read_text())
    (cfg / "youtube_watchlist.txt").write_text("\n".join([
        "https://www.youtube.com/@automatewithriya/videos", "https://www.youtube.com/@NodeCraft",
        "https://www.youtube.com/@framebykabir/shorts?x=1", "https://www.youtube.com/@studiohalcyon",
        "https://www.youtube.com/@pixelforge", "https://www.youtube.com/@agentnotes",
        "https://www.youtube.com/@motionmela", "https://www.youtube.com/@tooltuesday",
        "https://www.youtube.com/watch?v=Vd000000003", "https://youtu.be/Vd000000060",
        "https://www.youtube.com/@doesnotexist", "not a link",
    ]))
    (cfg / "keywords.txt").write_text("n8n automation\nAI video editing\nafter effects tutorial\nAI tools hindi\n")
    (cfg / "instagram_watchlist.txt").write_text(
        "https://www.instagram.com/reelsbyaanya/\n@cutcraft\nhttps://www.instagram.com/plainframes/\n")
    data = tmp / "docs" / "data"
    for mod in (common, main_mod):
        mod.CONFIG, mod.DATA = cfg, data
    return data


def run(demo_out: str | None = None):
    tmp = Path(tempfile.mkdtemp())
    data = setup(tmp)
    os.environ.update(YOUTUBE_API_KEY="fake", IG_USER_ID="1", IG_ACCESS_TOKEN="fake")
    os.environ.pop("TELEGRAM_BOT_TOKEN", None)
    sess = FakeSession()
    assert main_mod.main(session=sess, now=NOW) == 0
    rep = json.loads((data / "latest.json").read_text())
    items = rep["items"]
    by_src = {}
    for i in items:
        by_src.setdefault((i["platform"], i["source"]), []).append(i)

    # parsing
    assert youtube.parse_input("https://www.youtube.com/@Amine-Hn/videos") == ("handle", "Amine-Hn")
    assert youtube.parse_input("https://www.youtube.com/@InsiderForce/shorts?sttick=0") == ("handle", "InsiderForce")
    assert youtube.parse_input("https://www.youtube.com/watch?v=ufboGVIof_k") == ("video", "ufboGVIof_k")
    assert youtube.parse_input("https://youtube.com/shorts/abcdefghijk?feature=share") == ("video", "abcdefghijk")
    assert youtube.iso_duration("PT1H2M3S") == 3723 and youtube.iso_duration("PT45S") == 45

    names = lambda src: {(i["creator"]["name"], i["format"]) for i in by_src.get(src, []) if i["score"] >= 5}
    wl = names(("youtube", "watchlist"))
    for expect in [("Automate with Riya", "long"), ("NodeCraft", "short"), ("Frame by Kabir", "short"),
                   ("Frame by Kabir", "long"), ("Pixel Forge", "short"), ("Agent Notes", "long")]:
        assert expect in wl, (expect, wl)
    disc = by_src.get(("youtube", "discovery"), [])
    dn = {i["creator"]["name"] for i in disc}
    assert {"Edits by Meher", "Rohan Automates", "Quiet Render"} <= dn, dn
    assert "Big Search Channel" not in dn and "Automate with Riya" not in dn
    assert all(i["creator"]["subs"] < 5000 for i in disc)
    assert all(i["keyword"] for i in disc)
    ig = names(("instagram", "watchlist"))
    assert ("Reelsbyaanya", "reel") in ig and ("Cutcraft", "reel") in ig, ig
    # scores sane
    top = max(disc, key=lambda i: i["score"])
    assert top["creator"]["name"] == "Quiet Render" and top["score"] > 100, top["score"]
    assert any("doesnotexist" in e for e in rep["errors"])
    assert any("not a link" in e for e in rep["errors"])
    assert rep["stats"]["yt_quota_used"] < 5000, rep["stats"]

    # second run next day -> gain computed, archive + index kept
    import datetime as dt
    assert main_mod.main(session=sess, now=NOW + dt.timedelta(days=1)) == 0
    idx = json.loads((data / "index.json").read_text())
    assert len(idx["dates"]) == 2

    print(f"OK: {len(items)} items | watchlist {len(by_src.get(('youtube','watchlist'),[]))}, "
          f"discovery {len(disc)}, instagram {len(by_src.get(('instagram','watchlist'),[]))} | "
          f"quota {rep['stats']['yt_quota_used']} | errors {len(rep['errors'])}")
    if demo_out:
        os.environ.pop("YOUTUBE_API_KEY")
        # regenerate a clean single-day demo
        shutil.rmtree(data)
        os.environ["YOUTUBE_API_KEY"] = "fake"
        main_mod.main(session=FakeSession(), now=NOW)
        rep = json.loads((data / "latest.json").read_text())
        rep["errors"] = [e for e in rep["errors"] if "doesnotexist" not in e and "not a link" not in e]
        rep["demo"] = True
        Path(demo_out).write_text(json.dumps(rep, ensure_ascii=False))
        print("demo written", demo_out)


if __name__ == "__main__":
    run(sys.argv[2] if len(sys.argv) > 2 and sys.argv[1] == "--demo" else None)
