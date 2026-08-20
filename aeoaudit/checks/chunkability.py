"""Chunkability — can this page yield a citable passage?

Retrieval systems pull passages, not pages. A page can be perfectly crawlable,
perfectly accurate, and still never be cited because it does not decompose into
a self-contained chunk that answers a question.

This is a Stage 2 (retrieval) failure, not Stage 1 (access), and the distinction
matters: the fix is editorial, not technical.
"""

from __future__ import annotations

from . import make_finding
from ..extract import normalize, soup_of, word_count
from ..models import Finding

LONG_PAGE_WORDS = 700          # below this, flat structure is not yet a problem
MAX_SECTION_WORDS = 450        # sections longer than this get truncated mid-argument
MIN_WORDS_FOR_ANSWER_SHAPE = 400


def _sections(soup) -> list[tuple[str, int]]:
    """Split body text at heading boundaries. Returns [(heading, word_count)]."""
    body = soup.body or soup
    headings = body.find_all(["h1", "h2", "h3", "h4"])
    if not headings:
        return []

    sections: list[tuple[str, int]] = []
    for h in headings:
        words = 0
        for sib in h.next_siblings:
            name = getattr(sib, "name", None)
            if name in ("h1", "h2", "h3", "h4"):
                break
            text = sib.get_text(" ") if name else str(sib)
            words += word_count(normalize(text))
        sections.append((normalize(h.get_text(" "))[:80], words))
    return sections


def _heading_levels(soup) -> list[int]:
    body = soup.body or soup
    return [int(h.name[1]) for h in body.find_all(["h1", "h2", "h3", "h4", "h5", "h6"])]


def check_chunkability(url: str, html: str, text: str) -> list[Finding]:
    findings: list[Finding] = []
    words = word_count(text)
    if words == 0:
        return findings

    soup = soup_of(html)
    for tag in soup(["script", "style", "noscript", "nav", "header", "footer", "aside"]):
        tag.decompose()

    levels = _heading_levels(soup)
    sections = _sections(soup)

    # --- long and flat ---------------------------------------------------
    if words >= LONG_PAGE_WORDS and len([l for l in levels if l <= 3]) < 2:
        findings.append(
            make_finding(
                "A-401",
                url,
                f"{words} words with {len(levels)} heading{'s' if len(levels) != 1 else ''} — "
                f"the page offers no clean passage boundary for retrieval.",
                evidence=(
                    f"Word count: {words}. Headings found: "
                    f"{', '.join('h' + str(l) for l in levels) or 'none'}."
                ),
                data={"words": words, "headings": len(levels)},
            )
        )

    # --- broken hierarchy ------------------------------------------------
    if levels:
        h1_count = levels.count(1)
        skips = [
            (levels[i], levels[i + 1])
            for i in range(len(levels) - 1)
            if levels[i + 1] - levels[i] > 1
        ]
        problems = []
        if h1_count == 0:
            problems.append("no H1")
        elif h1_count > 1:
            problems.append(f"{h1_count} H1 elements")
        if skips:
            shown = ", ".join(f"h{a}→h{b}" for a, b in skips[:3])
            problems.append(f"skipped levels ({shown})")
        if problems:
            findings.append(
                make_finding(
                    "A-402",
                    url,
                    "Heading structure is ambiguous: " + "; ".join(problems) + ".",
                    evidence="Heading sequence: "
                    + " ".join("h" + str(l) for l in levels[:20])
                    + ("…" if len(levels) > 20 else ""),
                    data={"h1_count": h1_count, "skips": len(skips)},
                )
            )

    # --- oversized sections ----------------------------------------------
    oversized = [(h, w) for h, w in sections if w > MAX_SECTION_WORDS]
    if oversized:
        sample = "\n".join(f"  “{h}” — {w} words" for h, w in oversized[:4])
        findings.append(
            make_finding(
                "A-403",
                url,
                f"{len(oversized)} section{'s' if len(oversized) != 1 else ''} exceed "
                f"{MAX_SECTION_WORDS} words and will be truncated mid-argument.",
                evidence=sample,
                data={"oversized": len(oversized),
                      "sections": [{"heading": h, "words": w} for h, w in oversized[:20]]},
            )
        )

    # --- nothing quotable -------------------------------------------------
    if words >= MIN_WORDS_FOR_ANSWER_SHAPE:
        has_table = bool(soup.find("table"))
        has_list = len(soup.find_all(["ul", "ol"])) > 0
        question_headings = sum(
            1
            for h in soup.find_all(["h2", "h3"])
            if "?" in h.get_text()
            or normalize(h.get_text()).lower().startswith(
                ("how ", "what ", "why ", "when ", "which ", "can ", "does ", "is ")
            )
        )
        if not (has_table or has_list or question_headings):
            findings.append(
                make_finding(
                    "A-404",
                    url,
                    "No table, list, or question-style heading — the page gives a "
                    "model nothing directly quotable.",
                    evidence=(
                        f"{words} words of continuous prose. Tables: 0. Lists: 0. "
                        f"Question-style headings: 0."
                    ),
                    confidence=0.7,
                    data={"words": words},
                )
            )

    return findings
