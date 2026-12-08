# Collecting answers

## Two ways in

**APIs, with `aeoaudit answers`.** Set any of `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY` (or `GOOGLE_API_KEY`), `PERPLEXITY_API_KEY`. Each engine runs with web search on and returns the answer, the URLs it cited and, where the API exposes them, the searches it ran. Engines without a key get a paste pack.

```bash
python -m aeoaudit.cli answers reports/acme-com-research/prompts.json --rounds 3
python -m aeoaudit.cli answers .../prompts.json --engines Claude,Perplexity --limit 5   # cheap first test
```

Override model names with `AEO_OPENAI_MODEL`, `AEO_ANTHROPIC_MODEL`, `AEO_GEMINI_MODEL`, `AEO_PERPLEXITY_MODEL`. Model names change often; check each provider's current list.

**Consumer apps, by hand.** `paste-pack.md` lists every prompt with a link that opens the app with it filled in where the app supports that (ChatGPT, Claude and Perplexity do; Gemini doesn't). The web tool's Run step walks through one answer at a time.

## API answers are not app answers

What a buyer sees in the ChatGPT app is not exactly what the API returns: the app may use memory, location and a different search setup. API answers are labelled `via: "api"` so they can be kept apart. Use APIs for volume and weekly reruns; check a sample in the apps, especially for the prompts that drive the plan's top pieces. If the two disagree badly on a prompt, trust the app for "what buyers see" and the API for "did it move".

## Rules for clean answers

- **A new chat for every prompt**, with memory or personalisation off. A temporary chat works. An assistant that remembers your company will name it.
- **Web search on.** Without it you are measuring training data, which no page you publish this quarter will change.
- **Paste the sources.** Copy the answer and its list of links. Without links the analysis can say who was named but not why.
- **Paste the searches when shown.** Several assistants show the queries they ran. They are the best evidence of what phrases to title pages with.
- **Same country and language** as the buyers. Results differ by market.

## Rounds

The same prompt asked twice draws on different sources. In the original audit, only 9% to 19% of sites recurred across all three rounds. One round tells you roughly who gets named; three rounds tell you which sources are stable enough to work on.

The web tool fills round 1 for every prompt before round 2, so a half-finished run still covers every prompt. Do the same by hand.

## Effort

Answers = prompts × assistants × rounds. 30 prompts, 4 assistants, 3 rounds is 360 answers: about seven hours by hand, a few dollars by API. A sensible start is one round by hand on all four apps, then APIs for the reruns.
