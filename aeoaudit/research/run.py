"""Orchestration for `aeoaudit research`: collect live, build prompts, write files.

Outputs, in <out>/<site>-research/:

  research.json   everything: setup, captures, prompts, facts, press, directory
                  presence, name collisions. Upload this into the web tool.
  prompts.json    the prompt set alone, with sources, for `aeoaudit answers`
  prompts.csv     the same, for a spreadsheet
  research.md     a readable summary of what was collected and what it means
"""

from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from . import collectors as C
from . import facts as F
from .net import Net, NetConfig
from .profiles import Company, detect_industry, industry, reg_domain
from .prompts import STAGES, build_candidates, coverage, pick


@dataclass
class Options:
    pages: int = 15
    competitor_pages: int = 4
    prompts: int = 30
    depth: str = "normal"
    suggest: bool = True
    reddit: bool = True
    hn: bool = True
    news: bool = True
    wiki: bool = True
    firecrawl: object = None
    cache: bool = True
    verbose: bool = True
    out: Path = Path("reports")
    notes: list[str] = field(default_factory=list)


def _say(opts: Options, msg: str) -> None:
    if opts.verbose:
        print(msg)


def research(co: Company, opts: Options) -> dict:
    net = Net(NetConfig(cache_dir=Path(".aeocache/research") if opts.cache else None, verbose=False))
    caps = []

    _say(opts, f"\nResearching {co.name} ({co.domain})")
    _say(opts, "  · own site")
    own, info = C.collect_site(net, co.domain, opts.pages, co.name)
    caps += own
    if not own:
        opts.notes.append(f"Could not fetch {co.domain}: check the address, robots.txt or bot protection "
                          f"(--firecrawl --proxy stealth helps with the latter in the audit command).")
    site_text = " ".join([info.get("title", ""), info.get("meta_description", ""), info.get("homepage_text", "")])
    if co.industry == "auto":
        co.industry, score = detect_industry(site_text)
        _say(opts, f"    industry detected: {industry(co.industry)['name']} (score {score})")
    if not co.category:
        guess = C.guess_category(info.get("meta_description", ""), info.get("title", ""))
        if guess:
            co.category = guess
            _say(opts, f"    category from the site's own description: \"{guess}\"")
        else:
            opts.notes.append(f"No category found in the site's description; using the {industry(co.industry)['name']} "
                              f"default \"{co.cat}\". Pass --category for better prompts.")

    for comp in co.competitors:
        if comp.domain:
            _say(opts, f"  · {comp.name} site")
            caps += C.collect_site(net, comp.domain, opts.competitor_pages, comp.name)[0]

    suggest_caps = []
    if opts.suggest:
        _say(opts, "  · autocomplete (Google, Bing, DuckDuckGo)")
        suggest_caps = C.collect_suggest(net, co, opts.depth)
        caps += suggest_caps
    suggested = C.suggested_competitors(suggest_caps, co)

    queries = list(dict.fromkeys([co.cats, co.the_job, co.name]))
    if opts.reddit:
        _say(opts, "  · Reddit")
        caps += C.collect_reddit(net, queries, threads=2 if opts.depth != "light" else 0)
    if opts.hn and co.industry in ("saas", "dev", "sec", "fin", "other"):
        _say(opts, "  · Hacker News")
        caps += C.collect_hn(net, queries)
    if co.industry == "dev":
        _say(opts, "  · Stack Overflow")
        caps += C.collect_stackexchange(net, [co.the_job, co.cat])

    news_items = []
    if opts.news:
        _say(opts, "  · Google News")
        ncaps, news_items = C.collect_news(net, [co.name] + [c.name for c in co.competitors[:3]], co)
        caps += ncaps
    same_name = C.collect_wiki(net, co) if opts.wiki else {"checked": False, "same_name": []}

    presence, checks = [], []
    if opts.firecrawl:
        _say(opts, f"  · industry sources via Firecrawl ({industry(co.industry)['name']})")
        icaps, presence = C.collect_industry(opts.firecrawl, co, verbose=opts.verbose)
        caps += icaps
    else:
        checks = C.manual_checks(co)

    cap_dicts = [c.to_dict() for c in caps if not c.empty]
    groups, off = build_candidates(cap_dicts, co)
    prompts = pick(groups, opts.prompts)
    own_dom = reg_domain(co.domain)
    facts = F.extract(cap_dicts, lambda u: reg_domain(u) == own_dom)

    if not any(p["stage"] == "V" for p in prompts):
        opts.notes.append("No Checking-stage questions were found (questions that name the company). "
                          "The company may be too new for autocomplete; add them by hand in the web tool.")
    if same_name["same_name"]:
        opts.notes.append(f"{len(same_name['same_name'])} other things share the name \"{co.name}\" on Wikipedia. "
                          "Check answers for mix-ups before counting mentions.")

    bundle = {
        "kind": "aeo-research", "v": 1,
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "setup": co.to_setup(),
        "industry": {"key": co.industry, "name": industry(co.industry)["name"]},
        "captures": cap_dicts,
        "prompts": prompts,
        "candidates": len(groups),
        "off_topic": off[:200],
        "suggested_competitors": suggested,
        "facts": facts,
        "news": news_items,
        "presence": presence,
        "checks": checks,
        "same_name": same_name,
        "stats": {"requests": net.requests_made, "failures": net.failures[:50],
                  "blocked_by_robots": net.blocked_by_robots[:50],
                  "firecrawl_credits": getattr(opts.firecrawl, "credits_used", 0)},
        "notes": opts.notes,
    }
    return bundle


