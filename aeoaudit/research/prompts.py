"""Turn captures into a prompt set, keeping where every prompt came from.

The same algorithm runs in web/index.html (functions research, classifyQ and
pickPrompts). Keep the two in step: tests/validate_research.py compares them on
the same captures when Node is available.

  1. Take questions, question-like headings and searches from every capture.
  2. Clean them, drop navigation junk, and set aside anything off-topic (no topic
     word, category word, job word or company name) unless the source is a search
     engine, whose suggestions are on-topic by construction.
  3. Merge near-duplicates across sources (token Jaccard >= 0.6). A question asked
     on several sites scores higher than one asked once.
  4. Sort each into a buyer stage and tag it with the plan pieces it feeds.
  5. Pick by stage quota so every stage is covered, highest score first.
"""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass, field

from .profiles import Company, load, reg_domain

STOP = set("""a an the and or of for to in on with is are was be do does did i we you my our your it its
this that what how why when which who can should will would could at by from as about into vs than then
there their them they me us get any much many more most best top not no yes if so just""".split())
WEIGHT = {"google": 1.5, "suggest": 1.4, "gsc": 1.5, "list": 1.3, "forum": 1.2, "review": 1.0,
          "own": 0.8, "rival": 0.9, "web": 0.8, "text": 1.0, "news": 0.0}
NO_REL_FILTER = {"google", "suggest", "gsc", "list"}
JUNK = re.compile(r"cookie|sign ?in|log ?in|subscribe|newsletter|password|javascript|privacy policy|"
                  r"terms of (use|service)|was this (helpful|answer)|did you mean|feedback|"
                  r"^(all filters|tools|safe ?search|more|images|videos|news|shopping|maps|books|flights|"
                  r"finance|web|short videos|forums)$", re.I)
QW = re.compile(r"^(how|what|why|is|are|can|could|do|does|did|should|which|who|when|where|will|would|any|"
                r"anyone|best|looking for|recommend)\b", re.I)
STAGES = {"P": "Problem", "E": "Exploring", "C": "Comparing", "V": "Checking"}
QUOTA = {"P": .25, "E": .2, "C": .3, "V": .25}


def _stem(w: str) -> str:
    if len(w) > 4:
        w = re.sub(r"ies$", "y", w)
        w = re.sub(r"s$", "", w)
    return w


def toks(text: str) -> set[str]:
    words = re.sub(r"[^\w\s]", " ", str(text).lower()).split()
    return {_stem(w) for w in words if w and w not in STOP}


def jaccard(a: set, b: set) -> float:
    inter = len(a & b)
    return inter / (len(a) + len(b) - inter or 1)


def clean_q(x: str) -> str:
    x = re.sub(r"^\s*(\d+[.)]|[-•*]|q:|ask hn:|tell hn:)\s*", "", str(x), flags=re.I)
    x = re.sub(r"\s*[:|–-]\s*r/\w+\s*$", "", x, flags=re.I)
    x = re.sub(r"\s*[|–-]\s*(reddit|quora)\s*$", "", x, flags=re.I)
    return re.sub(r"\s+", " ", x).strip()


def short_hash(text: str) -> str:
    """Same 4-character id as the web tool (djb2, base 36)."""
    h = 5381
    for ch in text.lower():
        h = ((h << 5) + h + ord(ch)) & 0xFFFFFFFF
    n, out = h, ""
    while True:
        n, r = divmod(n, 36)
        out = "0123456789abcdefghijklmnopqrstuvwxyz"[r] + out
        if n == 0:
            break
    return out[-4:]


def name_re(names: list[str]) -> re.Pattern | None:
    names = [n.strip() for n in names if n and len(n.strip()) > 1]
    if not names:
        return None
    return re.compile(r"(?<![\w])(" + "|".join(re.escape(n) for n in names) + r")(?![\w])", re.I)


def source_kind(cap: dict, co: Company) -> str:
    src, group = cap.get("src", ""), cap.get("group", "")
    if src in ("gsc", "list", "text", "suggest", "news"):
        return src
    if group:
        return {"dir": "review", "forum": "forum", "press": "web", "market": "web", "auth": "web"}.get(group, "web")
    host = reg_domain(cap.get("url", ""))
    if re.match(r"^google\.", host):
        return "google"
    if co.domain and host == reg_domain(co.domain):
        return "own"
    if any(c.domain and host == reg_domain(c.domain) for c in co.competitors):
        return "rival"
    data = load()
    groups = {**{d: g for g, ds in data["generic"].items() for d in ds},
              **{d: g for g, ds in co.profile["sources"].items() for d in ds}}
    g = groups.get(host, "")
    return "review" if g == "dir" else "forum" if g == "forum" else "web"


