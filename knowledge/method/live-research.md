# Live research

The prompt set is the measuring instrument: every number after it is taken with it. If the prompts are phrased the way the company talks rather than the way buyers ask, the audit measures the wrong market precisely. So the prompts are built from what buyers type and ask, collected live, and each prompt keeps the pages it came from.

## What `aeoaudit research` collects

| Source | What it gives | Why it matters |
|---|---|---|
| The company's own site | Questions in its FAQ and headings, prices, times, counts, founding year | The facts to check answers against, and the questions the company already answers |
| Competitors' sites | Their FAQ and pricing questions | The questions their buyers bring, which yours share |
| Google, Bing and DuckDuckGo autocomplete | What people type, seeded from the category, the job, the company and each competitor, then expanded with question words | Real phrasing and real demand. "Company vs" completions also reveal competitors nobody listed |
| Reddit search and top threads | Thread titles, questions in posts and comments, buyer passages | How buyers describe the problem before they know the category, and what they complain about |
| Hacker News, Stack Overflow | Questions and launches (software and developer tools) | Technical buyers' wording |
| Google News | Which outlets cover the company and each competitor | The press the plan's outreach targets, and old articles that keep stale figures alive |
| Wikipedia | Other things with the same name | Answers about a town, an athlete or another company that happen to share the name |
| Industry sources, with Firecrawl | Directory, review, press and forum pages for the industry, searched by site; the pages ranking for "best X" | Whether the company is listed where answers look, and the questions those pages answer |

The industry sources differ by industry (see [../industries/](../industries/README.md)). Without a Firecrawl key they become links in `research.md` to check by hand.

Collectors are deliberately slow (one request per host per second or two), cached for 12 hours, and obey robots.txt for ordinary pages. Autocomplete endpoints are unofficial; the run continues if one fails, and `research.md` lists failures.

## From research to prompts

1. **Extract.** Every question, every heading that reads as a question or a request ("looking for…", "best…"), and every search suggestion.
2. **Clean.** Strip numbering, "Ask HN:", subreddit suffixes; drop navigation text ("Sign in", "Images") and anything under three words (two for searches).
3. **Keep it on topic.** A question from a forum, a review site or a company page must contain a topic word: the category, the job, a company name, an industry keyword, or a word passed with `--topic`. Search suggestions skip this filter because the search engine already tied them to the seed. What fails is kept in `off_topic` so you can rescue anything useful.
4. **Merge.** Questions with at least 60% of their words in common become one, and remember every source. A question asked on four sites scores higher than one asked once.
5. **Score.** By source kind (search engines and Search Console highest, then keyword lists, forums, review sites, company pages) and, for autocomplete, by rank in the suggestion list.
6. **Sort into stages and tag.** See [prompts-and-buyer-stages.md](prompts-and-buyer-stages.md).
7. **Pick.** By stage quota (problem 25%, exploring 20%, comparing 30%, checking 25%), highest score first, then fill from the rest.

The web tool runs the same algorithm, so research captured by hand and research from the command produce the same prompts. `tests/validate_research.py` checks that they agree.

## Running it

```bash
python -m aeoaudit.cli research acme.com \
  --competitor "Rival One=rivalone.com" --competitor "Rival Two=rivaltwo.com" \
  --category "AI law firm" --job "contract review" --buyer startup

# add the industry's directories and review sites
export FIRECRAWL_API_KEY=fc-...
python -m aeoaudit.cli research acme.com --firecrawl ...
```

Outputs land in `reports/<site>-research/`: `research.json` (upload to the web tool), `prompts.json` (for `answers`), `prompts.csv`, and `research.md`, a summary worth reading before anything else.

## By hand, in a browser

The web tool's Research step has a capture bookmarklet. Open a Google results page, a Reddit thread, a G2 category page or a competitor's FAQ, press the bookmark, and paste what it copies. It extracts the same things the command does: questions, headings, related searches, passages. Search Console's Queries export and keyword-tool CSVs upload directly.

## What research can't see

- What people type into the assistants themselves. No one publishes that. Search and forum phrasing is the closest public proxy.
- Questions for a company too new to have autocomplete. The checking stage may come back empty; add those prompts by hand and mark them as yours.
- Anything behind a login, or on sites whose robots.txt refuses the research user-agent.
