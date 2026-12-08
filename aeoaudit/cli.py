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


def _company(args):
    from .research.profiles import Company, Competitor, reg_domain

    domain = reg_domain(args.url)
    name = args.name or domain.split(".")[0].replace("-", " ").title()
    comps = []
    for raw in args.competitor or []:
        nm, _, dom = raw.partition("=")
        comps.append(Competitor(nm.strip(), reg_domain(dom) if dom.strip() else ""))
    return Company(
        name=name, domain=domain, industry=args.industry, category=args.category or "",
        job=args.job or "", buyer=args.buyer or "", roles=args.roles or "", region=args.region or "",
        aliases=args.alias or [], topic=args.topic or [], competitors=comps,
        market=args.market, language=args.language,
    )


def cmd_research(args) -> int:
    from .research.prompts import coverage
    from .research.run import Options, research, write_outputs

    co = _company(args)
    fc = _make_firecrawl(args) if args.firecrawl else None
    opts = Options(pages=args.pages, prompts=args.prompts, depth=args.depth, suggest=not args.no_suggest,
                   reddit=not args.no_reddit, hn=not args.no_hn, news=not args.no_news, firecrawl=fc,
                   cache=not args.no_cache, verbose=not args.quiet, out=Path(args.out))
    bundle = research(co, opts)
    d = write_outputs(bundle, Path(args.out))
    cov = coverage(bundle["prompts"])
    print(f"\n  {len(bundle['captures'])} captures, {bundle['candidates']} buyer questions and searches, "
          f"{len(bundle['prompts'])} prompts")
    print("  " + " · ".join(f"{k} {v}" for k, v in cov.items()))
    if bundle["suggested_competitors"]:
        print("  Autocomplete suggests these competitors: " + ", ".join(bundle["suggested_competitors"]))
    for n in bundle["notes"]:
        print(f"  · {n}")
    print(f"\n  {d / 'research.json'}   upload into web/index.html (Research step)")
    print(f"  {d / 'prompts.json'}    run with: python -m aeoaudit.cli answers {d / 'prompts.json'}")
    print(f"  {d / 'research.md'}\n")
    return 0 if bundle["captures"] else 1


def cmd_answers(args) -> int:
    import json

    from .research.engines import ENGINES, paste_pack, run
    from .research.net import Net, NetConfig

    src = Path(args.prompts)
    data = json.loads(src.read_text(encoding="utf-8"))
    prompts = data.get("prompts", []) if isinstance(data, dict) else data
    if args.limit:
        prompts = prompts[: args.limit]
    if not prompts:
        print("\n  No prompts in that file.\n", file=sys.stderr)
        return 1
    only = [e.strip() for e in args.engines.split(",")] if args.engines else None
    net = Net(NetConfig(cache_dir=None, min_interval=0.3))
    with_keys = [E(net).label for E in ENGINES if E(net).available and (not only or E.label.lower() in [o.lower() for o in only])]
    print(f"\n  {len(prompts)} prompts x {args.rounds} rounds on: {', '.join(with_keys) or 'no engine (no API keys set)'}")
    answers, missing, errors = run(net, prompts, args.rounds, only, verbose=not args.quiet)
    out = src.parent
    (out / "answers.json").write_text(json.dumps(answers, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"\n  {len(answers)} answers  ->  {out / 'answers.json'}   (web tool: Run step, Import answers in bulk)")
    if missing:
        (out / "paste-pack.md").write_text(paste_pack(prompts, missing, args.rounds), encoding="utf-8")
        print(f"  No API key for {', '.join(missing)}  ->  {out / 'paste-pack.md'} to run them by hand")
        print("  Keys: OPENAI_API_KEY, ANTHROPIC_API_KEY, GEMINI_API_KEY, PERPLEXITY_API_KEY")
    if errors:
        print(f"  {len(errors)} calls failed; first: {errors[0][:160]}")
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

    res = sub.add_parser("research", help="Collect live buyer questions and facts; build the prompt set")
    res.add_argument("url", help="The company's website")
    res.add_argument("--name", help="Company name (default: from the domain)")
    res.add_argument("--industry", default="auto",
                     help="Industry profile key (legal, saas, dev, shop, health, fin, local, travel, estate, "
                          "edu, agency, food, sec, other) or auto (default)")
    res.add_argument("--category", help='What buyers call it, e.g. "AI law firm"')
    res.add_argument("--job", help='The job it does, e.g. "contract review"')
    res.add_argument("--buyer", help='The main buyer, e.g. "startup"')
    res.add_argument("--roles", help="Other buyer roles, comma separated")
    res.add_argument("--region", help='For local businesses, e.g. "in Austin"')
    res.add_argument("--alias", action="append", help="Other names the company goes by (repeatable)")
    res.add_argument("--topic", action="append", help="Topic words that keep research relevant (repeatable)")
    res.add_argument("--competitor", action="append", metavar="NAME=DOMAIN",
                     help='A competitor, e.g. "Arceus=arceus.legal" (repeatable)')
    res.add_argument("--prompts", type=int, default=30, help="Prompts to pick (default: 30)")
    res.add_argument("--pages", type=int, default=15, help="Own-site pages to read (default: 15)")
    res.add_argument("--depth", choices=["light", "normal", "deep"], default="normal",
                     help="How far to expand autocomplete seeds (default: normal)")
    res.add_argument("--market", default="us", help="Country code for search (default: us)")
    res.add_argument("--language", default="en", help="Language code (default: en)")
    res.add_argument("--no-suggest", action="store_true", help="Skip autocomplete")
    res.add_argument("--no-reddit", action="store_true", help="Skip Reddit")
    res.add_argument("--no-hn", action="store_true", help="Skip Hacker News")
    res.add_argument("--no-news", action="store_true", help="Skip Google News")
    res.add_argument("-o", "--out", default="reports", help="Output directory")
    res.add_argument("-q", "--quiet", action="store_true")
    add_firecrawl_flags(res)

    ans = sub.add_parser("answers", help="Run the prompts through AI models whose API keys are set")
    ans.add_argument("prompts", help="prompts.json or research.json from the research command")
    ans.add_argument("--rounds", type=int, default=1, help="Rounds per prompt (default: 1; 3 shows the noise)")
    ans.add_argument("--engines", help="Comma-separated subset: ChatGPT,Claude,Gemini,Perplexity")
    ans.add_argument("--limit", type=int, default=0, help="Only the first N prompts (for a cheap test)")
    ans.add_argument("-q", "--quiet", action="store_true")

    test = sub.add_parser("selftest", help="Verify the Firecrawl key and endpoints")
    test.add_argument("--url", default="https://example.com",
                      help="URL to test against (default: https://example.com)")
    add_firecrawl_flags(test)

    return parser


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    # Allow the bare form: `aeo-audit example.com`
    if argv and argv[0] not in ("audit", "research", "answers", "selftest", "-h", "--help"):
        argv.insert(0, "audit")

    args = build_parser().parse_args(argv)
    if args.command == "selftest":
        return cmd_selftest(args)
    if args.command == "audit":
        return cmd_audit(args)
    if args.command == "research":
        return cmd_research(args)
    if args.command == "answers":
        return cmd_answers(args)
    build_parser().print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
