"""Entity clarity — can a model tell what this company is?

Entity confusion disproportionately hurts smaller brands: if the crawlable text
never plainly states the category, the model has nothing to learn from, and the
name gets absorbed into a similarly-named entity it knows better.

The homepage checks run once, per site. The title/description checks run per page.
"""

from __future__ import annotations

import json
import re

from . import make_finding
from ..extract import normalize, sentences, soup_of, word_count
from ..models import Finding

# A plain statement of category looks like "X is a <thing> for <someone>".
CATEGORY_PATTERN = re.compile(
    r"\b(is|are|provides?|offers?|builds?|makes?|helps?|delivers?)\b", re.I
)

# Marketing language that states nothing a model can categorise.
VAGUE_TOKENS = (
    "transform", "unlock", "empower", "reimagine", "next generation",
    "cutting edge", "revolutionize", "revolutionise", "supercharge",
    "unleash", "elevate", "seamless", "world-class", "best-in-class",
)


def _json_ld_blocks(soup) -> list[dict]:
    blocks: list[dict] = []
    for tag in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw = tag.string or tag.get_text() or ""
        try:
            data = json.loads(raw)
        except (ValueError, TypeError):
            continue
        if isinstance(data, list):
            blocks.extend(d for d in data if isinstance(d, dict))
        elif isinstance(data, dict):
            if "@graph" in data and isinstance(data["@graph"], list):
                blocks.extend(d for d in data["@graph"] if isinstance(d, dict))
            else:
                blocks.append(data)
    return blocks


def _has_organization_schema(soup) -> bool:
    org_types = {"organization", "corporation", "localbusiness", "onlinebusiness",
                 "softwareapplication", "brand"}
    for block in _json_ld_blocks(soup):
        t = block.get("@type", "")
        types = [t] if isinstance(t, str) else list(t) if isinstance(t, list) else []
        if any(str(x).lower() in org_types for x in types):
            return True
    # Legacy microdata
    return bool(soup.find(attrs={"itemtype": re.compile(r"schema.org/(Organization|Corporation)", re.I)}))


def check_page_metadata(url: str, html: str) -> list[Finding]:
    """Per-page metadata checks."""
    findings: list[Finding] = []
    soup = soup_of(html)

    title = normalize(soup.title.get_text()) if soup.title else ""
    if not title:
        findings.append(
            make_finding(
                "A-503",
                url,
                "The page has no title element.",
                evidence="<title> is missing or empty.",
            )
        )

    desc = soup.find("meta", attrs={"name": re.compile(r"^description$", re.I)})
    content = normalize(desc.get("content", "")) if desc else ""
    if not content:
        findings.append(
            make_finding(
                "A-504",
                url,
                "The page has no meta description.",
                evidence="No <meta name=\"description\"> with content.",
            )
        )

    return findings


def check_entity_clarity(url: str, html: str, text: str) -> list[Finding]:
    """Homepage-level identity checks. Run once, on the root page."""
    findings: list[Finding] = []
    soup = soup_of(html)

    if not _has_organization_schema(soup):
        findings.append(
            make_finding(
                "A-501",
                url,
                "No Organization structured data, so the company's identity has to "
                "be inferred from prose.",
                evidence="No JSON-LD block with @type Organization / Corporation "
                         "found on the homepage.",
            )
        )

    # Is there one plain sentence stating what this is?
    plain = [
        s for s in sentences(text)
        if 6 <= word_count(s) <= 45
        and CATEGORY_PATTERN.search(s)
        and not any(v in s.lower() for v in VAGUE_TOKENS)
    ]
    if not plain:
        preview = " ".join(text.split()[:40])
        findings.append(
            make_finding(
                "A-502",
                url,
                "The homepage never states plainly what the company is or which "
                "category it competes in.",
                evidence=(
                    "No crawlable sentence of the form “X is a <category> for "
                    "<audience>”.\nCrawlable text begins: "
                    f"“{preview}…”" if preview else "No crawlable body text found."
                ),
                confidence=0.7,
                data={"candidates": 0},
            )
        )

    return findings
