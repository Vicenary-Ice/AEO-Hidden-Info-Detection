"""Industry profiles and the company context every collector works from."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse

DATA = Path(__file__).with_name("industries.json")
SLD = {"co.uk", "org.uk", "ac.uk", "gov.uk", "com.au", "net.au", "co.nz", "co.jp",
       "com.br", "co.in", "co.za", "com.mx", "com.sg"}


@lru_cache(maxsize=1)
def load() -> dict:
    return json.loads(DATA.read_text(encoding="utf-8"))


def industry(key: str) -> dict:
    data = load()["industries"]
    return data.get(key) or data["other"]


def reg_domain(host_or_url: str) -> str:
    h = str(host_or_url or "").lower()
    if "://" in h:
        h = urlparse(h).netloc
    h = h.split("/")[0].split(":")[0]
    h = re.sub(r"^(www\d*|m)\.", "", h)
    parts = [p for p in h.split(".") if p]
    if len(parts) < 2:
        return h
    two = ".".join(parts[-2:])
    return ".".join(parts[-3:]) if two in SLD and len(parts) > 2 else two


def plural(word: str) -> str:
    if re.search(r"[^aeiou]y$", word, re.I):
        return word[:-1] + "ies"
    if re.search(r"(s|x|z|ch|sh)$", word, re.I):
        return word + "es"
    return word + "s"


def detect_industry(text: str) -> tuple[str, int]:
    """Score each profile's keywords against the site's own words."""
    low = " " + re.sub(r"\s+", " ", text.lower()) + " "
    best, score = "other", 0
    for key, prof in load()["industries"].items():
        s = sum(low.count(" " + kw + " ") + low.count(" " + kw + "s ") for kw in prof["keywords"])
        if s > score:
            best, score = key, s
    return best, score


@dataclass
class Competitor:
    name: str
    domain: str = ""


@dataclass
class Company:
    name: str
    domain: str
    industry: str = "other"
    category: str = ""
    job: str = ""
    buyer: str = ""
    roles: str = ""
    region: str = ""
    aliases: list[str] = field(default_factory=list)
    topic: list[str] = field(default_factory=list)
    competitors: list[Competitor] = field(default_factory=list)
    market: str = "us"
    language: str = "en"

    @property
    def profile(self) -> dict:
        return industry(self.industry)

    @property
    def cat(self) -> str:
        return self.category or self.profile["category"]

    @property
    def cats(self) -> str:
        return plural(self.cat)

    @property
    def the_job(self) -> str:
        return self.job or self.profile["job"]

    @property
    def the_buyer(self) -> str:
        return self.buyer or self.profile["buyer"]

    @property
    def names(self) -> list[str]:
        return [n for n in [self.name, *self.aliases] if n and len(n) > 1]

    def to_setup(self) -> dict:
        """The web tool's Setup fields, so an upload fills them in."""
        return {
            "name": self.name, "domain": self.domain, "aliases": ", ".join(self.aliases),
            "ind": self.industry, "cat": self.category, "job": self.job, "buyer": self.buyer,
            "roles": self.roles, "region": self.region, "topic": ", ".join(self.topic),
            "comp": "\n".join(f"{c.name}, {c.domain}" if c.domain else c.name for c in self.competitors),
        }
