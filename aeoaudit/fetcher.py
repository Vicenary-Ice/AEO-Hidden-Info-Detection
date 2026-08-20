"""The two-eyed fetcher — the core primitive of the whole audit.

Eye 1 (naive): a plain HTTP GET with an AI-crawler user-agent and no JavaScript.
This approximates what a retrieval crawler actually receives.

Eye 2 (rendered): a real browser with JavaScript executed. This is what a human
sees.

Anything present in eye 2 and absent from eye 1 is invisible to AI systems. That
single comparison is the finding customers cannot get anywhere else.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import requests

from .extract import main_text, title_of, visible_text
from .models import PageSnapshot

# Real published crawler strings. Keep this list current — it changes often.
AI_CRAWLERS: dict[str, str] = {
    "GPTBot": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; GPTBot/1.2; +https://openai.com/gptbot",
    "OAI-SearchBot": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; OAI-SearchBot/1.0; +https://openai.com/searchbot",
    "ChatGPT-User": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; ChatGPT-User/1.0; +https://openai.com/bot",
    "ClaudeBot": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; ClaudeBot/1.0; +claudebot@anthropic.com",
    "Claude-User": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; Claude-User/1.0; +Claude-User@anthropic.com",
    "PerplexityBot": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; PerplexityBot/1.0; +https://perplexity.ai/perplexitybot",
    "Google-Extended": "Mozilla/5.0 (compatible; Google-Extended/1.0)",
    "Bingbot": "Mozilla/5.0 (compatible; bingbot/2.0; +http://www.bing.com/bingbot.htm)",
    "CCBot": "CCBot/2.0 (https://commoncrawl.org/faq/)",
}

# The eye-1 identity. We fetch as GPTBot because it is the most consequential
# and the most commonly blocked.
DEFAULT_CRAWLER = "GPTBot"

BROWSER_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
)


@dataclass
class FetchConfig:
    timeout: float = 20.0
    delay: float = 0.5           # politeness pause between requests
    render: bool = True
    render_wait_ms: int = 1500   # let client-side content settle
    max_bytes: int = 5_000_000
    firecrawl: object | None = None  # FirecrawlClient — renders via Firecrawl instead


class Fetcher:
    """Fetches a URL through both eyes.

    The naive eye is always a direct request from this machine with a crawler
    user-agent. That is not an implementation detail — it is the measurement. The
    rendered eye can be local Chromium or Firecrawl; both execute JavaScript, so
    either is a valid second eye.
    """

    def __init__(self, config: FetchConfig | None = None):
        self.config = config or FetchConfig()
        self.session = requests.Session()
        self._browser = None
        self._playwright = None
        self.render_available = False
        self.render_backend = "none"

        if self.config.firecrawl is not None:
            self.render_available = True
            self.render_backend = "firecrawl"
        elif self.config.render:
            self._start_browser()
            self.render_backend = "playwright" if self.render_available else "none"

    # -- lifecycle ---------------------------------------------------------

    def _start_browser(self) -> None:
        try:
            from playwright.sync_api import sync_playwright

            self._playwright = sync_playwright().start()
            self._browser = self._playwright.chromium.launch(
                args=["--no-sandbox", "--disable-dev-shm-usage"]
            )
            self.render_available = True
        except Exception:
            # Degrade gracefully: the naive eye and every non-diff check still work.
            self._browser = None
            self.render_available = False

    def close(self) -> None:
        try:
            if self._browser:
                self._browser.close()
            if self._playwright:
                self._playwright.stop()
        except Exception:
            pass

    def __enter__(self) -> "Fetcher":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # -- eyes --------------------------------------------------------------

    def fetch_naive(self, url: str, crawler: str = DEFAULT_CRAWLER) -> tuple[int | None, str, str, str | None]:
        """Plain HTTP GET as an AI crawler. Returns (status, html, content_type, error)."""
        headers = {
            "User-Agent": AI_CRAWLERS.get(crawler, AI_CRAWLERS[DEFAULT_CRAWLER]),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        }
        try:
            resp = self.session.get(
                url, headers=headers, timeout=self.config.timeout, allow_redirects=True
            )
            ctype = resp.headers.get("Content-Type", "")
            body = "" if "html" not in ctype.lower() and resp.content[:1] != b"<" else resp.text
            return resp.status_code, body[: self.config.max_bytes], ctype, None
        except requests.RequestException as exc:
            return None, "", "", str(exc)

    def fetch_rendered(self, url: str) -> tuple[str, str | None]:
        """Full render with JavaScript executed. Returns (html, error)."""
        if self.config.firecrawl is not None:
            try:
                result = self.config.firecrawl.scrape(url, formats=["rawHtml", "links"])
                if result.get("error"):
                    return "", str(result["error"])
                return result.get("html", ""), None
            except Exception as exc:
                return "", str(exc)

        if not self._browser:
            return "", "renderer unavailable"
        context = None
        try:
            context = self._browser.new_context(user_agent=BROWSER_UA)
            page = context.new_page()
            page.goto(url, timeout=int(self.config.timeout * 1000), wait_until="load")
            page.wait_for_timeout(self.config.render_wait_ms)
            html = page.content()
            return html, None
        except Exception as exc:
            return "", str(exc)
        finally:
            if context:
                try:
                    context.close()
                except Exception:
                    pass

    def fetch(self, url: str) -> PageSnapshot:
        """Fetch through both eyes and package the result."""
        snap = PageSnapshot(url=url)
        status, html, ctype, err = self.fetch_naive(url)
        snap.status, snap.html_naive, snap.content_type, snap.fetch_error = (
            status, html, ctype, err,
        )
        snap.text_naive = main_text(html) if html else ""
        snap.title = title_of(html)

        if self.render_available and snap.ok:
            rendered, rerr = self.fetch_rendered(url)
            if rendered:
                snap.html_rendered = rendered
                snap.text_rendered = main_text(rendered)
                snap.rendered = True
                if not snap.title:
                    snap.title = title_of(rendered)

        time.sleep(self.config.delay)
        return snap

    def probe_user_agent(self, url: str, crawler: str) -> tuple[int | None, str | None]:
        """Fetch a URL as one specific crawler. Used to catch CDN-level blocks."""
        status, _, _, err = self.fetch_naive(url, crawler=crawler)
        return status, err

    def fetch_text(self, url: str) -> tuple[int | None, str]:
        """Fetch a plain-text resource (robots.txt, sitemap.xml)."""
        try:
            resp = self.session.get(
                url,
                headers={"User-Agent": AI_CRAWLERS[DEFAULT_CRAWLER]},
                timeout=self.config.timeout,
            )
            return resp.status_code, resp.text
        except requests.RequestException:
            return None, ""

    def head(self, url: str) -> tuple[int | None, str, int | None]:
        """HEAD a document asset. Returns (status, content_type, length)."""
        try:
            resp = self.session.head(
                url,
                headers={"User-Agent": AI_CRAWLERS[DEFAULT_CRAWLER]},
                timeout=self.config.timeout,
                allow_redirects=True,
            )
            length = resp.headers.get("Content-Length")
            return (
                resp.status_code,
                resp.headers.get("Content-Type", ""),
                int(length) if length and length.isdigit() else None,
            )
        except requests.RequestException:
            return None, "", None
