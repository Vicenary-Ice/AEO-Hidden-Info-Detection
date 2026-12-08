# aeo-audit

Checks whether AI systems can read a website, collects what buyers ask about a company, runs those questions through AI assistants, and turns the answers into a content plan.

## Install

```bash
pip install -r requirements.txt
playwright install chromium      # not needed if you use --firecrawl
```

## API keys (all optional)

| Variable | Used for |
|---|---|
| `FIRECRAWL_API_KEY` | `audit --firecrawl`, `research --firecrawl` |
| `OPENAI_API_KEY` | `answers`: ChatGPT |
| `ANTHROPIC_API_KEY` | `answers`: Claude |
| `GEMINI_API_KEY` or `GOOGLE_API_KEY` | `answers`: Gemini |
| `PERPLEXITY_API_KEY` | `answers`: Perplexity |

Model names can be overridden with `AEO_OPENAI_MODEL`, `AEO_ANTHROPIC_MODEL`, `AEO_GEMINI_MODEL`, `AEO_PERPLEXITY_MODEL`.

## `audit`: what AI crawlers can read

```bash
python -m aeoaudit.cli audit example.com
python -m aeoaudit.cli audit example.com --firecrawl -n 100 --workers 5
python -m aeoaudit.cli selftest --firecrawl      # check the Firecrawl key first
```

- Fetches every page twice, once as an AI crawler with no JavaScript and once in a real browser, and quotes the text only the browser sees.
- Requests the site as GPTBot, OAI-SearchBot, ChatGPT-User, ClaudeBot, Claude-User, PerplexityBot, Google-Extended, Bingbot and CCBot to find blocks in robots.txt and blocks by the server or CDN.
- Finds PDFs with no HTML version and specs, pricing or comparisons embedded in images.
- Checks heading structure, section length, quotable formats, Organization schema, titles, meta descriptions and the sitemap.
- With `--firecrawl`: maps every URL on the site, reads PDF contents and counts their words, and can use `--proxy stealth` on bot-protected sites.
- Writes an HTML report and a JSON file to `reports/`. Each finding has a code, severity, funnel stage, evidence, fix, confidence and effort.
- `python verify.py reports/<site>.json` re-fetches the pages independently and confirms the JavaScript-only findings.

| Code | Detects | Severity |
|---|---|---|
| A-101 | AI crawler disallowed in robots.txt | blocking |
| A-102 | AI crawler refused by the server or CDN although robots.txt allows it | blocking |
| A-103 | No robots.txt | note |
| A-201 | Content only exists after JavaScript runs | blocking |
| A-202 | Page returns almost no text without JavaScript | blocking |
| A-301 | Substantive content in a single PDF | blocking |
| A-302 | PDF library with no HTML equivalent | blocking |
| A-303 | Specs, pricing or comparisons embedded in an image | degrading |
| A-401 | Long page with no heading structure | degrading |
| A-402 | Broken heading hierarchy | degrading |
| A-403 | Sections too long to retrieve cleanly | degrading |
| A-404 | No table, list or question-style heading | degrading |
| A-501 | No Organization structured data | degrading |
| A-502 | Homepage never states what the company does | degrading |
| A-503 | Missing or empty page title | degrading |
| A-504 | Missing meta description | note |
| A-601 | Page could not be fetched | blocking |
| A-602 | No sitemap.xml | note |

Options: `-n` pages (default 25), `--workers`, `--delay`, `--no-render`, `--max-map`, `--max-pdfs`, `--no-pdfs`, `--json-only`, `--no-cache`, `-o` output directory.

## `research`: what buyers ask, collected live

```bash
python -m aeoaudit.cli research acme.com \
    --competitor "Rival One=rivalone.com" --competitor "Rival Two=rivaltwo.com" \
    --category "AI law firm" --job "contract review" --buyer startup
python -m aeoaudit.cli research acme.com --firecrawl ...
```

Collects, with no API key:

- The company's site: homepage plus pricing, FAQ, about, security, comparison and customer pages.
- Each competitor's site: the same kinds of page.
- Google, Bing and DuckDuckGo autocomplete for the category, the job, the company and each competitor.
- Reddit search results and the comments of the top threads.
- Hacker News stories (software, developer tools, security, finance, other) and Stack Overflow questions (developer tools).
- Google News: which outlets cover the company and each competitor.
- Wikipedia: other things that share the company's name.

With `--firecrawl`, also:

