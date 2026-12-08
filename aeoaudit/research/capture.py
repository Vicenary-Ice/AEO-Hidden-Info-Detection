"""Captures: the one record format for everything collected.

A capture is what one page or one query produced: the questions on it, its
headings, the searches it suggests, and passages of text. The web tool's capture
bookmarklet writes exactly this shape, so files from the research command and
captures taken by hand in a browser mix freely.

    {"v": 1, "kind": "capture", "url": ..., "title": ..., "src": ..., "group": ...,
     "q": [questions], "h": [headings], "s": [searches], "t": [passages],
     "w": {search: weight}, "at": ISO time, "meta": {...}}

`src` names the collector (suggest, reddit, hn, stackexchange, news, wiki, site,
firecrawl, gsc, list, text). `group` optionally forces the source group the web
tool files it under (forum, press, dir, ...), for endpoints whose host says
nothing about what they are.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any

from bs4 import BeautifulSoup

WS = re.compile(r"\s+")


def clean(text: str) -> str:
    return WS.sub(" ", str(text or "")).strip()


@dataclass
class Capture:
    url: str
    title: str = ""
    src: str = ""
    group: str = ""
    q: list[str] = field(default_factory=list)
    h: list[str] = field(default_factory=list)
    s: list[str] = field(default_factory=list)
    t: list[str] = field(default_factory=list)
    w: dict[str, float] = field(default_factory=dict)
    meta: dict[str, Any] = field(default_factory=dict)
    at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds"))

    def add(self, bucket: str, text: str, min_len: int = 1, cap: int = 400) -> None:
        text = clean(text)
        target = getattr(self, bucket)
        if min_len <= len(text) < 400 and len(target) < cap and text not in target:
            target.append(text)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d = {"v": 1, "kind": "capture", **d}
        if not d["w"]:
            d.pop("w")
        if not d["group"]:
            d.pop("group")
        return d

    @property
    def empty(self) -> bool:
        return not (self.q or self.h or self.s or self.t)


QUESTION_END = re.compile(r"\?\s*$")
SENT_SPLIT = re.compile(r"(?<=[.!?])\s+")


def questions_in(text: str) -> list[str]:
    return [clean(s) for s in SENT_SPLIT.split(clean(text)) if QUESTION_END.search(s) and len(s) >= 10]


def capture_from_html(html: str, url: str, src: str = "site", title: str = "") -> Capture:
    """Same extraction as the bookmarklet in web/index.html, on fetched HTML."""
    soup = BeautifulSoup(html or "", "lxml")
    for tag in soup(["script", "style", "noscript", "template", "svg"]):
        tag.decompose()
    cap = Capture(url=url, src=src, title=title or clean(soup.title.get_text() if soup.title else ""))
    for el in soup.select("h1,h2,h3,h4,h5,h6,summary,dt,[role=heading]"):
        cap.add("h", el.get_text(" "), 6)
    for el in soup.select("span,div,a,p,li,button,td,label,strong,b,h2,h3,h4,summary"):
        if len(el.find_all(recursive=False)) > 1:
            continue
        txt = clean(el.get_text(" "))
        if QUESTION_END.search(txt):
            cap.add("q", txt, 10)
    for el in soup.select("p,li,blockquote,[itemprop=reviewBody]"):
        if el.find_parent(["nav", "footer", "header"]):
            continue
        cap.add("t", el.get_text(" "), 40, cap=200)
    return cap


def capture_from_markdown(md: str, url: str, src: str, title: str = "") -> Capture:
    cap = Capture(url=url, src=src, title=title)
    for line in (md or "").splitlines():
        line = line.strip()
        if not line:
            continue
        m = re.match(r"^#{1,6}\s+(.*)", line)
        if m:
            cap.add("h", m.group(1), 6)
            continue
        line = re.sub(r"!\[[^\]]*\]\([^)]*\)|\[([^\]]*)\]\([^)]*\)", r"\1", line).lstrip("-*> ").strip()
        for q in questions_in(line):
            cap.add("q", q, 10)
        cap.add("t", line, 40, cap=200)
    return cap
