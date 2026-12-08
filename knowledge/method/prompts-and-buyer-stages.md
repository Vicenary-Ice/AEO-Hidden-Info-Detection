# Prompts and buyer stages

## The four stages

| Stage | The buyer… | Example | Why it matters |
|---|---|---|---|
| **Problem** | has a problem and no product in mind | "How long should contract review take?" | Where answers form the buyer's idea of what "good" looks like. Companies are usually absent here |
| **Exploring** | is weighing kinds of solution | "Should we hire in-house counsel or outsource?" | Where a category wins or loses before any brand is compared |
| **Comparing** | wants a shortlist | "Best AI law firms for startups 2026" | The answers that name vendors. Best-of lists dominate the sources |
| **Checking** | is asking about a named company | "How much does Acme cost?" | Where wrong facts lose deals that were already won |

The builder assigns a stage from the wording:

- names the company: **Checking**, or **Comparing** if it's "company vs …"
- names a competitor, or asks for best, top, recommendations, a comparison, "which…", alternatives, or "switched from": **Comparing**. A bare category search typed into a search box ("ai law firms for startups") counts as shopping too
- weighs options (should I, do I need, in-house, outsource, DIY, instead of), asks about doing it with ChatGPT or Claude, or asks about safety or compliance: **Exploring**
- everything else: **Problem**

## Prompts that name the company

These are kept, flagged, and counted apart in every number. In one audit a firm was named in 98 answers, but 55 of them came from the 7 prompts that named it. The other 62 prompts told the real story. See [../case-studies/ai-native-law-firm.md](../case-studies/ai-native-law-firm.md).

They still matter: they are where the facts get tested. "How much does Acme cost?" is the prompt that shows whether answers quote this year's price or a figure from an old article.

## Tags: what each prompt feeds

Each prompt also gets tags for the plan pieces it can measure, so every piece has a baseline. A prompt about cost feeds the cost guide; a question about the company's price feeds the pricing page.

| Tag | Words that trigger it | Feeds |
|---|---|---|
| cost / pricing | cost, price, how much, cheap, free, fees, per month | cost guide, calculator / pricing page |
| speed | how long, how fast, turnaround, timeline | benchmark report |
| list | best, top, recommend, which, comparison | comparison page, directories |
| vs | company vs X | head-to-head pages |
| alt | alternatives (to the company) | alternatives page |
| options | should I, in-house, outsource, DIY | which-option guides |
| ai | ChatGPT, Claude, Gemini, AI tools | doing-it-with-AI guide |
| reviews | reviews, legit, worth it, anyone used | customer results page, review site |
| trust | safe, secure, privacy, licensed, compliant | trust page |
| quality | accurate, reliable, how good | quality page |
| proof | liable, guarantee, qualified, who checks | how-it-works page |
| situ | my, our, what if, can I | answer pages for situations |
| guide | how to, what is, checklist, mistakes | templates and guides |

## How many

30 is the default: enough for every stage and most tags to have three or more prompts, small enough to run by hand in one round. The original audit this method comes from used 69. Past about 70, rounds matter more than prompts (see [collecting-answers.md](collecting-answers.md)).

## Freeze it

Once the first round is collected, don't edit prompts. A changed prompt is a new prompt, and its old answers no longer compare. Add new prompts instead; their IDs come from their text, so they never collide.
