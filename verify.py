"""Independently verify render-diff findings against the live site.

Reads a report's JSON, pulls the sentences the auditor claims are invisible, then
re-fetches each page as an AI crawler and checks whether those sentences are
really absent from the raw HTML.

This deliberately does not reuse the auditor's own fetch. If the check shared the
auditor's code it would agree with the auditor by construction, and prove nothing.

Usage:
    python verify.py reports/vanta-com.json
    python verify.py reports/vanta-com.json --code A-202
"""

from __future__ import annotations

import argparse
import json
import re
import sys

import requests
from bs4 import BeautifulSoup

GPTBOT = ("Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; "
          "GPTBot/1.2; +https://openai.com/gptbot")


def normalize(text: str) -> str:
    """Fold typographic variants so quote style cannot fake a missing sentence.

    Without this, a page using curly apostrophes and a report quoting straight
    ones would look like a match failure — reporting content as invisible when it
    is plainly there. That error runs in the dangerous direction, since it would
    confirm false positives rather than catch them.
    """
    if not text:
        return ""
    swaps = {
        "\u2018": "'", "\u2019": "'", "\u201b": "'", "\u02bc": "'",
        "\u201c": '"', "\u201d": '"', "\u201e": '"',
        "\u2013": "-", "\u2014": "-", "\u2212": "-", "\u2010": "-", "\u2011": "-",
        "\u00a0": " ", "\u202f": " ", "\u2009": " ", "\u200b": "",
        "\u2026": "...",
    }
    for bad, good in swaps.items():
        text = text.replace(bad, good)
    return re.sub(r"\s+", " ", text).strip().lower()


def raw_text(html: str) -> str:
    """Readable text from raw HTML, with no JavaScript executed."""
    soup = BeautifulSoup(html or "", "lxml")
    for tag in soup(["script", "style", "noscript", "template"]):
        tag.decompose()
    return normalize(soup.get_text(" "))


def quoted_sentences(evidence: str) -> list[str]:
    """The sentences the report quotes as missing."""
    return [s.strip() for s in re.findall(r"[“\"](.+?)[”\"]", evidence or "", re.S)]


def probe_phrase(sentence: str, words: int = 8) -> str:
    """A distinctive middle slice of a sentence, to avoid boilerplate edges."""
    toks = normalize(sentence).split()
    if len(toks) <= words:
        return " ".join(toks)
    start = max(0, (len(toks) - words) // 2)
    return " ".join(toks[start:start + words])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("report", help="path to the report .json")
    ap.add_argument("--code", default="A-201", help="issue code to verify")
    ap.add_argument("--limit", type=int, default=3, help="how many pages to check")
    ap.add_argument("--timeout", type=float, default=30)
    args = ap.parse_args()

    data = json.loads(open(args.report, encoding="utf-8").read())
    findings = [f for f in data["findings"] if f["code"] == args.code and f.get("url")]

    if not findings:
        print(f"\n  No {args.code} findings with a URL in {args.report}.\n")
        return 1

    print(f"\n  Verifying {min(args.limit, len(findings))} of {len(findings)} "
          f"{args.code} findings in {data['domain']}\n")

    confirmed = refuted = skipped = 0

    for finding in findings[:args.limit]:
        url = finding["url"]
        print(f"  {url}")

        sentences = quoted_sentences(finding.get("evidence", ""))
        sentences = [s for s in sentences if len(s.split()) >= 6]
        if not sentences:
            print("    no quotable sentence in the evidence — skipped\n")
            skipped += 1
            continue

        try:
            resp = requests.get(url, headers={"User-Agent": GPTBOT},
                                timeout=args.timeout, allow_redirects=True)
        except requests.RequestException as exc:
            print(f"    could not fetch: {exc}\n")
            skipped += 1
            continue

        if resp.status_code >= 400:
            print(f"    HTTP {resp.status_code} as GPTBot — that is itself a finding\n")
            skipped += 1
            continue

        body = raw_text(resp.text)
        present = []
        absent = []
        for sentence in sentences[:3]:
            phrase = probe_phrase(sentence)
            (present if phrase in body else absent).append(phrase)

        print(f"    fetched {len(resp.text):,} bytes as GPTBot, "
              f"{len(body.split()):,} readable words")
        for phrase in absent:
            print(f"    ABSENT   “{phrase}”")
        for phrase in present:
            print(f"    PRESENT  “{phrase}”")

        if absent and not present:
            print("    -> CONFIRMED: this text is invisible to AI crawlers\n")
            confirmed += 1
        elif present and not absent:
            print("    -> FALSE POSITIVE: the text is in the raw HTML\n")
            refuted += 1
        else:
            print("    -> MIXED: some quoted text is present. Worth a manual look\n")
            skipped += 1

    print(f"  {confirmed} confirmed   {refuted} false positive   {skipped} inconclusive")
    if refuted and not confirmed:
        print("\n  The check disagrees with the report. Do not present these findings "
              "until the diff logic is fixed.\n")
        return 1
    if confirmed:
        print("\n  Findings hold up: content visible in a browser is missing from the "
              "HTML an AI crawler receives.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
