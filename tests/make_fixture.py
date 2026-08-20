"""Generates a deliberately broken site with a documented list of planted defects.

Every planted defect maps to an issue code. The validation test asserts the
auditor finds all of them — and, just as importantly, that it does not invent
issues that were not planted.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).parent / "fixtures" / "brokensite"

# What we planted, and what should catch it.
PLANTED = {
    "A-101": "robots.txt disallows GPTBot entirely",
    "A-102": "server 403s ClaudeBot at the 'CDN' layer",
    "A-201": "pricing.html injects ~half its content client-side",
    "A-202": "platform.html is an empty shell without JavaScript",
    "A-302": "8 substantive PDFs under /resources with no HTML equivalent",
    "A-303": "specs.html shows the comparison table only as an image",
    "A-401": "about.html is 900+ words with no headings",
    "A-402": "specs.html jumps h1 -> h4",
    "A-403": "specs.html has a 600-word section",
    "A-404": "about.html has no list, table or question heading",
    "A-501": "no Organization JSON-LD anywhere",
    "A-502": "homepage copy never states the category in plain text",
    "A-503": "docs.html has no <title>",
    "A-504": "several pages have no meta description",
    "A-602": "no sitemap.xml",
}

SHELL = """<!doctype html><html lang="en"><head><meta charset="utf-8">
{title}{desc}</head><body>{body}</body></html>"""


def page(title: str | None, desc: str | None, body: str) -> str:
    return SHELL.format(
        title=f"<title>{title}</title>" if title else "",
        desc=f'<meta name="description" content="{desc}">' if desc else "",
        body=body,
    )


def build() -> None:
    ROOT.mkdir(parents=True, exist_ok=True)
    (ROOT / "resources").mkdir(exist_ok=True)

    nav = """<nav><a href="/">Home</a> <a href="/platform.html">Platform</a>
    <a href="/pricing.html">Pricing</a> <a href="/docs.html">Docs</a>
    <a href="/about.html">About</a> <a href="/specs.html">Specs</a></nav>"""

    # --- homepage: all slogan, no category statement, no schema -----------
    (ROOT / "index.html").write_text(
        page(
            "Northwind — Transform Your Workflow",
            "Unlock the next generation of seamless productivity.",
            nav + """
            <main>
            <h1>Transform how your team works</h1>
            <p>Unlock seamless productivity. Empower every stakeholder. Reimagine
            what's possible with a cutting-edge platform built to elevate outcomes
            across the modern enterprise.</p>
            <p>Best-in-class. World-class. Revolutionize your operations today.</p>
            <p><a href="/platform.html">Explore the platform</a></p>
            </main>""",
        ),
        encoding="utf-8",
    )

    # --- platform: empty shell, everything client-side --------------------
    (ROOT / "platform.html").write_text(
        page(
            "Platform — Northwind",
            "The Northwind platform.",
            nav + """
            <main id="app"></main>
            <script>
            document.getElementById('app').innerHTML = `
            <h1>The Northwind Platform</h1>
            <p>Northwind is a data observability platform for engineering teams
            running high-volume pipelines. It monitors freshness, volume, schema
            and distribution across every table in your warehouse.</p>
            <h2>Pipeline monitoring</h2>
            <p>Northwind connects to Snowflake, BigQuery, Databricks and Redshift
            and profiles every table on a rolling schedule. Anomalies are detected
            against a learned baseline rather than static thresholds.</p>
            <h2>Incident routing</h2>
            <p>When an anomaly clears the confidence threshold, Northwind opens an
            incident, attaches the affected downstream assets from the lineage
            graph, and routes it to the owning team in Slack or PagerDuty.</p>
            <h2>Lineage</h2>
            <p>Column-level lineage is parsed directly from query logs, so it stays
            accurate without manual annotation. Engineers can trace any dashboard
            back to the source tables that feed it.</p>
            <h2>Deployment</h2>
            <p>Northwind runs as a managed service or in your own VPC. The VPC
            deployment is used by teams with data residency requirements and never
            moves customer data outside the account boundary.</p>`;
            </script>""",
        ),
        encoding="utf-8",
    )

    # --- pricing: half server-rendered, half injected ---------------------
    (ROOT / "pricing.html").write_text(
        page(
            "Pricing — Northwind",
            "Northwind pricing.",
            nav + """
            <main>
            <h1>Pricing</h1>
            <p>Northwind is priced per monitored table, billed annually. Every plan
            includes unlimited users, unlimited alert destinations, and access to
            the full monitoring engine. There is no separate charge for seats,
            queries, or alert volume, which means the bill does not move when a
            team grows or when an incident generates a burst of notifications.</p>
            <p>Teams start on the Standard plan and move to Enterprise when they
            need VPC deployment or single sign-on. Migration between plans happens
            mid-contract and is prorated against the remaining term, so there is no
            penalty for upgrading part-way through a year.</p>
            <p>Annual contracts are the default. Monthly billing is available on
            request for teams running a paid pilot before committing to a term.</p>
            <div id="tiers"></div>
            </main>
            <script>
            document.getElementById('tiers').innerHTML = `
            <h2>Standard</h2>
            <p>Standard costs 40 dollars per monitored table per month with a
            minimum of 100 tables. It includes freshness, volume and schema
            monitoring, Slack alerting, and 30 days of incident history.</p>
            <h2>Enterprise</h2>
            <p>Enterprise costs 75 dollars per monitored table per month with a
            minimum of 500 tables. It adds VPC deployment, SAML single sign-on,
            column-level lineage, custom SQL monitors, and a dedicated support
            channel with a four-hour response commitment.</p>
            <h2>What counts as a monitored table</h2>
            <p>A monitored table is any table Northwind profiles on a schedule.
            Views are counted as tables. Tables excluded by a filter rule are not
            billed, and the platform reports billable table counts daily so
            finance teams can reconcile usage against the contract.</p>`;
            </script>""",
        ),
        encoding="utf-8",
    )

    # --- docs: PDF library, and no title ---------------------------------
    pdf_links = "\n".join(
        f'<li><a href="/resources/{name}">{name}</a></li>'
        for name in [
            "northwind-technical-specification.pdf",
            "northwind-product-datasheet.pdf",
            "northwind-installation-guide.pdf",
            "northwind-security-whitepaper.pdf",
            "warehouse-integration-manual.pdf",
            "monitor-configuration-reference.pdf",
            "lineage-technical-guide.pdf",
            "platform-comparison-brochure.pdf",
        ]
    )
    (ROOT / "docs.html").write_text(
        page(
            None,  # no title
            None,  # no description
            nav + f"""
            <main>
            <h1>Documentation</h1>
            <p>All Northwind product documentation is available for download.</p>
            <ul>{pdf_links}</ul>
            </main>""",
        ),
        encoding="utf-8",
    )
    for name in [
        "northwind-technical-specification.pdf",
        "northwind-product-datasheet.pdf",
        "northwind-installation-guide.pdf",
        "northwind-security-whitepaper.pdf",
        "warehouse-integration-manual.pdf",
        "monitor-configuration-reference.pdf",
        "lineage-technical-guide.pdf",
        "platform-comparison-brochure.pdf",
    ]:
        (ROOT / "resources" / name).write_bytes(b"%PDF-1.4 fixture placeholder")

    # --- about: long, flat, nothing quotable ------------------------------
    para = (
        "Northwind was founded by a group of data engineers who had spent years "
        "responding to broken dashboards at three in the morning and wanted a "
        "better way to catch problems before anyone downstream noticed them. The "
        "team had worked across finance, logistics and healthcare, and in every "
        "one of those environments the same pattern repeated itself: a silent "
        "schema change upstream would propagate through a dozen transformations "
        "and surface as a number that looked plausible but was wrong. "
    )
    (ROOT / "about.html").write_text(
        page(
            "About — Northwind",
            None,
            nav + f"<main><h1>About</h1><p>{para * 9}</p></main>",
        ),
        encoding="utf-8",
    )

    # --- specs: broken hierarchy, oversized section, image-only table -----
    long_section = (
        "The monitoring engine profiles each table on a rolling schedule and "
        "compares observed statistics against a learned baseline. Baselines adapt "
        "to weekly and monthly seasonality, so a Monday morning volume spike does "
        "not register as an anomaly. Thresholds are expressed as confidence levels "
        "rather than absolute bounds. "
    )
    (ROOT / "specs.html").write_text(
        page(
            "Specifications — Northwind",
            "Technical specifications.",
            nav + f"""
            <main>
            <h1>Technical specifications</h1>
            <h4>Monitoring engine</h4>
            <p>{long_section * 12}</p>
            <h4>Pricing comparison</h4>
            <p>See the table below for a full comparison.</p>
            <img src="/img/pricing-comparison-table.png" alt="pricing table">
            <img src="/img/spec-matrix.png">
            </main>""",
        ),
        encoding="utf-8",
    )

    # --- robots.txt: blocks GPTBot ----------------------------------------
    (ROOT / "robots.txt").write_text(
        "User-agent: GPTBot\nDisallow: /\n\n"
        "User-agent: *\nDisallow: /admin/\n",
        encoding="utf-8",
    )

    print(f"Fixture written to {ROOT}")
    print(f"{len(PLANTED)} defects planted:")
    for code, desc in sorted(PLANTED.items()):
        print(f"  {code}  {desc}")


if __name__ == "__main__":
    build()
