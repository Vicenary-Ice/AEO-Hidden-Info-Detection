# Method

The order a full audit runs in. Each page says what the tools do and how to do the same step by hand.

| Step | Page | Tool |
|---|---|---|
| 0 | [site-access.md](site-access.md): can AI systems read the site at all | `aeoaudit audit` |
| 1 | [live-research.md](live-research.md): collect what buyers ask, and the facts, from live sources | `aeoaudit research`, or the web tool's capture button |
| 2 | [prompts-and-buyer-stages.md](prompts-and-buyer-stages.md): turn the research into a prompt set | `research` builds it; edit in the web tool |
| 3 | [collecting-answers.md](collecting-answers.md): run the prompts through the assistants | `aeoaudit answers`, or the paste pack |
| 4 | [reading-the-results.md](reading-the-results.md): what each number means and doesn't | web tool, Analysis step |
| 5 | [writing-the-plan.md](writing-the-plan.md): from findings to a ranked list of pieces | web tool, Plan step |
| 6 | [measurement-and-reruns.md](measurement-and-reruns.md): proving a piece worked | server logs + weekly reruns |
| all | [avoiding-false-conclusions.md](avoiding-false-conclusions.md) | |

The repo's README covers installation and the `audit` checks. The industry pages in [../industries/](../industries/README.md) say which sources matter where.
