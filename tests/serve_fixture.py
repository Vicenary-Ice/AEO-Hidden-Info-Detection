"""Serves the fixture site, and 403s ClaudeBot the way a real CDN bot rule would.

This reproduces the silent failure mode the audit exists to catch: robots.txt
says the crawler is welcome, and the edge refuses it anyway.
"""

from __future__ import annotations

import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).parent / "fixtures" / "brokensite"

# The "CDN bot rule" nobody on the marketing team knows about.
BLOCKED_AGENTS = ("claudebot", "perplexitybot")


class CDNHandler(SimpleHTTPRequestHandler):
    def _blocked(self) -> bool:
        ua = (self.headers.get("User-Agent") or "").lower()
        return any(bad in ua for bad in BLOCKED_AGENTS)

    def do_GET(self):  # noqa: N802
        if self._blocked():
            self.send_error(403, "Forbidden")
            return
        super().do_GET()

    def do_HEAD(self):  # noqa: N802
        if self._blocked():
            self.send_error(403, "Forbidden")
            return
        super().do_HEAD()

    def log_message(self, *args):  # keep the test output readable
        pass


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8099
    handler = partial(CDNHandler, directory=str(ROOT))
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    print(f"serving fixture on http://127.0.0.1:{port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