- Searches the industry's directories, review sites, press and forums, and records whether the company is listed on each.
- Reads the top results and the pages that rank for `best <category>`.

From what it collects, it:

- Detects the industry and the category from the site when they are not given.
- Extracts the prices, times, customer counts and founding year the company states on its own pages.
- Suggests competitors from `<company> vs` autocomplete results.
- Builds a prompt set (default 30) across four buyer stages: problem, exploring, comparing, checking. Every prompt lists the pages it came from. Prompts that name the company are flagged.

Writes to `reports/<site>-research/`: `research.json`, `prompts.json`, `prompts.csv`, `research.md`.

Options: `--name`, `--industry`, `--category`, `--job`, `--buyer`, `--roles`, `--region`, `--alias`, `--topic`, `--competitor`, `--prompts`, `--pages`, `--depth light|normal|deep`, `--market`, `--language`, `--no-suggest`, `--no-reddit`, `--no-hn`, `--no-news`, `--no-cache`, `-o`.

Requests are paced per host, cached for 12 hours in `.aeocache/research/`, and obey robots.txt for web pages.

## `answers`: run the prompts through AI assistants

```bash
python -m aeoaudit.cli answers reports/acme-com-research/prompts.json --rounds 3
python -m aeoaudit.cli answers .../prompts.json --engines Claude,Perplexity --limit 5
```

- Runs every prompt with web search on through ChatGPT, Claude, Gemini and Perplexity, for each one whose API key is set.
- Records the answer and the URLs it cited, plus the searches the model ran (ChatGPT, Claude, Gemini).
- Writes `answers.json`.
- Writes `paste-pack.md` for assistants without a key: every prompt with a link to run it by hand in the app.

## Web tool: analysis and content plan

Open `web/index.html` in a browser. It needs no server and keeps its data in the browser.

- **Imports** `research.json`, `prompts.json` and `answers.json` from the commands above. Also accepts answers pasted one at a time, or in bulk as JSON or CSV.
- **Collects research by hand:** a bookmarklet captures the questions, headings, related searches and passages on any page you open. Also imports Search Console and keyword CSVs, saved HTML and pasted notes, and builds the prompt set from them the same way `research` does.
- **Edits prompts:** change, add, delete, restage.
- **Guides a manual run:** one prompt at a time, with a copy button and a link that opens ChatGPT, Claude or Perplexity with the prompt filled in.
- **Analysis:**
  - share of answers that name the company and each competitor, on prompts that do not name the company
  - the same by buyer stage and by assistant
  - answers that name a competitor and not the company
  - where cited links point: the company's site, competitors, directories and reviews, press, forums, video, authorities, marketplaces, profiles
  - most-cited sites and pages, with page type
  - prompts where the company is never named, and who is named instead
  - prices and times quoted about the company
  - the searches the assistants ran, with the share that include a year or ask about price
  - how many cited sites recur across rounds
- **Content plan:** up to 23 pieces in five workstreams (comparison pages, price and cost, buyer problem guides, facts about the company, off-site), each with what, why, how and a baseline from the run. Also rules for every piece, decisions to make first, three phases, and a measurement plan. With `research.json` loaded, the plan also names the directories the company is missing from, the outlets that cover it, prices quoted in answers that its site does not state, and name collisions.
- **Exports:** copies the plan as Markdown and the whole audit as JSON. A saved audit JSON can be reopened.

## Industry profiles

`aeoaudit/research/industries.json` holds 14 profiles: legal, SaaS, developer tools, consumer products, healthcare, finance, local services, travel, real estate, education, agencies, restaurants, cybersecurity, other. Each lists the directories, review sites, press, forums and authorities for that industry. `research` searches them, the web tool sorts cited links by them, and the plan uses each profile's review site, proof page, trust questions and compliance note.

## Knowledge base

`knowledge/` documents the method: [method](knowledge/method/README.md), [playbooks](knowledge/playbooks/README.md), [industry source guides](knowledge/industries/README.md), a [case study](knowledge/case-studies/README.md) and [templates](knowledge/templates/README.md).

## Tests

```bash
python tests/make_fixture.py                  # build a site with 15 planted defects
python tests/validate.py                      # audit, local browser
python tests/validate_firecrawl.py            # audit, against a mock Firecrawl API
python tests/validate_research.py             # research, answers and the web tool, against mocks
python scripts/sync_web_profiles.py --check   # web tool profiles match industries.json
python scripts/gen_industry_docs.py --check   # knowledge/industries is current
```
