"""Learns your niche from the creators you follow, then:
1. suggests extra search keywords (phrases several of your creators use), and
2. scores how on-topic any other video is (0-100% "niche match").

No AI service needed. A word counts as "your niche" when several of your creators use it
AND it is much rarer in the day's random search results. Words that random results use a
lot but your creators never do (e.g. "freefire", "lipstick") count against a video.
"""
from __future__ import annotations

import math
import re
from collections import Counter

STOP = set("""
a an the and or but if then so to of in on at by for from with without into onto over under up down out off
is are was were be been being am do does did doing done have has had having can could will would shall should may might must
i me my mine we us our ours you your yours he him his she her it its they them their this that these those there here
what which who whom whose why how when where all any both each few more most other some such no nor not only own same
than too very just also now ever even still yet about above after again against before below between during through
until while because as per via vs etc ok okay yes yeah oh wow hey hi hello
get gets got getting make makes made making use uses used using way ways work works working try tried tries trying
see seen look looks looking give gives gave take takes took turn turns turned go goes going went come comes came
know knows want wants need needs say says said tell tells told think show shows showed find found keep let put run
start started stop change changed changes build built create created creating learn learned
best top new free full part easy simple ultimate complete guide tips tip tricks trick things thing secret secrets
insane crazy amazing awesome actually really never every everything nothing something anything everyone someone
minutes minute hours hour seconds second time times day days week weeks month months year years today tonight
now right real fake better good bad big small biggest first last next one two three four five ten step steps
pro beginner beginners easy hard quick fast faster long short inside outside full better faster stronger
video videos short shorts reel reels viral trending trend subscribe channel like likes share comment comments
follow youtube youtuber instagram insta yt fyp foryou foryoupage explore watch link links description check
click below above http https www com bit ly more less much many lot lots
hai hain ka ki ke ko se me mein main aur ye yeh woh wo kya kaise kaisa kare karo karna karein bhi na nahi ek apne
apna sabse wala wali wale tak par pe toh liye diya kar raha rahi rhe ho hoga hogi sirf bas bhai log ji
2023 2024 2025 2026 2027 10x 100x
join joined i'll it's i'm don't can't you're we're that's here's what's people help whole paid personal high
course courses community member members discord patreon newsletter sponsor sponsored affiliate disclaimer timestamps chapters

""".split())

# Words your niche uses but so does half the internet. They still count, but on their own
# they're not enough: a video also needs one specific signal (claude, capcut, after effects...).
GENERIC = set("""ai edit edits editing editor editors video videos tutorial tutorials tool tools money model models
trending new create creator creators content ia ki""".split())

WORD = re.compile(r"[a-z0-9#ऀ-ॿঀ-৿਀-૿஀-௿ఀ-౿ಀ-೿ഀ-ൿ'.+]+")
URL = re.compile(r"https?://\S+|www\.\S+|\S+@\S+")


def tokens(text: str) -> list[str]:
    text = URL.sub(" ", (text or "").lower())
    out = []
    for w in WORD.findall(text):
        w = w.strip("'.#+")
        if len(w) > 1 and not w.isdigit() and w not in STOP:
            out.append(w)
    return out


def terms(text: str) -> set[str]:
    t = tokens(text)
    return set(t) | {f"{a} {b}" for a, b in zip(t, t[1:]) if a != b}


def doc_text(v: dict) -> str:
    # Titles and tags only: descriptions are mostly links, sponsors and "join my course" boilerplate.
    return " ".join([v.get("title", ""), " ".join(v.get("tags") or [])])


def _sigmoid(x: float) -> float:
    return 1 / (1 + math.exp(-x))


