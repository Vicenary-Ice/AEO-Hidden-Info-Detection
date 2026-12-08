"""The facts a company states about itself, taken from its own pages.

These are the reference for checking answers later: if an assistant says the
product costs $59 and the pricing page says $49, the wrong figure came from
somewhere, and the plan's facts page exists to replace it.
"""

from __future__ import annotations

import re

PRICE = re.compile(r"(?:[$€£]\s?\d[\d,]*(?:\.\d+)?\s?(?:k|m)?(?:\s?(?:-|–|to)\s?[$€£]?\d[\d,]*(?:\.\d+)?\s?(?:k|m)?)?"
                   r"(?:\s?(?:/|per|a)\s?(?:month|mo|year|yr|contract|user|seat|hour|night|person|session))?)", re.I)
TIME = re.compile(r"\b(?:(?:under|less than|within|about|around|in)?\s?\d+(?:\.\d+)?\s?(?:-|–|to)?\s?\d*\s?"
                  r"(?:minutes?|mins?|hours?|hrs?|business days?|days?|weeks?)"
                  r"|(?:under|less than|within|in|about)\s+(?:an?|one)\s+(?:minute|hour|day|business day|week))\b", re.I)
FOUNDED = re.compile(r"\b(?:founded|established|since)\s+(?:in\s+)?((?:19|20)\d\d)\b", re.I)
COUNT = re.compile(r"\b(\d[\d,.]*\+?\s?(?:k|m|million|thousand)?)\s+(customers|clients|users|companies|teams|"
                   r"contracts|patients|students|businesses|reviews)\b", re.I)


def extract(captures: list[dict], own_domain_check) -> dict:
    found: dict[str, dict] = {}
    for c in captures:
        if not own_domain_check(c.get("url", "")):
            continue
        for passage in c.get("t", []) + c.get("h", []):
            for kind, pat in (("price", PRICE), ("time", TIME), ("founded", FOUNDED), ("count", COUNT)):
                for m in pat.finditer(passage):
                    val = re.sub(r"\s+", " ", m.group(0)).strip().lower()
                    if len(val) < 2 or (kind == "price" and not re.search(r"\d", val)):
                        continue
                    key = kind + "|" + val
                    if key not in found:
                        found[key] = {"kind": kind, "value": val, "sentence": passage[:300],
                                      "url": c.get("url", ""), "pages": 0}
                    found[key]["pages"] += 1
    out: dict[str, list] = {"price": [], "time": [], "founded": [], "count": []}
    for f in sorted(found.values(), key=lambda f: -f["pages"]):
        out[f["kind"]].append(f)
    return out
