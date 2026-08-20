# aeo-audit — machine-visibility auditor

Finds out what AI systems can actually see on a website, and why they can't cite it.

This is Subsystem A of the causal diagnosis engine. It exists because of a
documented failure in the AI-visibility market: a global B2B company ran two paid
visibility tools side by side for six months, measured their invisibility
precisely, and could not identify a single fixable cause. The cause turned out to
be 73 product PDFs holding eight years of technical expertise that AI systems
could not read. The tools measured the symptom correctly; neither was built to
find the cause.

Existing tools answer *are we cited*. This answers *why not, and what to fix first*.

## Install

```bash
pip install -r requirements.txt
playwright install chromium      # only if you are not using Firecrawl
```

## Use

```bash
export FIRECRAWL_API_KEY=fc-...

python -m aeoaudit.cli selftest --firecrawl          # verify key + endpoints first
python -m aeoaudit.cli example.com --firecrawl       # audit 25 pages
python -m aeoaudit.cli example.com --firecrawl -n 100 --workers 5
python -m aeoaudit.cli example.com --firecrawl --proxy stealth   # bot-protected sites
python -m aeoaudit.cli example.com                   # local Chromium instead
```

Writes two files per run: a self-contained HTML report for humans, and JSON for
the data layer. Run `selftest` before the first real audit — it confirms the key
and the response shape for one credit instead of failing halfway through a
hundred-page crawl.

### Firecrawl, and the one thing that must not change

Firecrawl **always executes JavaScript, including in `rawHtml`.** So it is a valid
*rendered* eye and an invalid *naive* eye. If both eyes were routed through it,
every render diff would come back empty and the tool would report "no issues" on
precisely the sites that are most broken. The naive eye is therefore always a
direct request from your own machine, and `tests/validate_firecrawl.py` asserts
that A-201 and A-202 still fire through the Firecrawl path as a tripwire against
someone "simplifying" this later.

The same applies to crawler-block probing (A-102): it has to originate from your
IP with a specific crawler user-agent, so it never goes through Firecrawl.

What Firecrawl genuinely adds:

| | Local only | With Firecrawl |
|---|---|---|
| Rendered eye | local Chromium | real browser behind rotating proxies |
| Bot-protected sites | often blocked | `--proxy stealth` |
| Discovery | link crawl from the root | `/map`: the site's entire URL inventory |
| PDF evidence | filename inference (conf. 0.8) | measured text (conf. 0.95) |
| Speed | sequential | `--workers 5` |

Discovery is the difference that changes findings rather than convenience. On the
test fixture, link-crawling finds one 8-document library; `/map` also finds a
10-document archive linked from nowhere the crawler reaches. And because Firecrawl
reads the PDFs, the finding stops being *"these filenames look substantive"* and
becomes *"these 18 documents hold 15,247 words that AI systems cannot read."*

### Credits

Roughly `pages + 1 map call + PDFs read` per run. Responses are cached in
`.aeocache/` by default, so re-running against the same site during development is
nearly free. Tune with `--max-pdfs`, `--no-pdfs`, `--max-map`, or `--no-cache`.

## How it works

**The two-eyed fetch** is the core primitive. Every page is fetched twice: once
as a plain HTTP request with an AI-crawler user-agent and no JavaScript (what a
retrieval crawler actually receives), and once in a real browser (what a person
sees). Text present in the second and absent from the first is invisible to AI
systems, and the report quotes it back verbatim. That evidence is the thing no
dashboard gives you.

**Findings are stamped with a citation-funnel stage**, because a fix aimed at the
wrong stage is wasted spend:

| Stage | Question | Covered here |
|---|---|---|
| 0 Existence | Does the answer exist anywhere? | — |
| 1 Access | Can AI systems fetch and parse it? | ✅ |
| 2 Retrieval | Does it surface for the model's own queries? | partially |
| 3 Selection | Retrieved, but was it chosen? | — |
| 4 Representation | Cited, but described accurately? | — |
| 5 Ranking | Mentioned, but recommended? | — |

