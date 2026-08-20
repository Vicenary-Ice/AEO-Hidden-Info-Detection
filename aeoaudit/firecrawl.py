"""Firecrawl REST client.

Built against the documented HTTP API rather than the SDK, because the SDK churns
and the API surface we need is small. Tries v2 and falls back to v1, and is
tolerant about response shapes for the same reason.

What Firecrawl is used for here, and what it is deliberately NOT used for:

  USED FOR
    - the rendered eye (it runs a real browser behind real proxies)
    - /map, to inventory every URL on the site rather than the handful a
      breadth-first crawl reaches
    - reading PDFs, which turns the format-trap check from filename inference
      into measured evidence

  NOT USED FOR
    - the naive eye. Firecrawl always executes JavaScript, including in
      `rawHtml`. Routing both eyes through it would make every render diff come
      back empty — the tool would report "no issues" on precisely the sites that
      are most broken.
    - crawler-block probing (A-102). That has to originate from your own IP with
      a specific crawler user-agent; Firecrawl's IPs and headers would answer a
      different question.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import requests

DEFAULT_BASE = "https://api.firecrawl.dev"
RETRY_STATUSES = {408, 429, 500, 502, 503, 504}


class FirecrawlError(RuntimeError):
    pass


@dataclass
class FirecrawlConfig:
    api_key: str
    base_url: str = DEFAULT_BASE
    timeout: float = 120.0
    max_retries: int = 3
    backoff: float = 2.0
    proxy: str | None = None          # None | "basic" | "stealth" | "auto"
    cache_dir: Path | None = None     # credits cost money; cache aggressively
    wait_ms: int = 2000               # let client-side content settle


class FirecrawlClient:
    def __init__(self, config: FirecrawlConfig):
        if not config.api_key:
            raise FirecrawlError("No Firecrawl API key. Set FIRECRAWL_API_KEY.")
        self.config = config
        self.session = requests.Session()
        self.session.headers.update(
            {
                "Authorization": f"Bearer {config.api_key}",
                "Content-Type": "application/json",
            }
        )
        self.credits_used = 0
        self.cache_hits = 0
        if config.cache_dir:
            config.cache_dir.mkdir(parents=True, exist_ok=True)

    # -- plumbing ----------------------------------------------------------

    def _cache_path(self, key: str) -> Path | None:
        if not self.config.cache_dir:
            return None
        digest = hashlib.sha256(key.encode()).hexdigest()[:32]
        return self.config.cache_dir / f"{digest}.json"

    def _post(self, path: str, payload: dict, cache_key: str | None = None) -> dict:
        cache_file = self._cache_path(cache_key) if cache_key else None
        if cache_file and cache_file.exists():
            self.cache_hits += 1
            return json.loads(cache_file.read_text(encoding="utf-8"))

        url = f"{self.config.base_url.rstrip('/')}{path}"
        last_error = ""

        for attempt in range(self.config.max_retries):
            try:
                resp = self.session.post(
                    url, json=payload, timeout=self.config.timeout
                )
            except requests.RequestException as exc:
                last_error = str(exc)
                time.sleep(self.config.backoff ** attempt)
                continue

            if resp.status_code in RETRY_STATUSES:
                # Honour Retry-After when the API sends it.
                wait = resp.headers.get("Retry-After")
                delay = float(wait) if wait and wait.isdigit() else self.config.backoff ** attempt
                last_error = f"HTTP {resp.status_code}"
                time.sleep(min(delay, 30))
                continue

            if resp.status_code == 401:
                raise FirecrawlError("Firecrawl rejected the API key (401).")
            if resp.status_code == 402:
                raise FirecrawlError("Firecrawl account is out of credits (402).")
            if resp.status_code >= 400:
                raise FirecrawlError(
                    f"Firecrawl {path} returned {resp.status_code}: {resp.text[:300]}"
                )

            try:
                data = resp.json()
            except ValueError as exc:
                raise FirecrawlError(f"Firecrawl returned non-JSON: {exc}") from exc

            self.credits_used += 1
            if cache_file:
                cache_file.write_text(json.dumps(data), encoding="utf-8")
            return data

        raise FirecrawlError(f"Firecrawl {path} failed after retries: {last_error}")

    def _post_versioned(self, endpoint: str, payload: dict, cache_key: str | None) -> dict:
        """Try v2, fall back to v1 for older accounts."""
        try:
            return self._post(f"/v2/{endpoint}", payload, cache_key)
        except FirecrawlError as exc:
            if "404" not in str(exc):
                raise
            return self._post(f"/v1/{endpoint}", payload, cache_key and cache_key + "|v1")

    # -- operations --------------------------------------------------------

    def scrape(self, url: str, formats: list[str] | None = None,
               parse_pdf: bool = False) -> dict[str, Any]:
        """Scrape one URL. Returns a normalized dict."""
        formats = formats or ["rawHtml", "html", "links"]
        payload: dict[str, Any] = {
            "url": url,
            "formats": formats,
            "onlyMainContent": False,   # we do our own extraction, symmetrically
            "waitFor": self.config.wait_ms,
            "blockAds": True,
            "removeBase64Images": True,
        }
        if parse_pdf:
            payload["parsePDF"] = True
        if self.config.proxy:
            payload["proxy"] = self.config.proxy

        raw = self._post_versioned("scrape", payload, cache_key=f"scrape|{url}|{','.join(formats)}|{parse_pdf}")
        return self._normalize_scrape(raw, url)

    @staticmethod
    def _normalize_scrape(raw: dict, url: str) -> dict[str, Any]:
        data = raw.get("data") if isinstance(raw.get("data"), dict) else raw
        data = data or {}
        meta = data.get("metadata") or {}
        links = data.get("links") or []
        if links and isinstance(links[0], dict):
            links = [l.get("url", "") for l in links if l.get("url")]
        return {
            "url": meta.get("sourceURL") or meta.get("url") or url,
            "html": data.get("rawHtml") or data.get("html") or "",
            "clean_html": data.get("html") or "",
            "markdown": data.get("markdown") or "",
            "links": links,
            "status": meta.get("statusCode"),
            "title": meta.get("title") or "",
            "description": meta.get("description") or "",
            "error": data.get("error") or raw.get("error"),
        }

    def map_site(self, url: str, limit: int = 5000,
                 include_subdomains: bool = False) -> list[str]:
        """Every URL Firecrawl can find on the site.

        This is the single biggest upgrade over a breadth-first crawl: a document
        library buried three levels deep shows up here even though link-following
        from the homepage would never reach it inside a sane page budget.
        """
        payload: dict[str, Any] = {
            "url": url,
            "limit": limit,
            "includeSubdomains": include_subdomains,
        }
        raw = self._post_versioned("map", payload, cache_key=f"map|{url}|{limit}|{include_subdomains}")
        links = raw.get("links") or (raw.get("data") or {}).get("links") or []
        out: list[str] = []
        for item in links:
            if isinstance(item, str):
                out.append(item)
            elif isinstance(item, dict) and item.get("url"):
                out.append(item["url"])
        return out

    def read_pdf(self, url: str) -> str:
        """Extract a PDF's text. Returns markdown, or '' if it could not be read."""
        try:
            result = self.scrape(url, formats=["markdown"], parse_pdf=True)
            return result.get("markdown") or ""
        except FirecrawlError:
            return ""

    def selftest(self, url: str = "https://example.com") -> dict[str, Any]:
        """Verify the key, the endpoints, and the response shape before a real run."""
        out: dict[str, Any] = {"base_url": self.config.base_url}
        try:
            scraped = self.scrape(url, formats=["rawHtml", "links"])
            out["scrape"] = {
                "ok": bool(scraped["html"]),
                "status": scraped["status"],
                "html_bytes": len(scraped["html"]),
                "links": len(scraped["links"]),
            }
        except FirecrawlError as exc:
            out["scrape"] = {"ok": False, "error": str(exc)}
        try:
            mapped = self.map_site(url, limit=25)
            out["map"] = {"ok": True, "urls": len(mapped), "sample": mapped[:3]}
        except FirecrawlError as exc:
            out["map"] = {"ok": False, "error": str(exc)}
        out["credits_used"] = self.credits_used
        return out


def client_from_env(cache_dir: Path | None = None,
                    proxy: str | None = None,
                    base_url: str | None = None) -> FirecrawlClient:
    return FirecrawlClient(
        FirecrawlConfig(
            api_key=os.environ.get("FIRECRAWL_API_KEY", ""),
            base_url=base_url or os.environ.get("FIRECRAWL_BASE_URL", DEFAULT_BASE),
            cache_dir=cache_dir,
            proxy=proxy,
        )
    )
