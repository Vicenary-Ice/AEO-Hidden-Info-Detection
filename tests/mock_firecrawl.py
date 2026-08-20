"""A mock Firecrawl API, faithful to the documented contract.

This exists so the Firecrawl integration can be tested without network access to
the real service — and, more usefully, so the integration keeps being tested in
CI without spending credits.

It implements the behaviour that matters for correctness:
  - /v2/scrape executes the page's JavaScript before returning rawHtml, exactly
    like the real service. That is what makes it a valid rendered eye, and it is
    also the reason it must never be used for the naive eye.
  - /v2/map returns the site's full URL inventory, including documents that no
    breadth-first crawl from the homepage would reach.
  - /v2/scrape with parsePDF returns extracted PDF text as markdown.
"""

from __future__ import annotations

import json
import sys
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

FIXTURE = Path(__file__).parent / "fixtures" / "brokensite"

# The mock's whole-site inventory: what a real /map would return, including the
# deep document library that link-crawling from the homepage never reaches.
DEEP_PDFS = [
    "sensor-array-technical-specification",
    "controller-firmware-reference",
    "field-installation-manual",
    "calibration-procedure-guide",
    "thermal-tolerance-datasheet",
    "compliance-certification-report",
    "integration-api-reference",
    "maintenance-schedule-handbook",
    "power-requirements-datasheet",
    "enclosure-dimensions-specification",
]

PDF_BODY = (
    "# {name}\n\n"
    "This document specifies the operating parameters, installation requirements "
    "and maintenance procedures for the product line. "
) + (
    "The controller supports ambient operating temperatures from minus forty to "
    "eighty-five degrees Celsius and maintains calibration across the full range. "
    "Input voltage is nine to thirty-six volts DC with reverse polarity protection. "
    "Sampling runs at one kilohertz with sixteen-bit resolution across eight "
    "channels. Enclosure rating is IP67 with stainless steel fixings rated for "
    "marine environments. Firmware updates are applied over the integration API "
    "without removing the unit from service. "
) * 12


class MockFirecrawl(BaseHTTPRequestHandler):
    def _json(self, payload: dict, status: int = 200) -> None:
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _render(self, path: str) -> str:
        """Serve the fixture page with its JavaScript already applied.

        The fixture injects content via innerHTML with a template literal, so
        applying those assignments and stripping the scripts reproduces what a
        browser produces — which is what the real Firecrawl returns.
        """
        import re

        rel = path.lstrip("/") or "index.html"
        file = FIXTURE / rel
        if not file.exists():
            return ""
        html = file.read_text(encoding="utf-8")

        injections = dict(
            re.findall(
                r"document\.getElementById\('([^']+)'\)\.innerHTML\s*=\s*`(.*?)`;",
                html,
                flags=re.S,
            )
        )
        html = re.sub(r"<script\b[^>]*>.*?</script>", "", html, flags=re.S)

        for target, content in injections.items():
            for tag in ("main", "div", "section"):
                html = html.replace(
                    f'<{tag} id="{target}"></{tag}>', f"<{tag}>{content}</{tag}>"
                )
        return html

    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("Content-Length", 0))
        payload = json.loads(self.rfile.read(length) or b"{}")

        if not (self.headers.get("Authorization") or "").startswith("Bearer "):
            self._json({"success": False, "error": "unauthorized"}, 401)
            return

        route = urlparse(self.path).path

        if route.endswith("/scrape"):
            url = payload.get("url", "")
            path = urlparse(url).path

            if path.lower().endswith(".pdf"):
                name = path.rsplit("/", 1)[-1][:-4].replace("-", " ").title()
                self._json({
                    "success": True,
                    "data": {
                        "markdown": PDF_BODY.format(name=name),
                        "metadata": {"sourceURL": url, "statusCode": 200, "title": name},
                    },
                })
                return

            html = self._render(path)
            if not html:
                self._json({
                    "success": True,
                    "data": {"rawHtml": "", "metadata": {"sourceURL": url, "statusCode": 404}},
                })
                return

            import re as _re
            links = _re.findall(r'href="([^"]+)"', html)
            base = f"{urlparse(url).scheme}://{urlparse(url).netloc}"
            links = [l if l.startswith("http") else base + l for l in links if not l.startswith("#")]

            self._json({
                "success": True,
                "data": {
                    "rawHtml": html,
                    "html": html,
                    "links": links,
                    "metadata": {"sourceURL": url, "statusCode": 200},
                },
            })
            return

        if route.endswith("/map"):
            base = payload.get("url", "").rstrip("/")
            urls = [
                f"{base}/", f"{base}/platform.html", f"{base}/pricing.html",
                f"{base}/docs.html", f"{base}/about.html", f"{base}/specs.html",
            ]
            # Shallow library, reachable by link-crawling.
            urls += [
                f"{base}/resources/{n}" for n in [
                    "northwind-technical-specification.pdf",
                    "northwind-product-datasheet.pdf",
                    "northwind-installation-guide.pdf",
                    "northwind-security-whitepaper.pdf",
                    "warehouse-integration-manual.pdf",
                    "monitor-configuration-reference.pdf",
                    "lineage-technical-guide.pdf",
                    "platform-comparison-brochure.pdf",
                ]
            ]
            # Deep library — linked from nowhere the crawler reaches. This is the
            # part only /map finds, and the reason /map matters.
            urls += [f"{base}/library/archive/2019/{n}.pdf" for n in DEEP_PDFS]
            self._json({"success": True, "links": urls})
            return

        self._json({"success": False, "error": "not found"}, 404)

    def log_message(self, *args):
        pass


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8098
    server = ThreadingHTTPServer(("127.0.0.1", port), partial(MockFirecrawl))
    print(f"mock firecrawl on http://127.0.0.1:{port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
