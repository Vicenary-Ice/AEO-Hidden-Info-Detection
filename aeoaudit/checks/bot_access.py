"""Can AI systems fetch this site at all?

Two independent questions, because they fail independently:
  1. Does robots.txt permit the crawler?  (stated policy)
  2. Does the server actually serve it?   (real behaviour)

Question 2 is the one that catches the silent killer: a bot-protection rule at
the CDN that blocks AI crawlers while robots.txt happily allows them. Nobody on
the marketing team knows it is there, and no dashboard reports it.
"""

from __future__ import annotations

import re
from urllib.parse import urljoin, urlparse

from . import make_finding
from ..fetcher import AI_CRAWLERS, Fetcher
from ..models import Finding

# A block is any refusal that a permissive site would not produce.
BLOCK_STATUSES = {401, 403, 405, 406, 418, 429, 451, 503}


def parse_robots(text: str) -> dict[str, list[tuple[str, str]]]:
    """Parse robots.txt into {user_agent_lower: [(rule, path), ...]}.

    Deliberately simple and permissive about formatting, because real robots.txt
    files in the wild are messy.
    """
    groups: dict[str, list[tuple[str, str]]] = {}
    current: list[str] = []
    expecting_agents = True

    for raw in (text or "").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        field, _, value = line.partition(":")
        field = field.strip().lower()
        value = value.strip()

        if field == "user-agent":
            if not expecting_agents:
                current = []
                expecting_agents = True
            current.append(value.lower())
            groups.setdefault(value.lower(), [])
        elif field in ("disallow", "allow"):
            expecting_agents = False
            for agent in current:
                groups.setdefault(agent, []).append((field, value))
    return groups


def _rules_for(groups: dict[str, list[tuple[str, str]]], agent: str) -> list[tuple[str, str]]:
    """Rules that apply to an agent: its own group, else the wildcard group."""
    agent = agent.lower()
    if agent in groups:
        return groups[agent]
    return groups.get("*", [])


def blocks_root(rules: list[tuple[str, str]]) -> bool:
    """Does this rule set block the whole site?"""
    disallow_all = any(r == "disallow" and p == "/" for r, p in rules)
    allow_all = any(r == "allow" and p in ("/", "*") for r, p in rules)
    return disallow_all and not allow_all


def blocked_paths(rules: list[tuple[str, str]]) -> list[str]:
    return [p for r, p in rules if r == "disallow" and p and p != "/"]


def check_bot_access(
    fetcher: Fetcher,
    root_url: str,
    probe_url: str | None = None,
    crawlers: list[str] | None = None,
) -> list[Finding]:
    findings: list[Finding] = []
    crawlers = crawlers or list(AI_CRAWLERS.keys())
    origin = f"{urlparse(root_url).scheme}://{urlparse(root_url).netloc}"
    probe_url = probe_url or root_url

    # --- stated policy ---------------------------------------------------
    status, body = fetcher.fetch_text(urljoin(origin + "/", "robots.txt"))
    groups: dict[str, list[tuple[str, str]]] = {}

    if status is None or status >= 400 or not body.strip():
        findings.append(
            make_finding(
                "A-103",
                None,
                "No robots.txt is published, so AI crawler access is unmanaged.",
                evidence=f"GET {origin}/robots.txt returned {status}.",
            )
        )
    else:
        groups = parse_robots(body)
        for crawler in crawlers:
            rules = _rules_for(groups, crawler)
            if blocks_root(rules):
                explicit = crawler.lower() in groups
                findings.append(
                    make_finding(
                        "A-101",
                        None,
                        f"{crawler} is disallowed from the entire site in robots.txt.",
                        evidence=(
                            f"robots.txt group '{crawler if explicit else '*'}' "
                            f"contains Disallow: /"
                        ),
                        data={"crawler": crawler, "explicit_group": explicit},
                    )
                )

    # --- real behaviour --------------------------------------------------
    # Establish a control: what does an ordinary browser get? If the page is
    # broken for everyone, a crawler 403 is not a crawler-specific block.
    control_status, _, _, _ = fetcher.fetch_naive(probe_url, crawler="Bingbot")

    for crawler in crawlers:
        rules = _rules_for(groups, crawler) if groups else []
        if blocks_root(rules):
            continue  # already reported as stated policy; no need to double-count

        status, err = fetcher.probe_user_agent(probe_url, crawler)
        if status in BLOCK_STATUSES and status != control_status:
            findings.append(
                make_finding(
                    "A-102",
                    probe_url,
                    f"{crawler} is refused by the server ({status}) even though "
                    f"robots.txt allows it.",
                    evidence=(
                        f"GET {probe_url} as {crawler} -> HTTP {status}; "
                        f"same URL as a generic crawler -> HTTP {control_status}."
                    ),
                    data={"crawler": crawler, "status": status,
                          "control_status": control_status},
                )
            )

    # --- discovery -------------------------------------------------------
    sitemap_declared = bool(re.search(r"(?im)^\s*sitemap\s*:", body or ""))
    smap_status, smap_body = fetcher.fetch_text(urljoin(origin + "/", "sitemap.xml"))
    if not sitemap_declared and (smap_status is None or smap_status >= 400 or "<" not in smap_body):
        findings.append(
            make_finding(
                "A-602",
                None,
                "No sitemap.xml found and none declared in robots.txt.",
                evidence=f"GET {origin}/sitemap.xml returned {smap_status}.",
            )
        )

    return findings
