# Reading the results

What the web tool's Analysis step computes, how to read each number, and what it can't tell you.

## Named, on prompts that don't name you

The headline. Share of answers to unbranded prompts that name the company, beside the same figure for each competitor. It is the closest thing to "how often does AI put us in front of a buyer who hasn't heard of us".

Read it by stage. A company named in 46% of comparing answers and 0% of problem answers has a different plan from one named a little everywhere.

## Named, on prompts that do

Usually high, and not worth celebrating. Its use is as a control: if it is low, the assistants don't know the company well enough to describe it, and the facts work comes first.

## A competitor named and you not

The count of unbranded answers that name at least one competitor and not the company. These are the answers to win, and their prompts are the targets for the comparison work.

## Where the links point

Every link in every answer is filed into a group: your site, competitors' sites, directories and reviews, press, forums, video, authorities, marketplaces, company profiles, other. Two views:

- **In answers that name you.** The share pointing to your own site is the key number. In the original audit it was 16%, against 39% and 44% for the two leading rivals' own sites. When your own site isn't the source, the assistant describes you using someone else's words.
- **In all answers.** Which kinds of source decide this market. If forums carry a third of the links, a forum plan is worth more than another blog post.

These are counted per answer: every link in an answer that names you, not only the link beside the sentence about you. Sentence-level tracing is more exact and much slower; the original audit did it for three assistants and found the same pattern.

## Most-used sites and pages

The pages that win. Open the top ten before writing anything. Note their type (best-of list, head-to-head, alternatives, pricing, reviews, thread, video), how they're dated, whether they have tables, and who wrote them. In the original audit, 15 of the 50 most-used pages were best-of lists, and two competitors wrote 11 of those.

## Gaps

Unbranded prompts where the company is never named, with who was named instead and the most-cited page. Each gap is a candidate piece. Gaps with no one named at all are the cheapest to win.

## Figures quoted about you

Prices and times found in sentences that name the company. More than one figure for the same thing means answers disagree. With `research.json` loaded, the plan also compares these with the figures on the company's own pages: a quoted price the site never states came from somewhere else, usually an old article or a competitor's page.

## Searches the assistants ran

When logged: the share including the year (title pages with it) and the share about price (publish prices). The top searches are page titles waiting to be written.

## How stable the sources are

The share of sites an assistant cited for a prompt that came back in every round. Low stability means single counts mislead; judge pages on repeated reruns.

## What it cannot tell you

- **Why** a source was chosen. Association is visible; cause needs a test. See [measurement-and-reruns.md](measurement-and-reruns.md).
- **Recommendation strength.** "Acme is one option" and "start with Acme" both count as named. Read the answers for the prompts that matter.
- **Answers about someone else with the same name.** Names are matched as whole words; check the answers when `research.md` reports a name collision.
