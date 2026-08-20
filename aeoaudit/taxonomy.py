"""The issue taxonomy.

Every detectable failure gets a stable code. Codes never change meaning — when a
check improves, it emits the same code with better evidence. This is what makes
findings comparable across sites and across time, which is the precondition for
ever learning which fixes actually work.

Naming: <SUBSYSTEM>-<NNN>.  A = machine access/visibility audit.
"""

from __future__ import annotations

from .models import Severity, Stage

ISSUES: dict[str, dict] = {
    # --- Bot access -------------------------------------------------------
    "A-101": {
        "title": "AI crawler blocked in robots.txt",
        "severity": Severity.BLOCKING,
        "stage": Stage.ACCESS,
        "why": "The crawler is instructed not to fetch this site. Content that is "
               "never fetched can never be cited.",
        "fix": "Remove or narrow the disallow rule for this user-agent in robots.txt.",
        "effort": "hours",
    },
    "A-102": {
        "title": "AI crawler blocked at the server or CDN",
        "severity": Severity.BLOCKING,
        "stage": Stage.ACCESS,
        "why": "robots.txt permits this crawler but the server refuses it anyway — "
               "usually a bot-protection rule the marketing team does not know exists.",
        "fix": "Allow-list this user-agent in the WAF/CDN bot rules (Cloudflare, "
               "Akamai, Fastly bot management).",
        "effort": "hours",
    },
    "A-103": {
        "title": "No robots.txt found",
        "severity": Severity.INFO,
        "stage": Stage.ACCESS,
        "why": "Not harmful by itself — crawling defaults to allowed — but it means "
               "crawler access is unmanaged.",
        "fix": "Publish an explicit robots.txt so AI crawler access is a decision "
               "rather than an accident.",
        "effort": "hours",
    },
    # --- Render diff ------------------------------------------------------
    "A-201": {
        "title": "Content only exists after JavaScript runs",
        "severity": Severity.BLOCKING,
        "stage": Stage.ACCESS,
        "why": "Most retrieval crawlers take the raw HTML response. Text injected "
               "client-side is invisible to them — the crawler sees an empty shell.",
        "fix": "Server-render or pre-render the main content so it is present in the "
               "initial HTML response.",
        "effort": "weeks",
    },
    "A-202": {
        "title": "Page returns almost no text without JavaScript",
        "severity": Severity.BLOCKING,
        "stage": Stage.ACCESS,
        "why": "The raw HTML carries essentially no readable content, so there is "
               "nothing for a retrieval system to index or quote.",
        "fix": "Ship meaningful server-rendered content in the initial response.",
        "effort": "weeks",
    },
    # --- Format traps -----------------------------------------------------
    "A-301": {
        "title": "Substantive content trapped in PDF",
        "severity": Severity.BLOCKING,
        "stage": Stage.ACCESS,
        "why": "PDFs are inconsistently parsed and rarely retrieved by AI systems. "
               "Expertise published only as PDF is effectively invisible.",
        "fix": "Publish an HTML equivalent of the document's substance; keep the PDF "
               "as a download, not as the only copy.",
        "effort": "weeks",
    },
    "A-302": {
        "title": "PDF library with no HTML equivalent",
        "severity": Severity.BLOCKING,
        "stage": Stage.ACCESS,
        "why": "A cluster of PDFs holding product or technical detail with no "
               "crawlable HTML version is the single most common cause of a "
               "well-resourced company being invisible to AI.",
        "fix": "Prioritise converting the highest-value documents to HTML pages, "
               "one page per topic, with headings.",
        "effort": "weeks",
    },
    "A-303": {
        "title": "Key information is embedded in an image",
        "severity": Severity.DEGRADING,
        "stage": Stage.ACCESS,
        "why": "Specs, pricing or comparisons presented only as an image carry no "
               "text for retrieval, and alt text is usually too thin to substitute.",
        "fix": "Reproduce the information as HTML text (a table or list) alongside "
               "the image.",
        "effort": "days",
    },
    # --- Chunkability -----------------------------------------------------
    "A-401": {
        "title": "Long page with no heading structure",
        "severity": Severity.DEGRADING,
        "stage": Stage.RETRIEVAL,
        "why": "Retrieval pulls passages, not pages. A long unstructured block "
               "rarely yields a clean, self-contained chunk worth citing.",
        "fix": "Break the page into headed sections that each answer one question.",
        "effort": "days",
    },
    "A-402": {
        "title": "Heading hierarchy is broken",
        "severity": Severity.DEGRADING,
        "stage": Stage.RETRIEVAL,
        "why": "Skipped or missing heading levels make section boundaries ambiguous, "
               "so chunks get split in the wrong places.",
        "fix": "Use one H1 and a contiguous H2/H3 hierarchy that reflects the "
               "document outline.",
        "effort": "hours",
    },
    "A-403": {
        "title": "Sections are too long to retrieve cleanly",
        "severity": Severity.DEGRADING,
        "stage": Stage.RETRIEVAL,
        "why": "Sections far longer than a typical retrieval window get truncated "
               "mid-argument, so the useful part may never reach the model.",
        "fix": "Split oversized sections and lead each with the answer, not the "
               "preamble.",
        "effort": "days",
    },
    "A-404": {
        "title": "No answer-shaped content on the page",
        "severity": Severity.DEGRADING,
        "stage": Stage.RETRIEVAL,
        "why": "Pages with no lists, tables, or question-style headings give the "
               "model nothing directly quotable, so it prefers a competitor's page "
               "that is easier to lift from.",
        "fix": "Add a comparison table, a specification list, or an FAQ block "
               "answering the questions buyers actually ask.",
        "effort": "days",
    },
    # --- Entity clarity ---------------------------------------------------
    "A-501": {
        "title": "No Organization structured data",
        "severity": Severity.DEGRADING,
        "stage": Stage.RETRIEVAL,
        "why": "Without explicit entity markup the model has to infer what the "
               "company is from prose, which is where smaller brands get confused "
               "with similarly named entities.",
        "fix": "Add Organization JSON-LD with name, url, sameAs and a description.",
        "effort": "hours",
    },
    "A-502": {
        "title": "Homepage never states plainly what the company does",
        "severity": Severity.DEGRADING,
        "stage": Stage.RETRIEVAL,
        "why": "If the crawlable text is all slogan and no category, the model has "
               "no sentence to learn the company's category from.",
        "fix": "Put one plain sentence in body text: what it is, who it is for, "
               "what category it competes in.",
        "effort": "hours",
    },
    "A-503": {
        "title": "Missing or empty page title",
        "severity": Severity.DEGRADING,
        "stage": Stage.RETRIEVAL,
        "why": "The title is the strongest short signal of what a page is about for "
               "both search indexes and retrieval ranking.",
        "fix": "Give every page a specific, descriptive title.",
        "effort": "hours",
    },
    "A-504": {
        "title": "Missing meta description",
        "severity": Severity.INFO,
        "stage": Stage.RETRIEVAL,
        "why": "A weak secondary signal, but a cheap one to get right.",
        "fix": "Write a one-sentence description of the page's actual answer.",
        "effort": "hours",
    },
    # --- Crawl health -----------------------------------------------------
    "A-601": {
        "title": "Page could not be fetched",
        "severity": Severity.BLOCKING,
        "stage": Stage.ACCESS,
        "why": "A page that errors for an ordinary request errors for a crawler too.",
        "fix": "Investigate the status code and restore the page.",
        "effort": "hours",
    },
    "A-602": {
        "title": "No sitemap.xml found",
        "severity": Severity.INFO,
        "stage": Stage.ACCESS,
        "why": "Discovery relies entirely on internal linking, so deep pages may "
               "never be found.",
        "fix": "Publish a sitemap and reference it from robots.txt.",
        "effort": "hours",
    },
}


def issue(code: str) -> dict:
    try:
        return ISSUES[code]
    except KeyError as exc:  # pragma: no cover - guards typos at author time
        raise KeyError(f"Unknown issue code {code!r}. Add it to taxonomy.ISSUES.") from exc
