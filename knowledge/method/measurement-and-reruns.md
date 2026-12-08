# Measurement and reruns

Two questions after a piece ships: did the assistants read it, and did it change their answers. Server logs answer the first within days. A staggered release answers the second.

## Server logs

Each AI company names its crawlers in the request's user-agent. Two kinds matter:

| Company | Search crawler (builds the index) | Fetch during a live answer |
|---|---|---|
| OpenAI | OAI-SearchBot | ChatGPT-User |
| Anthropic | Claude-SearchBot | Claude-User |
| Perplexity | PerplexityBot | Perplexity-User |
| Google | Googlebot | Not separable: Gemini draws on Google's index |

Check these names against each company's crawler documentation; they change. Training crawlers (GPTBot, ClaudeBot, Google-Extended) are a separate question with a different trade-off.

Use the logs four ways:

1. **Weekly count per new page,** by each crawler and fetcher.
2. **Start the clock at the first search-crawler visit,** not the publish date.
3. **Read against cited.** A page fetched often and never cited needs rework. In the original audit, one service page was read 11 times and cited in no answer: it held no figure a model could quote.
4. **Clicks:** visits referred from the AI apps, by landing page.

This needs raw request logs from the host or CDN. Analytics tags miss these visitors because fetchers don't run scripts. Verify visitors against each company's published IP ranges; user-agents can be faked. The `audit` command's A-102 check is the same idea run in reverse: it pretends to be each crawler to see if the edge lets it in.

## Staggered release

Ship pieces a week apart. For each piece, compare the change on the prompts it targets with the change on prompts no shipped piece targets (the controls) over the same weeks.

1. Rerun every prompt weekly, on every assistant, with the same rounds.
2. Run two baseline weeks before anything ships. They show how far the numbers move on their own.
3. Count a piece as working when its prompts move more than the largest swing on the controls, two weeks running.
4. Track competitors on the same prompts. If they move the same way, the cause was a model or index change.

Each rerun records, per prompt: whether the company is named, whether its site is cited, whether the new page itself is cited, and whether the price, the key figure and the proof wording are stated correctly.

## Limits

- **Small samples.** 4 assistants × 3 rounds is 12 answers per prompt per week. Only clear shifts show. Give the pieces that matter more rounds.
- **Already named.** Where the company is already named on a piece's prompts, judge it on the share of links pointing to the company's own site and on whether one figure replaced several.
- **Off-site pieces** can't be staggered cleanly. Judge them by whether the outside page changed and whether answers citing it changed.

Log every rerun in [../templates/rerun-log.csv](../templates/rerun-log.csv) with what shipped that week.
