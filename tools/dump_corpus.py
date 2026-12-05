"""Fetch the public RSS feed (last 15 uploads) of every followed channel. Uses no API quota.
Writes tools/corpus.json for tuning the niche filter offline."""
import json, sys, xml.etree.ElementTree as ET
from pathlib import Path
import requests
root = Path(__file__).resolve().parent.parent
ids = sorted(set(json.loads((root / "docs/data/cache/channels.json").read_text()).values()))
ns = {"a": "http://www.w3.org/2005/Atom", "m": "http://search.yahoo.com/mrss/"}
out = {}
for cid in ids:
    r = requests.get(f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}", timeout=30)
    if r.status_code != 200:
        print(cid, r.status_code); continue
    x = ET.fromstring(r.content)
    out[cid] = [{"title": e.findtext("a:title", "", ns),
                 "desc": (e.findtext("m:group/m:description", "", ns) or "")[:400]} for e in x.findall("a:entry", ns)]
(root / "tools/corpus.json").write_text(json.dumps(out, ensure_ascii=False))
print(len(out), "channels", sum(map(len, out.values())), "videos")