A company whose site is perfectly crawlable but absent from the retrieval pool has
a Stage 2 problem that no amount of schema markup will solve. A company in the
73-PDF situation has a Stage 1 problem that no amount of content rewriting will
solve. Same symptom, opposite prescriptions.

## Checks

| Code | Detects | Severity |
|---|---|---|
| A-101 | AI crawler disallowed in robots.txt | blocking |
| A-102 | AI crawler refused by the server/CDN despite robots.txt allowing it | blocking |
| A-103 | No robots.txt — crawler access unmanaged | note |
| A-201 | Content only exists after JavaScript runs | blocking |
| A-202 | Page returns almost no text without JavaScript | blocking |
| A-301 | Substantive content trapped in a single PDF | blocking |
| A-302 | PDF library with no HTML equivalent | blocking |
| A-303 | Specs/pricing/comparison embedded in an image | degrading |
| A-401 | Long page with no heading structure | degrading |
| A-402 | Broken heading hierarchy | degrading |
| A-403 | Sections too long to retrieve cleanly | degrading |
| A-404 | No table, list, or question-style heading — nothing quotable | degrading |
| A-501 | No Organization structured data | degrading |
| A-502 | Homepage never states plainly what the company does | degrading |
| A-503 | Missing or empty page title | degrading |
| A-504 | Missing meta description | note |
| A-601 | Page could not be fetched | blocking |
| A-602 | No sitemap.xml | note |

A-102 is the one nobody else reports: robots.txt says the crawler is welcome and
the edge refuses it anyway. It is detected empirically, by fetching the same URL
under each crawler identity and comparing against a control.

## Validation

```bash
python tests/make_fixture.py         # build a site with 15 planted defects
python tests/validate.py             # local path: all 15 found, nothing invented
python tests/validate_firecrawl.py   # Firecrawl path, against a mock API
```

The Firecrawl test runs against `tests/mock_firecrawl.py`, a local server
implementing the documented API contract. That means the integration stays tested
in CI without spending credits — and the mock renders JavaScript exactly as the
real service does, so the tripwire assertions are meaningful.

The harness reports misses and unplanted findings separately, because they are not
equally bad. A miss costs a customer's trust once they find the issue elsewhere.
A false positive costs the room the moment a competent engineer checks one.

Current status: **15/15 planted defects detected on both backends, 0 false
positives.** The Firecrawl path additionally finds a second document library that
link-crawling cannot reach.

## Layout

```
aeoaudit/
  models.py      Finding / PageSnapshot / AuditResult — the stable schema
  taxonomy.py    Every issue code, its funnel stage, why it blocks, how to fix
  fetcher.py     The two eyes, plus per-crawler probing
  extract.py     Content extraction shared by both eyes
  checks/        One module per detection family
  firecrawl.py   REST client: /map, /scrape, PDF reading, caching, retries
  crawl.py       Orchestration
  report.py      HTML artifact + terminal summary
  cli.py         Entrypoint
```

The schema in `models.py` is deliberately stable. Every audit ever run should be
replayable and comparable, because the eventual asset is not the checks — anyone
can copy a checklist — it is the accumulated record of *fix type × industry ×
engine → measured lift*.

## What this does not do yet

- **Server-log ingestion.** Everything here is still inference, Firecrawl included.
  Logs are proof: *GPTBot has fetched this page zero times in 90 days*. Build this
  next; it is also the first checkpoint of the verification loop.
- **Subsystem B, the retrieval simulator.** Harvest the fan-out queries engines
  generate internally, then measure whether the client's content is reachable
  from *those* queries rather than from the user's phrasing.
- **Subsystem C, citation forensics.** Head-to-head against the page that won,
  with anchor-vs-beatable classification.
- **Subsystem D, misrepresentation tracing.** Which cited source carries the stale
  claim.
- **The verification loop.** Fix → recrawl → retrieval entry → citation, each gated
  by a significance test so only real movement gets claimed.
