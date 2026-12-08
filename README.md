# aeo-audit

An end-to-end Answer Engine Optimization (AEO) toolkit. AEO is the work of getting a company named and cited when buyers ask ChatGPT, Claude, Gemini or Perplexity a question, the way SEO is the work of ranking in search results.

It covers both halves of the problem:

- **What AI agents can see on your website.** It crawls the site the way AI crawlers do, finds the content they cannot read, and gives the cause and the fix for each problem.
- **What AI assistants say when buyers ask.** It reads your online footprint and what people in your industry are asking, builds realistic buyer prompts from that live data, runs them through the models with web search on, and records who gets named and which pages get cited. The results become a plan for what to fix and publish, on your site and off it.

## Pipeline

```
1. audit      crawl the site as an AI crawler         ->  what agents cannot read, and the fix
2. research   live footprint + industry questions     ->  raw buyer questions, company facts
3. prompts    clean, dedupe, score, classify          ->  buyer prompts, each traced to its sources
4. answers    prompts through 4 models, search on     ->  answers, cited URLs, model search queries
5. web tool   citation analysis                       ->  content plan with a baseline per piece
```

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

## 1. Agent visibility audit: `audit`

```bash
python -m aeoaudit.cli audit example.com
python -m aeoaudit.cli audit example.com --firecrawl -n 100 --workers 5
python -m aeoaudit.cli selftest --firecrawl      # check the Firecrawl key first
```

Every page is fetched twice. The first fetch is a plain HTTP request with an AI crawler's user-agent and no JavaScript, which is what a retrieval crawler receives. The second is a full browser render, which is what a person sees. Text that is in the second and missing from the first is invisible to AI systems, and the report quotes it.

The audit also requests the site under nine crawler identities (GPTBot, OAI-SearchBot, ChatGPT-User, ClaudeBot, Claude-User, PerplexityBot, Google-Extended, Bingbot, CCBot) and compares each response with a normal browser request. That catches crawlers disallowed in robots.txt, and crawlers refused by the server or CDN while robots.txt says they are welcome.

It then checks for facts locked in formats models cannot use (PDFs with no HTML version; specs, pricing or comparisons inside images), page structure that retrieves badly (no headings, broken hierarchy, overlong sections, nothing quotable), and missing identity signals (Organization schema, titles, meta descriptions, sitemap).

- With `--firecrawl`: maps every URL on the site instead of following links from the homepage, reads PDF contents and counts their words, and can use `--proxy stealth` on bot-protected sites.
- Writes an HTML report and a JSON file to `reports/`. Each finding has a stable code, a severity, the citation-funnel stage it breaks, the evidence, the fix, a confidence and an effort estimate.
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

## 2. Live research: `research`

```bash
python -m aeoaudit.cli research acme.com \
    --competitor "Rival One=rivalone.com" --competitor "Rival Two=rivaltwo.com" \
    --category "AI law firm" --job "contract review" --buyer startup
python -m aeoaudit.cli research acme.com --firecrawl ...
```

Collects two kinds of live data about the company.

**Online footprint**

- The company's site: homepage plus pricing, FAQ, about, security, comparison and customer pages.
- Each competitor's site: the same kinds of page.
- Google News: which outlets cover the company and each competitor.
- Wikipedia: other entities that share the company's name, which models can confuse it with.
- With `--firecrawl`: a site-restricted search of the industry's directories, review sites, press and forums, recording whether the company is listed on each. It also reads the top results and the pages that rank for `best <category>`.

**What buyers are asking**

- Google, Bing and DuckDuckGo autocomplete, seeded with the category, the job, the company and each competitor, and expanded with question words (`--depth` controls how far).
- Reddit search results and the comments of the top threads.
- Hacker News stories (software, developer tools, security, finance, other) and Stack Overflow questions (developer tools).
- The questions on the company's and competitors' own FAQ and pricing pages.