def classify(text: str, co: Company) -> dict:
    low = text.lower()
    me = name_re(co.names)
    br = bool(me and me.search(text))
    rv = any((r := name_re([c.name])) and r.search(text) for c in co.competitors)
    tags: list[str] = []

    def has(p: str) -> bool:
        return re.search(p, low) is not None

    def tag(t: str) -> None:
        if t not in tags:
            tags.append(t)

    if has(r"\b(cost|costs|price|prices|pricing|how much|cheap|cheaper|cheapest|free|afford|budget|fees?|rates?|expensive|per (hour|month|year|event|user|seat))\b"):
        tag("pricing" if br else "cost")
    if has(r"\b(how long|how fast|turnaround|timeline|same day|wait time|quickly|take to)\b"):
        tag("speed")
    if has(r"\balternatives?\b"):
        tag("alt" if br else "list")
    if has(r"\b(vs\.?|versus|compared (to|with)|difference between)\b"):
        tag("vs" if br else "list" if rv else "options")
    if has(r"\b(best|top|recommend(ed|ation|ations)?|leading|looking for|comparison|compare|easiest)\b|^which\b|\b(moved|switch(ed)?|migrat(e|ed|ing)) (from|off)\b"):
        tag("list")
    cat = toks(co.cat)
    if not br and cat and cat <= toks(text) and not QW.search(text):
        tag("list")  # a bare category search, as typed into a search box, is shopping
    if has(r"\b(reviews?|legit|scam|worth it|any good|experiences? with|anyone (used|use|tried)|opinions?|complaints?)\b"):
        tag("reviews")
    if has(r"\b(safe|secure|security|privacy|private|confidential|insured|regulated|licensed|compliant|compliance|hipaa|soc ?2|gdpr|privileged?|data stored)\b"):
        tag("trust")
    if not br and has(r"\b(chatgpt|gpt|claude|gemini|copilot|ai tools?|use ai|with ai)\b"):
        tag("ai")
    if has(r"\b(should i|should we|do i need|do we need|in-house|in house|outsource|diy|myself|ourselves|instead of|build our own|hire|hiring)\b"):
        tag("options")
    if has(r"\b(accurate|accuracy|reliable|reliability|quality|good enough|how good|effective)\b"):
        tag("quality")
    if has(r"\b(liable|liability|guarantee|warranty|certified|credentials|qualified|who (does|reviews|checks|signs))\b"):
        tag("proof")
    if has(r"\b(my|our|i have|we have|what if|what happens|is it normal|can i|can we)\b"):
        tag("situ")
    if has(r"^(how (do|to|can|should)|what (is|are|does|should)|why|when)\b|\b(checklist|template|steps|guide|tips|mistakes?)\b"):
        tag("guide")
    if br:
        stage = "C" if "vs" in tags else "V"
    elif rv or "list" in tags:
        stage = "C"
    elif {"options", "ai", "trust"} & set(tags):
        stage = "E"
    else:
        stage = "P"
    return {"stage": stage, "tags": " ".join(tags or ["guide"]), "branded": br}


def rel_terms(co: Company) -> set[str]:
    words = " ".join([co.cat, co.the_job, co.name, *co.aliases, *co.topic,
                      *[c.name for c in co.competitors], *co.profile["keywords"]])
    return {t for t in toks(words) if len(t) > 2}


@dataclass
class Group:
    text: str
    tk: set
    ty: str
    src: list[dict] = field(default_factory=list)
    score: float = 0.0
    stage: str = "P"
    tags: str = ""
    branded: bool = False


def build_candidates(captures: list[dict], co: Company) -> tuple[list[Group], list[dict]]:
    rel = rel_terms(co)
    groups: list[Group] = []
    off: list[dict] = []
    for c in captures:
        kind = source_kind(c, co)
        if WEIGHT.get(kind, 1) == 0:
            continue
        items = ([(x, "q") for x in c.get("q", [])]
                 + [(x, "q") for x in c.get("h", []) if QW.search(x) or x.strip().endswith("?")]
                 + [(x, "s") for x in c.get("s", [])])
        seen: set[str] = set()
        for raw, ty in items:
            x = clean_q(raw)
            n = len(x.split())
            if len(x) > 200 or n < (2 if ty == "s" else 3) or JUNK.search(x):
                continue
            tk = toks(x)
            key = " ".join(sorted(tk))
            if not tk or key in seen:
                continue
            seen.add(key)
            src = {"url": c.get("url", ""), "title": c.get("title", ""), "kind": kind}
            if kind not in NO_REL_FILTER and not (tk & rel):
                if not any(o["text"] == x for o in off):
                    off.append({"text": x, "src": src})
                continue
            wmap = c.get("w") or {}
            w = WEIGHT.get(kind, 1) * (1 + math.log10(1 + float(wmap[raw])) / 2 if raw in wmap else 1)
            g = next((g for g in groups if jaccard(g.tk, tk) >= .6), None)
            if g:
                if not any(s["url"] == src["url"] and s["title"] == src["title"] for s in g.src):
                    g.src.append(src)
                    g.score += w
                if ty == "q" and g.ty != "q":
                    g.text, g.ty = x, "q"
            else:
                groups.append(Group(text=x, tk=tk, ty=ty, src=[src], score=w))
    for g in groups:
        cl = classify(g.text, co)
        g.stage, g.tags, g.branded = cl["stage"], cl["tags"], cl["branded"]
    groups.sort(key=lambda g: (-g.score, len(g.text)))
    return groups, off


def pick(groups: list[Group], n: int) -> list[dict]:
    out, used = [], set()
    for st in "PECV":
        for g in [g for g in groups if g.stage == st][: round(n * QUOTA[st])]:
            out.append(g)
            used.add(id(g))
    for g in groups:
        if len(out) >= n:
            break
        if id(g) not in used:
            out.append(g)
            used.add(id(g))
    prompts, ids = [], set()
    for g in out:
        pid = f"{g.stage}-{short_hash(g.text)}"
        if pid in ids:
            continue
        ids.add(pid)
        prompts.append({"id": pid, "stage": g.stage, "text": g.text, "tags": g.tags, "branded": g.branded,
                        "src": g.src[:6], "n": len(g.src), "score": round(g.score, 2), "origin": "scraped"})
    prompts.sort(key=lambda p: ("PECV".index(p["stage"]), -p["n"]))
    return prompts


def coverage(prompts: list[dict]) -> dict[str, int]:
    return {STAGES[k]: sum(1 for p in prompts if p["stage"] == k) for k in STAGES}
