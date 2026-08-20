"""Command-line entrypoint."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

from .crawl import audit_site, normalize_root
from .report import build_html, print_summary


def _make_firecrawl(args):
    from .firecrawl import FirecrawlError, client_from_env

    cache = None if args.no_cache else Path(args.cache_dir)
    try:
        return client_from_env(cache_dir=cache, proxy=args.proxy)
    except FirecrawlError as exc:
        print(f"\n  {exc}\n", file=sys.stderr)
        print("  Set it with:  export FIRECRAWL_API_KEY=fc-...\n", file=sys.stderr)
        raise SystemExit(2)


def cmd_selftest(args) -> int:
    """Verify the API key and the endpoint contract before spending credits."""
    client = _make_firecrawl(args)
    print("\n  Checking Firecrawl…")
    report = client.selftest(args.url)
    print(f"  base_url: {report['base_url']}")
    for name in ("scrape", "map"):
        info = report.get(name, {})
        mark = "ok  " if info.get("ok") else "FAIL"
        detail = (
            f"status={info.get('status')} html={info.get('html_bytes')}B links={info.get('links')}"
            if name == "scrape" and info.get("ok")
            else f"urls={info.get('urls')}"
            if info.get("ok")
            else info.get("error", "")
        )
        print(f"  [{mark}] /{name}  {detail}")
    print(f"  credits used by this test: {report['credits_used']}\n")
    ok = report.get("scrape", {}).get("ok") and report.get("map", {}).get("ok")
    if not ok:
        print("  Fix the failures above before running an audit.\n", file=sys.stderr)
        return 1
    print("  Ready. Run an audit with --firecrawl.\n")
    return 0


def cmd_audit(args) -> int:
    root = normalize_root(args.url)
    firecrawl = _make_firecrawl(args) if args.firecrawl else None

    if not args.quiet:
        print(f"\nAuditing {root}")
        if firecrawl:
            est = args.max_pages + 1 + (args.max_pdfs if args.read_pdfs else 0)
            print(f"  Firecrawl enabled — up to ~{est} credits "
                  f"({args.max_pages} pages + 1 map + {args.max_pdfs} PDFs), "
                  f"cached runs cost less")

    result = audit_site(
        root,
        max_pages=args.max_pages,
        render=not args.no_render,
        delay=args.delay,
        verbose=not args.quiet,
        firecrawl=firecrawl,
        max_map=args.max_map,
        read_pdfs=args.read_pdfs,
        max_pdfs=args.max_pdfs,
        workers=args.workers,
    )

    if result.pages_crawled == 0:
        print("\n  Could not fetch any pages. Check the URL and network access.\n",
              file=sys.stderr)
        return 1

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = re.sub(r"[^a-z0-9-]+", "-", urlparse(root).netloc.lower()).strip("-") or "site"

    json_path = out_dir / f"{stem}.json"
    json_path.write_text(result.to_json(), encoding="utf-8")

    print_summary(result)
    for note in result.notes:
        print(f"  · {note}")
    print()
    print(f"  JSON  {json_path}")

    if not args.json_only:
        html_path = out_dir / f"{stem}.html"
        html_path.write_text(build_html(result), encoding="utf-8")
        print(f"  HTML  {html_path}")
    print()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="aeo-audit",
        description="Find out what AI systems can actually see on a website.",
        epilog="Audit sites you own or have permission to audit.",
    )
    sub = parser.add_subparsers(dest="command")

    def add_firecrawl_flags(p):
        p.add_argument("--firecrawl", action="store_true",
                       help="Use Firecrawl for rendering, site mapping and PDF reading "
                            "(needs FIRECRAWL_API_KEY)")
        p.add_argument("--proxy", choices=["basic", "stealth", "auto"], default=None,
                       help="Firecrawl proxy mode; 'stealth' for heavily bot-protected sites")
        p.add_argument("--cache-dir", default=".aeocache",
                       help="Where to cache Firecrawl responses (default: .aeocache)")
        p.add_argument("--no-cache", action="store_true", help="Disable the response cache")

    audit = sub.add_parser("audit", help="Audit a site")
    audit.add_argument("url")
    audit.add_argument("-n", "--max-pages", type=int, default=25,
                       help="Pages to audit (default: 25)")
    audit.add_argument("-o", "--out", default="reports", help="Output directory")
    audit.add_argument("--no-render", action="store_true",
                       help="Skip the rendered eye (disables render-diff checks)")
    audit.add_argument("--delay", type=float, default=0.5,
                       help="Seconds between requests (default: 0.5)")
    audit.add_argument("--workers", type=int, default=1,
                       help="Parallel page fetches (default: 1; try 5 with --firecrawl)")
    audit.add_argument("--max-map", type=int, default=5000,
                       help="URL ceiling for Firecrawl /map (default: 5000)")
    audit.add_argument("--max-pdfs", type=int, default=40,
                       help="How many PDFs to read (default: 40)")
    audit.add_argument("--no-pdfs", dest="read_pdfs", action="store_false",
                       help="Do not read PDF contents")
    audit.add_argument("--json-only", action="store_true")
    audit.add_argument("-q", "--quiet", action="store_true")
    add_firecrawl_flags(audit)

    test = sub.add_parser("selftest", help="Verify the Firecrawl key and endpoints")
    test.add_argument("--url", default="https://example.com",
                      help="URL to test against (default: https://example.com)")
    add_firecrawl_flags(test)

    return parser


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    # Allow the bare form: `aeo-audit example.com`
    if argv and argv[0] not in ("audit", "selftest", "-h", "--help"):
        argv.insert(0, "audit")

    args = build_parser().parse_args(argv)
    if args.command == "selftest":
        return cmd_selftest(args)
    if args.command == "audit":
        return cmd_audit(args)
    build_parser().print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