Which sources are searched depends on the industry (see [Industry profiles](#industry-profiles)). The industry and the category are detected from the site's own text when they are not given.

It also extracts the facts the company states about itself (prices, times, customer counts, founding year), as the reference for checking what the models say, and suggests competitors from `<company> vs` autocomplete results.

Writes to `reports/<site>-research/`: `research.json`, `prompts.json`, `prompts.csv`, `research.md`.

Options: `--name`, `--industry`, `--category`, `--job`, `--buyer`, `--roles`, `--region`, `--alias`, `--topic`, `--competitor`, `--prompts`, `--pages`, `--depth light|normal|deep`, `--market`, `--language`, `--no-suggest`, `--no-reddit`, `--no-hn`, `--no-news`, `--no-cache`, `-o`.

Requests are paced per host, cached for 12 hours in `.aeocache/research/`, and obey robots.txt for web pages.

## 3. Prompt generation

Prompts are built from the collected data, not from templates. `research` does this automatically, and the web tool runs the same algorithm on research captured by hand.

1. **Extract** every question, question-style heading and search suggestion.
2. **Clean** them, and drop questions from pages and forums that contain no category, job, company or industry term. Search suggestions are kept because the search engine already tied them to the seed.
3. **Merge** near-duplicates across sources (Jaccard similarity of 0.6 or more on stemmed tokens).
4. **Score** each one by source type and by how many independent sources ask it. Autocomplete suggestions are also weighted by their rank.
5. **Classify** each into a buyer stage (problem, exploring, comparing, checking) and tag it with the content it maps to: cost, pricing, comparison, alternatives, reviews, trust, quality and so on.
6. **Select** by stage quota (25% problem, 20% exploring, 30% comparing, 25% checking; default 30 prompts) so the set covers the whole buying journey.

Every prompt keeps the list of pages it came from. Prompts that name the company are flagged, so visibility on prompts that do not name it can be scored separately.

## 4. Model runs: `answers`

```bash
python -m aeoaudit.cli answers reports/acme-com-research/prompts.json --rounds 3
python -m aeoaudit.cli answers .../prompts.json --engines Claude,Perplexity --limit 5
```

Sends every prompt to each model whose API key is set, with live web search enabled:

| Assistant | API call |
|---|---|
| ChatGPT | OpenAI Responses API with the `web_search` tool |
| Claude | Anthropic Messages API with the web search tool |
| Gemini | `generateContent` with Google Search grounding |
| Perplexity | Sonar chat completions |

- Records the answer text and the URLs the model cited, plus the search queries the model issued (ChatGPT, Claude, Gemini).
- `--rounds` repeats every prompt, because the same prompt cites different sources on different runs.
- Writes `answers.json`.
- Writes `paste-pack.md` for assistants without a key: every prompt with a link to run it by hand in the app.

## 5. Citation analysis and content plan: web tool

Open `web/index.html` in a browser. It needs no server and keeps its data in the browser.

It loads the research and the answers, extracts every cited URL, and classifies each one by source type: the company's site, competitors, directories and reviews, press, forums, video, authorities, marketplaces, company profiles, other.

**Analysis**

- Share of answers that name the company and each competitor, on prompts that do not name the company.
- The same by buyer stage and by assistant.
- Answers that name a competitor and not the company.
- Where cited links point, by source type, in answers about the company and in all answers.
- Most-cited sites and pages, with page type (best-of list, head-to-head, alternatives, pricing, reviews, thread, video).
- Prompts where the company is never named, who is named instead, and the page cited most.
- Prices and times the models quote about the company.
- The searches the models ran, with the share that include a year or ask about price.
- How many cited sites recur across rounds.

**Content plan**

- Up to 23 pieces in five workstreams: comparison pages, price and cost, buyer problem guides, facts about the company, off-site (directories, profiles, reviews, press, forums).
- Each piece states what to build, why (the numbers from the run), how, and its baseline: how often the company is named now on the prompts the piece targets.
- With `research.json` loaded, the plan also names the directories the company is missing from, the outlets that cover it, prices quoted in answers that its own site does not state, and name collisions.
- Also: rules for every piece, decisions to make first, three phases, and a measurement method (rerun the same prompts after each change and compare with prompts no change targeted).

**Also in the web tool**

- Collecting research by hand: a bookmarklet captures the questions, headings, related searches and passages on any page you open. It also imports Search Console and keyword CSVs, saved HTML and pasted notes.
- Editing prompts: change, add, delete, restage.
- A guided manual run: one prompt at a time, with a copy button and a link that opens ChatGPT, Claude or Perplexity with the prompt filled in. Answers can be pasted one at a time, or imported in bulk as JSON or CSV.
- Exports: copies the plan as Markdown and the whole audit as JSON. A saved audit JSON can be reopened.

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
