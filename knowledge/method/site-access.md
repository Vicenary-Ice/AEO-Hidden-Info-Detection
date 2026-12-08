# Site access comes first

Every other step assumes AI systems can fetch and read the company's pages. Often they can't, and no amount of new content fixes that. The `audit` command finds these problems; this page explains where they sit in the work.

## Why it goes first

An answer engine can only cite what its crawler received. Three things commonly break that:

- **The crawler is refused.** robots.txt disallows it (A-101), or robots.txt allows it and the CDN or firewall refuses it anyway (A-102). The second is invisible from the site's own settings and only shows when the same URL is fetched under each crawler's user-agent.
- **The text isn't in the HTML.** Content that appears only after JavaScript runs (A-201, A-202) is missing for crawlers that don't run it.
- **The facts are locked in a format.** Specifications in PDFs with no HTML version (A-301, A-302), or prices and comparisons inside images (A-303).

If any of these hit the pages the plan depends on (pricing, the facts page, comparisons), fix them before shipping new content. A new pricing page rendered by script is a page the crawler sees as empty.

## How it connects to the research and the plan

- The research command reads the company's own pages with a plain request, much like a retrieval crawler. If it finds no prices on the pricing page while a browser shows them, the audit will usually report A-201 on that URL.
- The plan's rule "put numbers in the page text" is the content-side version of A-201 and A-303.
- After a piece ships, the server-log check in [measurement-and-reruns.md](measurement-and-reruns.md) confirms that each assistant's crawler actually fetched it.

## By hand

Fetch a page with curl and an AI crawler's user-agent string (the list is in `aeoaudit/fetcher.py`) and search the response for a sentence you can see in the browser. If it's missing, the crawler doesn't see it either. Compare the status code with a browser-like user-agent: a 403 for the crawler and 200 for the browser is an edge block.
