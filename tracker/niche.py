"""Learns your niche from the creators you follow, then:
1. suggests search keywords (phrases many of your creators use), and
2. scores how on-topic any other video is (0-100% "niche match").

No AI service needed: it's word statistics over your creators' titles, tags and descriptions.
A word counts for your niche when MANY of your creators use it (not just one) and it is
not something every random video says (checked against the day's search results).
"""
from __future__ import annotations

import math
import re
import statistics
from collections import Counter, defaultdict

STOP = set("""
a an the and or but if then so to of in on at by for from with without into onto over under up down out off
is are was were be been being am do does did doing have has had having can could will would shall should may might must
i me my we our you your he she it its they them their this that these those there here what which who whom whose why how when where
all any both each few more most other some such no nor not only own same than too very just also now ever even still yet
about above after again against before below between during through until while because as per via vs etc
get got make made use using used one two three first last next top best new free full part ep episode
video videos short shorts reel reels viral trending trend subscribe channel like likes share comment comments follow
youtube youtuber instagram insta yt fyp foryou explore watch link links description check click below today day days week
http https www com bit ly
hai hain ka ki ke ko se me mein main aur ye yeh woh wo kya kaise kaisa kare karo karna karein bhi na nahi ek apne apna
sabse wala wali wale tak par pe toh to liye diya kar raha rahi rhe ho hoga hogi sirf bas bhai log
2023 2024 2025 2026 2027
""".split())

WORD = re.compile(r"[a-z0-9ऀ-ॿঀ-৿਀-૿஀-௿ఀ-౿ಀ-೿']+")
URL = re.compile(r"https?://\S+|www\.\S+|\S+@\S+")


def tokens(text: str) -> list[str]:
    text = URL.sub(" ", (text or "").lower())
    return [w.strip("'") for w in WORD.findall(text)
            if len(w) > 1 and not w.isdigit() and w.strip("'") not in STOP]


def terms(text: str) -> set[str]:
    t = tokens(text)
    return set(t) | {f"{a} {b}" for a, b in zip(t, t[1:])}


def doc_text(v: dict) -> str:
    title = v.get("title", "")
    return " ".join([title, title, " ".join(v.get("tags") or []), (v.get("desc") or "")[:300]])


class Niche:
    def __init__(self, docs_by_channel: dict[str, list[dict]]):
        """docs_by_channel: channel id -> list of video dicts (title, tags, desc)."""
        self.n_channels = max(len(docs_by_channel), 1)
        cover = Counter()
        phrase_cover = Counter()
        self.docs = []
        for cid, vids in docs_by_channel.items():
            seen, seen_ph = set(), set()
            for v in vids:
                tset = terms(doc_text(v))
                self.docs.append(tset)
                seen |= tset
                for tag in v.get("tags") or []:
                    tag = " ".join(tokens(tag))
                    if 2 <= len(tag.split()) <= 4:
                        seen_ph.add(tag)
                tt = tokens(v.get("title", ""))
                seen_ph |= {f"{a} {b}" for a, b in zip(tt, tt[1:])}
            cover.update(seen)
            phrase_cover.update(seen_ph)
        self.cover = {t: c / self.n_channels for t, c in cover.items() if c >= 2}
        self.phrase_cover = phrase_cover
        self.weights = dict(self.cover)
        self.ref = 1.0

    def keywords(self, n: int, exclude: list[str]) -> list[str]:
        """Phrases used by the most different creators you follow."""
        ex = {" ".join(tokens(k)) for k in exclude}
        out = []
        for ph, c in self.phrase_cover.most_common():
            if c < 3 or len(out) >= n:
                break
            if ph in ex or any(ph in e or e in ph for e in ex) or any(ph in o or o in ph for o in out):
                continue
            out.append(ph)
        return out

    def calibrate(self, background_texts: list[str]):
        """Down-weight words that every video uses (e.g. 'ai' when all searches are about AI),
        then set the 100% reference to a typical video from your own creators."""
        bg = [terms(t) for t in background_texts] + self.docs
        n = len(bg) or 1
        df = Counter()
        for d in bg:
            df.update(d & self.cover.keys())
        self.weights = {t: c * math.log((n + 1) / (df[t] + 1)) for t, c in self.cover.items()}
        own = sorted(self._raw(d) for d in self.docs)
        self.ref = (statistics.median(own) if own else 1.0) or 1.0

    def _raw(self, tset: set[str]) -> float:
        hit = [self.weights[t] for t in tset if t in self.weights]
        return sum(hit) / math.sqrt(len(tset) + 4)

    def match(self, text: str) -> float:
        """0-1: how close a video is to your niche (1 = like a typical video from your creators)."""
        return round(min(1.0, self._raw(terms(text)) / self.ref), 3)

    def top_terms(self, n=25) -> list[str]:
        return [t for t, _ in sorted(self.weights.items(), key=lambda kv: -kv[1])[:n]]
