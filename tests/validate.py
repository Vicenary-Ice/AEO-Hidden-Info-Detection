"""Validation: does the auditor find what we planted, and nothing we did not?

Two failure modes matter, and they are not symmetric:

  Misses          cost us a customer's trust once they find the issue elsewhere.
  False positives cost us the room the moment a competent engineer checks one.

The second is worse, which is why unplanted findings are reported loudly rather
than tolerated.
"""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from aeoaudit.crawl import audit_site  # noqa: E402
from tests.make_fixture import PLANTED, build  # noqa: E402

PORT = 8099
BASE = f"http://127.0.0.1:{PORT}/"


def main() -> int:
    external = "--external" in sys.argv
    server = None
    if not external:
        build()
        server = subprocess.Popen(
            [sys.executable, str(Path(__file__).parent / "serve_fixture.py"), str(PORT)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        time.sleep(2)

    try:
        result = audit_site(BASE, max_pages=12, render=True, delay=0.05, verbose=False)
    finally:
        if server:
            server.terminate()
            server.wait(timeout=5)

    found = {f.code for f in result.findings}
    planted = set(PLANTED)

    missed = sorted(planted - found)
    extra = sorted(found - planted)

    print(f"\n  pages crawled: {result.pages_crawled}")
    print(f"  planted: {len(planted)}   found: {len(found & planted)}   "
          f"missed: {len(missed)}   unplanted: {len(extra)}\n")

    for code in sorted(planted):
        mark = "PASS" if code in found else "MISS"
        print(f"  [{mark}] {code}  {PLANTED[code]}")

    if extra:
        print("\n  Unplanted findings — verify each is a true positive before shipping:")
        for code in extra:
            sample = next(f for f in result.findings if f.code == code)
            print(f"    {code}  {sample.title}")
            print(f"          {sample.url or 'site-wide'}")

    print()
    if missed:
        print(f"  FAILED: {len(missed)} planted defect(s) not detected: {', '.join(missed)}\n")
        return 1
    print("  All planted defects detected.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