class Niche:
    def __init__(self, docs_by_channel: dict[str, list[dict]], seed_keywords: list[str] = ()):
        """docs_by_channel: channel id -> list of video dicts (title, tags).
        seed_keywords: your keywords.txt lines, counted like one more creator so your own
        idea of the niche counts too."""
        docs_by_channel = dict(docs_by_channel)
        if seed_keywords:
            docs_by_channel["__your_keywords__"] = [{"title": k} for k in seed_keywords]
        self.C = max(len(docs_by_channel), 1)
        share = Counter()       # sum over channels of the share of that channel's videos using the term
        users = Counter()       # how many channels use the term at all
        phrases = Counter()     # candidate search phrases -> number of channels using them
        self.own_docs = []
        for cid, vids in docs_by_channel.items():
            if not vids:
                continue
            seed = cid == "__your_keywords__"
            per = Counter()
            ph = set()
            for v in vids:
                ts = terms(doc_text(v))
                if not seed:
                    self.own_docs.append(ts)
                per.update(ts)
                tt = tokens(v.get("title", ""))
                ph |= {f"{a} {b}" for a, b in zip(tt, tt[1:]) if a != b}
                for tag in v.get("tags") or []:
                    tg = tokens(tag)
                    if 2 <= len(tg) <= 3 and len(set(tg)) == len(tg):
                        ph.add(" ".join(tg))
            for t, c in per.items():
                share[t] += c / len(vids)
                users[t] += 1
            if not seed:
                phrases.update(ph)
        self.share, self.users, self.phrases = share, users, phrases
        self.weights: dict[str, float] = {}
        self.k = 1.0

    # ---------- keywords ----------
    def keywords(self, n: int, exclude: list[str], background: dict | None = None) -> list[str]:
        """Phrases used by several of your creators. If yesterday's background word counts are
        known, prefer phrases that random videos rarely use (so searches stay on-niche)."""
        ex = [" ".join(tokens(k)) for k in exclude]
        bg_df, bg_n = (background or {}).get("df", {}), (background or {}).get("n", 0)

        def rank(item):
            ph, c = item
            if not bg_n:
                return c
            p_b = (bg_df.get(ph, 0) + 1) / (bg_n + 1)
            return c * max(0.1, math.log((c / self.C) / p_b))

        out = []
        for ph, c in sorted(((p, c) for p, c in self.phrases.items() if c >= 3), key=rank, reverse=True):
            if len(out) >= n:
                break
            if any(e and (ph == e or ph in e or e in ph) for e in ex) or any(ph in o or o in ph for o in out):
                continue
            out.append(ph)
        return out

    # ---------- matching ----------
    def calibrate(self, background_texts: list[str]):
        """Compare your creators' words with the day's random search results."""
        bg = [terms(t) for t in background_texts]
        n = len(bg)
        df = Counter()
        for d in bg:
            df.update(d)
        self.bg_df, self.bg_n = df, n
        w = {}
        for t, s in self.share.items():
            if self.users[t] < 2:
                continue
            p_n = s / self.C
            p_b = (df[t] + 1) / (n + 1)
            w[t] = max(-2.0, min(4.0, math.log(p_n / p_b)))
        self.weights = w
        # Scale: a typical video from your own creators maps to about 63%.
        own = sorted(x for x in (self._raw(d) for d in self.own_docs) if x > 0)
        self.k = own[len(own) // 2] if own else 1.0

    def _raw(self, tset: set[str]) -> float:
        # Only positive evidence counts: a brand-new tool your creators haven't covered yet
        # shouldn't be punished, it just needs some of your niche's words around it.
        vals = [self.weights[t] for t in tset if self.weights.get(t, 0) > 0]
        return sum(vals) / math.sqrt(len(tset) + 3)

    def specific(self, tset: set[str]) -> float:
        """Strongest niche word in the video that isn't a generic one like 'ai' or 'edit'."""
        vals = [self.weights[t] for t in tset
                if self.weights.get(t, 0) > 0 and not all(p in GENERIC for p in t.split())]
        return max(vals or [0.0])

    def match(self, text: str) -> float:
        """0-1. 0 = shares nothing distinctive with your creators; ~0.6 = like a typical video of theirs.
        Videos whose only overlap is generic words ('real or ai? #edit') are scaled down hard."""
        ts = terms(text)
        m = 1 - math.exp(-self._raw(ts) / self.k)
        if self.specific(ts) < 1.0:
            m *= 0.3
        return round(m, 3)

    def background(self) -> dict:
        """Word counts of today's random results, saved for choosing tomorrow's keywords."""
        keep = {t: c for t, c in self.bg_df.items() if c >= 2 and " " in t}
        return {"n": self.bg_n, "df": keep}

    def top_terms(self, n=25) -> list[str]:
        good = [(t, w * min(self.users[t], 8)) for t, w in self.weights.items() if w > 0 and t in self.users]
        return [t for t, _ in sorted(good, key=lambda kv: -kv[1])[:n]]
