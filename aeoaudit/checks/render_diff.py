"""The render diff — what the machine sees versus what the human sees.

Fetch every page twice: once as a plain HTTP request with no JavaScript (what a
retrieval crawler gets) and once in a real browser (what a person gets). Any
substantial text present only in the browser version is invisible to AI systems.

The evidence is the missing text itself, quoted back. That is what makes this
finding impossible to argue with.
"""

from __future__ import annotations

from difflib import SequenceMatcher

from . import make_finding
from ..extract import sentences, word_count
from ..models import Finding, PageSnapshot

# A page whose naive text is this thin is an empty shell to a crawler.
EMPTY_SHELL_WORDS = 60
# ...but only worth reporting if the rendered version actually has substance.
SUBSTANTIVE_WORDS = 150
# Fraction of rendered content that must be missing before we call it a problem.
MISSING_RATIO = 0.30
# ...and an absolute floor so tiny pages do not generate noise.
MISSING_WORDS = 80


def missing_content(naive_text: str, rendered_text: str) -> list[str]:
    """Sentences present in the rendered view but absent from the naive view."""
    naive_sents = sentences(naive_text)
    rendered_sents = sentences(rendered_text)
    if not rendered_sents:
        return []

    naive_norm = {s.lower() for s in naive_sents}
    naive_blob = naive_text.lower()
    missing: list[str] = []

    for sent in rendered_sents:
        low = sent.lower()
        if low in naive_norm or low in naive_blob:
            continue
        # Guard against trivial whitespace/entity differences producing false
        # positives: only count it missing if nothing in the naive text is a
        # near-match.
        if any(
            SequenceMatcher(None, low, cand).ratio() > 0.92
            for cand in naive_norm
            if abs(len(cand) - len(low)) < 40
        ):
            continue
        missing.append(sent)
    return missing


def _quote(missing: list[str], limit: int = 3, chars: int = 220) -> str:
    out = []
    for sent in missing[:limit]:
        snippet = sent if len(sent) <= chars else sent[:chars].rstrip() + "…"
        out.append(f"“{snippet}”")
    extra = len(missing) - limit
    if extra > 0:
        out.append(f"…and {extra} more sentence{'s' if extra != 1 else ''}.")
    return "\n".join(out)


def check_render_diff(snap: PageSnapshot) -> list[Finding]:
    if not snap.rendered or not snap.ok:
        return []

    naive_words = word_count(snap.text_naive)
    rendered_words = word_count(snap.text_rendered)
    if rendered_words < SUBSTANTIVE_WORDS:
        return []

    # Case 1: the crawler gets essentially nothing at all.
    if naive_words < EMPTY_SHELL_WORDS:
        missing = missing_content(snap.text_naive, snap.text_rendered)
        return [
            make_finding(
                "A-202",
                snap.url,
                f"Without JavaScript this page carries {naive_words} words; with "
                f"JavaScript it carries {rendered_words}. A crawler sees an empty shell.",
                evidence=(
                    f"Naive fetch: {naive_words} words. Rendered: {rendered_words} words.\n"
                    f"Invisible to crawlers:\n{_quote(missing)}"
                ),
                data={
                    "naive_words": naive_words,
                    "rendered_words": rendered_words,
                    "missing_sentences": len(missing),
                },
            )
        ]

    # Case 2: the page works, but a meaningful slice is client-side only.
    missing = missing_content(snap.text_naive, snap.text_rendered)
    missing_words = sum(word_count(s) for s in missing)
    ratio = missing_words / rendered_words if rendered_words else 0.0

    if ratio >= MISSING_RATIO and missing_words >= MISSING_WORDS:
        return [
            make_finding(
                "A-201",
                snap.url,
                f"{ratio:.0%} of this page's content ({missing_words} words) only "
                f"exists after JavaScript runs, so AI crawlers never see it.",
                evidence=(
                    f"Present in browser, absent from raw HTML "
                    f"({len(missing)} sentences, {missing_words} words):\n{_quote(missing)}"
                ),
                data={
                    "naive_words": naive_words,
                    "rendered_words": rendered_words,
                    "missing_words": missing_words,
                    "missing_ratio": round(ratio, 3),
                },
            )
        ]

    return []
