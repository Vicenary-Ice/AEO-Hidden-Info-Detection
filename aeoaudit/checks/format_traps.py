"""Format traps — expertise published in a container AI systems cannot use.

This is the check that exists because of a documented case: a global B2B company
had eight years of technical expertise sitting in 73 product PDFs. Two paid AI
visibility tools measured their invisibility precisely for six months without
identifying the cause. The cause was the PDFs.

A single PDF is a fact. A cluster of PDFs holding product substance, with no HTML
equivalent, is a diagnosis.
"""

from __future__ import annotations

import re
from collections import defaultdict
from urllib.parse import unquote, urlparse

from . import make_finding
from ..extract import soup_of, word_count
from ..models import Finding

# Words that suggest a document carries buying-relevant substance rather than
# being a form or a legal notice.
SUBSTANCE_HINTS = (
    "spec", "datasheet", "data-sheet", "manual", "guide", "whitepaper",
    "white-paper", "brochure", "catalog", "catalogue", "technical", "product",
    "installation", "config", "compare", "comparison", "benchmark", "report",
    "case-study", "casestudy", "handbook", "reference", "pricing", "features",
)

# A cluster this size stops being incidental.
CLUSTER_THRESHOLD = 5

# A PDF holding at least this many words is carrying real substance, not a form.
MIN_PDF_WORDS = 250

IMAGE_TEXT_HINTS = (
    "spec", "pricing", "price", "comparison", "compare", "table", "chart",
    "features", "matrix", "tiers", "plans",
)


def _slug(url: str) -> str:
    return unquote(urlparse(url).path.lower())


def _looks_substantive(url: str) -> bool:
    slug = _slug(url)
    return any(h in slug for h in SUBSTANCE_HINTS)


def _directory(url: str) -> str:
    path = urlparse(url).path
    return path.rsplit("/", 1)[0] or "/"


def check_document_assets(
    assets: list[str],
    html_pages: set[str],
    pdf_texts: dict[str, str] | None = None,
) -> list[Finding]:
    """Diagnose the site's document library.

    Without `pdf_texts` this is inference from filenames — useful, but a claim a
    sceptical engineer can push back on. With `pdf_texts` (Firecrawl reads the
    PDFs) it becomes measurement: this document holds 4,200 words of technical
    content, and no HTML page on the site covers it.
    """
    findings: list[Finding] = []
    pdf_texts = pdf_texts or {}
    pdfs = [a for a in assets if _slug(a).endswith(".pdf")]
    others = [a for a in assets if not _slug(a).endswith(".pdf")]

    if not pdfs and not others:
        return findings

    def _is_substantive(url: str) -> tuple[bool, int, float]:
        """(substantive?, words, confidence). Measured if we read the file."""
        text = pdf_texts.get(url)
        if text is not None:
            words = word_count(text)
            return words >= MIN_PDF_WORDS, words, 0.95
        return _looks_substantive(url), 0, 0.8

    substantive = [p for p in pdfs if _is_substantive(p)[0]]

    # Cluster analysis: a directory full of documents is a library, and a library
    # with no HTML equivalent is the 73-PDF pattern.
    by_dir: dict[str, list[str]] = defaultdict(list)
    for p in pdfs:
        by_dir[_directory(p)].append(p)

    html_slugs = {_slug(u).rstrip("/") for u in html_pages}

    for directory, docs in sorted(by_dir.items(), key=lambda kv: -len(kv[1])):
        if len(docs) < CLUSTER_THRESHOLD:
            continue
        without_html = []
        for doc in docs:
            if not _is_substantive(doc)[0]:
                continue
            stem = _slug(doc).rsplit("/", 1)[-1][:-4]
            stem_key = re.sub(r"[^a-z0-9]+", "-", stem).strip("-")
            if not stem_key:
                continue
            if any(stem_key in slug for slug in html_slugs):
                continue
            without_html.append(doc)

        if len(without_html) >= CLUSTER_THRESHOLD:
            measured = [d for d in without_html if d in pdf_texts]
            total_words = sum(word_count(pdf_texts[d]) for d in measured)

            lines = []
            for d in without_html[:6]:
                if d in pdf_texts:
                    lines.append(f"  {d}  ({word_count(pdf_texts[d]):,} words)")
                else:
                    lines.append(f"  {d}")
            sample = "\n".join(lines)
            more = len(without_html) - 6

            if measured:
                summary = (
                    f"{len(without_html)} documents under {directory} hold "
                    f"{total_words:,} words of product or technical content with no "
                    f"crawlable HTML equivalent."
                )
                header = (
                    f"{len(docs)} documents in {directory}; {len(without_html)} carry "
                    f"substantive content and have no matching HTML page.\n"
                    f"Measured across {len(measured)} readable documents: "
                    f"{total_words:,} words invisible to AI systems.\n"
                )
                confidence = 0.95
            else:
                summary = (
                    f"{len(without_html)} documents under {directory} carry product "
                    f"or technical content with no crawlable HTML equivalent."
                )
                header = (
                    f"{len(docs)} documents found in {directory}; "
                    f"{len(without_html)} have no matching HTML page.\n"
                )
                confidence = 0.8

            findings.append(
                make_finding(
                    "A-302",
                    None,
                    summary,
                    evidence=header + sample + (f"\n  …and {more} more." if more > 0 else ""),
                    confidence=confidence,
                    data={
                        "directory": directory,
                        "documents": len(docs),
                        "without_html": len(without_html),
                        "measured_documents": len(measured),
                        "measured_words": total_words,
                        "examples": without_html[:50],
                    },
                )
            )

    # Individually flag substantive documents not caught by a cluster.
    clustered = {d for f in findings for d in f.data.get("examples", [])}
    for doc in substantive:
        if doc in clustered:
            continue
        _, words, confidence = _is_substantive(doc)
        if words:
            summary = (
                f"{words:,} words of product or technical substance are published "
                f"only as a PDF."
            )
            excerpt = " ".join(pdf_texts[doc].split()[:45])
            evidence = f"{doc}\nExtracted text begins: “{excerpt}…”"
        else:
            summary = "Product or technical substance is published only as a PDF."
            evidence = f"Linked document: {doc}"
        findings.append(
            make_finding(
                "A-301",
                doc,
                summary,
                evidence=evidence,
                confidence=confidence,
                data={"asset": doc, "words": words},
            )
        )

    return findings


def check_image_text(url: str, html: str) -> list[Finding]:
    """Flag images whose filename or alt text implies they carry real information."""
    soup = soup_of(html)
    suspects: list[str] = []

    for img in soup.find_all("img"):
        src = (img.get("src") or "").lower()
        alt = (img.get("alt") or "").strip()
        haystack = f"{src} {alt.lower()}"
        if not any(h in haystack for h in IMAGE_TEXT_HINTS):
            continue
        # Substantial alt text means the information is at least partly available.
        if len(alt.split()) >= 20:
            continue
        suspects.append(f"{img.get('src')} (alt: {alt!r})" if alt else f"{img.get('src')} (no alt text)")

    if not suspects:
        return []

    sample = "\n".join(f"  {s}" for s in suspects[:4])
    return [
        make_finding(
            "A-303",
            url,
            f"{len(suspects)} image{'s' if len(suspects) != 1 else ''} appear to "
            f"carry specification, pricing or comparison information with no text "
            f"equivalent.",
            evidence=sample,
            confidence=0.6,
            data={"images": suspects[:20]},
        )
    ]
