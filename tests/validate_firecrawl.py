"""Validates the Firecrawl integration without touching the real API.

Runs the same planted-defect check through the Firecrawl code path, and adds the
assertions that only matter once Firecrawl is involved:

  - the naive eye still comes from this machine, so the render diff still fires.
    If someone ever routes both eyes through Firecrawl, A-201 and A-202 vanish
    and the tool quietly reports "no issues" on the most broken sites. This test
    is the tripwire for that.
  - /map discovery reaches a document library that link-crawling cannot, and the
    resulting finding is measured rather than inferred.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from aeoaudit.crawl import audit_site  # noqa: E402
from aeoaudit.firecrawl import FirecrawlClient, FirecrawlConfig  # noqa: E402
from tests.make_fixture import PLANTED, build  # noqa: E402

SITE_PORT = 8199
API_PORT = 8198
BASE = f"http://127.0.0.1:{SITE_PORT}/"


def main() -> int:
    external = "--external" in sys.argv
    procs = []
    if not external:
        build()
        here = Path(__file__).parent
        procs.append(subprocess.Popen(
            [sys.executable, str(here / "serve_fixture.py"), str(SITE_PORT)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        procs.append(subprocess.Popen(
            [sys.executable, str(here / "mock_firecrawl.py"), str(API_PORT)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        time.sleep(2.5)

    client = FirecrawlClient(FirecrawlConfig(
        api_key="fc-test",
        base_url=os.environ.get("FIRECRAWL_BASE_URL", f"http://127.0.0.1:{API_PORT}"),
    ))

    try:
        result = audit_site(BASE, max_pages=8, render=True, delay=0.05,
                            verbose=False, firecrawl=client, max_pdfs=20)
    finally:
        for p in procs:
            p.terminate()
            p.wait(timeout=5)

    found = {f.code for f in result.findings}
    planted = set(PLANTED)
    missed = sorted(planted - found)

    print(f"\n  backend: firecrawl   pages: {result.pages_crawled}   "
          f"api calls: {client.credits_used}")
    print(f"  planted: {len(planted)}   found: {len(found & planted)}   "
          f"missed: {len(missed)}\n")

    failures: list[str] = []
    if missed:
        failures.append(f"planted defects not detected: {', '.join(missed)}")

    # The tripwire: both render-diff codes must survive the Firecrawl path.
    for code in ("A-201", "A-202"):
        if code not in found:
            failures.append(
                f"{code} missing — the naive eye is no longer a direct no-JavaScript "
                f"fetch. Render diff is broken."
            )

    # /map must reach further than link-crawling does.
    libraries = [f for f in result.findings if f.code == "A-302"]
    dirs = {f.data.get("directory") for f in libraries}
    if len(libraries) < 2:
        failures.append(
            f"expected /map to surface a document library beyond the linked one; "
            f"found {len(libraries)}"
        )
    else:
        print(f"  document libraries found: {', '.join(sorted(d or '?' for d in dirs))}")

    # Evidence must be measured, not inferred.
    measured = [f for f in libraries if f.data.get("measured_words")]
    if not measured:
        failures.append("PDF findings were not measured — parsePDF path is not working")
    else:
        total = sum(f.data["measured_words"] for f in measured)
        print(f"  PDF content measured: {total:,} words across "
              f"{sum(f.data['measured_documents'] for f in measured)} documents")
        for f in measured:
            if f.confidence < 0.9:
                failures.append(f"measured finding still reports low confidence "
                                f"({f.confidence})")

    print()
    if failures:
        for fail in failures:
            print(f"  FAIL: {fail}")
        print()
        return 1
    print("  Firecrawl integration verified.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
