"""Content extraction shared by both eyes.

Both the naive and rendered fetches go through exactly the same extraction path.
That matters: if extraction differed between the two, the diff would measure our
own inconsistency instead of the site's.
"""

from __future__ import annotations

import re
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

# Elements that never carry readable content.
_NOISE_TAGS = ("script", "style", "noscript", "template", "svg", "iframe")

# Chrome that appears on every page and would swamp a text diff.
_BOILERPLATE_TAGS = ("nav", "header", "footer", "aside")

_WS = re.compile(r"\s+")

DOC_EXTENSIONS = (
    ".pdf", ".doc", ".docx", ".ppt", ".pptx", ".xls", ".xlsx", ".csv", ".rtf",
)


def soup_of(html: str) -> BeautifulSoup:
    return BeautifulSoup(html or "", "lxml")


def normalize(text: str) -> str:
    return _WS.sub(" ", text or "").strip()


def visible_text(html: str, drop_boilerplate: bool = True) -> str:
    """All human-readable text on the page, normalized."""
    soup = soup_of(html)
    for tag in soup(list(_NOISE_TAGS)):
        tag.decompose()
    if drop_boilerplate:
        for tag in soup(list(_BOILERPLATE_TAGS)):
            tag.decompose()
    return normalize(soup.get_text(" "))


def main_text(html: str) -> str:
    """Text from the main content region, preferring <main> / <article>."""
    soup = soup_of(html)
    for tag in soup(list(_NOISE_TAGS)):
        tag.decompose()
    region = soup.find("main") or soup.find("article") or soup.body or soup
    for tag in region(list(_BOILERPLATE_TAGS)) if hasattr(region, "__call__") else []:
        tag.decompose()
    return normalize(region.get_text(" "))


def title_of(html: str) -> str:
    soup = soup_of(html)
    if soup.title and soup.title.string:
        return normalize(soup.title.string)
    return ""


def sentences(text: str) -> list[str]:
    """Rough sentence split — good enough to quote evidence back at a human."""
    parts = re.split(r"(?<=[.!?])\s+", text or "")
    return [p.strip() for p in parts if p.strip()]


def _same_site(url: str, root: str) -> bool:
    a, b = urlparse(url).netloc.lower(), urlparse(root).netloc.lower()
    a = a[4:] if a.startswith("www.") else a
    b = b[4:] if b.startswith("www.") else b
    return a == b


def extract_links(html: str, base_url: str, root: str) -> tuple[list[str], list[str]]:
    """Return (same-site page links, linked document assets).

    Documents are split out because a PDF library is a finding in its own right,
    not just another page to crawl.
    """
    soup = soup_of(html)
    pages: list[str] = []
    assets: list[str] = []
    seen: set[str] = set()

    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue
        absolute = urljoin(base_url, href)
        absolute, _, _ = absolute.partition("#")
        if absolute in seen:
            continue
        seen.add(absolute)

        path = urlparse(absolute).path.lower()
        if path.endswith(DOC_EXTENSIONS):
            assets.append(absolute)
        elif _same_site(absolute, root) and urlparse(absolute).scheme in ("http", "https"):
            pages.append(absolute)

    return pages, assets


def word_count(text: str) -> int:
    return len(text.split()) if text else 0