def write_outputs(bundle: dict, out: Path) -> Path:
    stem = re.sub(r"[^a-z0-9-]+", "-", reg_domain(bundle["setup"]["domain"]) or "site").strip("-")
    d = out / f"{stem}-research"
    d.mkdir(parents=True, exist_ok=True)
    (d / "research.json").write_text(json.dumps(bundle, indent=1, ensure_ascii=False), encoding="utf-8")
    (d / "prompts.json").write_text(json.dumps({"kind": "aeo-prompts", "v": 1, "setup": bundle["setup"],
                                                "prompts": bundle["prompts"]}, indent=1, ensure_ascii=False),
                                    encoding="utf-8")
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["id", "stage", "prompt", "names_company", "feeds", "sources", "from"])
    for p in bundle["prompts"]:
        w.writerow([p["id"], STAGES[p["stage"]], p["text"], "yes" if p["branded"] else "", p["tags"], p["n"],
                    " | ".join(s["title"] or s["url"] for s in p["src"])])
    (d / "prompts.csv").write_text(buf.getvalue(), encoding="utf-8")
    (d / "research.md").write_text(summary_md(bundle), encoding="utf-8")
    return d


def summary_md(b: dict) -> str:
    s, caps = b["setup"], b["captures"]
    by_src: dict[str, int] = {}
    for c in caps:
        by_src[c.get("src") or "page"] = by_src.get(c.get("src") or "page", 0) + 1
    L = [f"# Research: {s['name']}", "",
         f"Collected {b['at']} for {s['domain']} ({b['industry']['name']}). "
         f"{len(caps)} captures, {b['candidates']} distinct buyer questions and searches, "
         f"{len(b['prompts'])} prompts picked.", "",
         "## Where it came from", "", "| Source | Captures |", "|---|---|"]
    L += [f"| {k} | {v} |" for k, v in sorted(by_src.items(), key=lambda x: -x[1])]
    cov = coverage(b["prompts"])
    L += ["", "## Prompts by buyer stage", "", " · ".join(f"{k} {v}" for k, v in cov.items()), "",
          "| ID | Stage | Prompt | Sources |", "|---|---|---|---|"]
    for p in b["prompts"]:
        L.append(f"| {p['id']} | {STAGES[p['stage']]} | {p['text'].replace('|', '/')} | {p['n']} |")
    if b["suggested_competitors"]:
        L += ["", "## Competitors suggested by autocomplete", "",
              "Searches for \"" + s["name"] + " vs\" were completed with: " + ", ".join(b["suggested_competitors"]) +
              ". Add the real ones with --competitor and run again."]
    f = b["facts"]
    if any(f.values()):
        L += ["", "## Facts stated on the company's own site", "",
              "The reference for checking answers. More than one value for the same thing on your own site is "
              "itself a finding.", ""]
        for kind in ("price", "time", "count", "founded"):
            for x in f[kind][:6]:
                L.append(f"- {kind}: **{x['value']}** ({x['url']})")
    if b["news"]:
        outlets: dict[str, int] = {}
        for n in b["news"]:
            if n["subject"] == s["name"] and n["outlet"]:
                outlets[n["outlet"]] = outlets.get(n["outlet"], 0) + 1
        if outlets:
            L += ["", "## Press covering the company", "",
                  ", ".join(f"{k} ({v})" for k, v in sorted(outlets.items(), key=lambda x: -x[1])[:15])]
    if b["presence"]:
        L += ["", "## Industry sources (Firecrawl)", "", "| Site | Group | Company found |", "|---|---|---|"]
        L += [f"| {p['domain']} | {p['group']} | {'yes' if p['listed'] else 'no'} |" for p in b["presence"]]
    elif b["checks"]:
        L += ["", "## Industry sources to check by hand", "",
              "Set FIRECRAWL_API_KEY and add --firecrawl to search these automatically.", ""]
        L += [f"- {c['domain']} ({c['group']}): {c['check']}" for c in b["checks"][:25]]
    if b["same_name"].get("same_name"):
        L += ["", "## Same name, different thing", ""]
        L += [f"- {x['title']}: {x['snippet']}" for x in b["same_name"]["same_name"]]
    if b["notes"]:
        L += ["", "## Notes", ""] + [f"- {n}" for n in b["notes"]]
    st = b["stats"]
    L += ["", f"_{st['requests']} requests, {len(st['failures'])} failed, {len(st['blocked_by_robots'])} skipped "
              f"for robots.txt, {st['firecrawl_credits']} Firecrawl credits._", ""]
    return "\n".join(L)
