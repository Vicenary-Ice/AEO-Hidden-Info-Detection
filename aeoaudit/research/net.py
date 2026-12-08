"""A polite HTTP client for live research.

Everything the research command fetches goes through here, so the rules live in
one place:

  - one request per host per `min_interval` seconds, because autocomplete and
    community endpoints throttle hard and a blocked run is worse than a slow one
  - retries with backoff on 429 and 5xx, honouring Retry-After
  - a response cache (default 12 hours) so a rerun during development is free and
    does not hammer anyone
  - robots.txt is checked before fetching an ordinary web page. JSON and RSS
    endpoints that exist for programmatic use are not pages and are not checked.

Tests point every request at a local mock by setting AEO_ENDPOINT_OVERRIDE to
its origin. The original host travels in an X-Original-Host header so the mock
can tell a company page from a competitor page.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse, urlunparse
from urllib.robotparser import RobotFileParser

import requests

USER_AGENT = (
    "aeo-audit-research/0.2 (+https://github.com/Vicenary-Ice/aeo-hidden-info-detection)"
)
RETRY = {408, 425, 429, 500, 502, 503, 504}


@dataclass
class Response:
    url: str
    status: int
    text: str
    from_cache: bool = False

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300

    def json(self):
        return json.loads(self.text)


@dataclass
class NetConfig:
    cache_dir: Path | None = Path(".aeocache/research")
    cache_ttl: float = 12 * 3600
    min_interval: float = 1.0
    timeout: float = 20.0
    retries: int = 3
    user_agent: str = USER_AGENT
    verbose: bool = False
    per_host_interval: dict[str, float] = field(default_factory=lambda: {
        "www.reddit.com": 2.0,
        "suggestqueries.google.com": 0.6,
    })


class Net:
    def __init__(self, config: NetConfig | None = None):
        self.config = config or NetConfig()
        self.session = requests.Session()
        self.session.headers["User-Agent"] = self.config.user_agent
        self._last: dict[str, float] = {}
        self._robots: dict[str, RobotFileParser | None] = {}
        self.override = os.environ.get("AEO_ENDPOINT_OVERRIDE", "").rstrip("/")
        self.requests_made = 0
        self.blocked_by_robots: list[str] = []
        self.failures: list[str] = []
        if self.config.cache_dir:
            self.config.cache_dir.mkdir(parents=True, exist_ok=True)

    # -- plumbing ------------------------------------------------------------

    def _route(self, url: str) -> tuple[str, dict[str, str]]:
        if not self.override:
            return url, {}
        p, o = urlparse(url), urlparse(self.override)
        return urlunparse((o.scheme, o.netloc, p.path or "/", "", p.query, "")), {
            "X-Original-Host": p.netloc
        }

    def _wait(self, host: str) -> None:
        gap = self.config.per_host_interval.get(host, self.config.min_interval)
        if self.override:
            gap = 0
        elapsed = time.monotonic() - self._last.get(host, 0)
        if elapsed < gap:
            time.sleep(gap - elapsed)
        self._last[host] = time.monotonic()

    def _cache_file(self, key: str) -> Path | None:
        if not self.config.cache_dir:
            return None
        return self.config.cache_dir / (hashlib.sha256(key.encode()).hexdigest()[:32] + ".json")

    def request(self, method: str, url: str, *, headers: dict | None = None,
                json_body: dict | None = None, cache: bool = True,
                timeout: float | None = None) -> Response:
        key = f"{method} {url} {json.dumps(json_body, sort_keys=True) if json_body else ''}"
        auth = (headers or {}).get("Authorization") or (headers or {}).get("x-api-key") or ""
        key += hashlib.sha256(auth.encode()).hexdigest()[:8] if auth else ""
        cf = self._cache_file(key) if cache else None
        if cf and cf.exists() and time.time() - cf.stat().st_mtime < self.config.cache_ttl:
            d = json.loads(cf.read_text(encoding="utf-8"))
            return Response(d["url"], d["status"], d["text"], from_cache=True)

        target, extra = self._route(url)
        host = urlparse(url).netloc
        last = ""
        for attempt in range(self.config.retries):
            self._wait(host)
            try:
                r = self.session.request(
                    method, target, headers={**extra, **(headers or {})}, json=json_body,
                    timeout=timeout or self.config.timeout,
                )
            except requests.RequestException as exc:
                last = str(exc)
                time.sleep(1.5 ** attempt)
                continue
            self.requests_made += 1
            if r.status_code in RETRY and attempt < self.config.retries - 1:
                ra = r.headers.get("Retry-After", "")
                time.sleep(min(float(ra) if ra.isdigit() else 2 ** attempt, 30))
                last = f"HTTP {r.status_code}"
                continue
            resp = Response(url, r.status_code, r.text)
            if cf and resp.ok:
                cf.write_text(json.dumps({"url": url, "status": r.status_code, "text": r.text}),
                              encoding="utf-8")
            if self.config.verbose:
                print(f"    {r.status_code} {url[:110]}")
            if not resp.ok:
                self.failures.append(f"{r.status_code} {url}")
            return resp
        self.failures.append(f"{last} {url}")
        return Response(url, 0, "")

    def get(self, url: str, **kw) -> Response:
        return self.request("GET", url, **kw)

    def post(self, url: str, body: dict, **kw) -> Response:
        return self.request("POST", url, json_body=body, **kw)

    # -- pages -----------------------------------------------------------------

    def allowed(self, url: str) -> bool:
        """robots.txt check for ordinary pages, using our own user-agent."""
        p = urlparse(url)
        origin = f"{p.scheme}://{p.netloc}"
        if origin not in self._robots:
            rp = RobotFileParser()
            r = self.get(origin + "/robots.txt")
            if r.ok:
                rp.parse(r.text.splitlines())
                self._robots[origin] = rp
            else:
                self._robots[origin] = None  # no robots.txt: allowed
        rp = self._robots[origin]
        ok = True if rp is None else rp.can_fetch(self.config.user_agent, url)
        if not ok:
            self.blocked_by_robots.append(url)
        return ok

    def page(self, url: str) -> Response:
        if not self.allowed(url):
            return Response(url, 0, "")
        return self.get(url, headers={"Accept": "text/html,application/xhtml+xml"})
