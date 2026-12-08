# Knowledge base

How to find out whether AI assistants recommend a company, why they don't, and what to publish so they do. It is the method behind this repo's two commands and its web tool, written so it also works without them.

The repo answers two different questions, and the knowledge base keeps them apart:

- **Can AI systems read the site at all?** That is the `audit` command: crawler blocks, JavaScript-only content, PDFs, structure. If the answer is no, nothing else here helps until it is fixed. See [method/site-access.md](method/site-access.md).
- **When buyers ask, who gets named, and from which sources?** That is the `research` and `answers` commands plus the web tool: live buyer questions, answers from four assistants, the analysis and a content plan.

## Folders

| Folder | What's in it |
|---|---|
| [method/](method/README.md) | The process end to end: live research, prompts, collecting answers, reading results, the plan, measurement, and the mistakes that produce confident wrong conclusions |
| [playbooks/](playbooks/README.md) | How to build each kind of piece the plan asks for: comparison pages, pricing, the facts page, buyer-question pages, directories, profile fixes and press, forums |
| [industries/](industries/README.md) | Where answers in each of 14 industries get their facts, and what each industry's rules allow you to claim. Generated from the same data the tools use |
| [case-studies/](case-studies/README.md) | What audits found and what was recommended |
| [templates/](templates/README.md) | Files to work from: prompt set, answers log, piece brief, rerun log, research checklist |

## If you have an hour

1. Run `python -m aeoaudit.cli audit yoursite.com` and fix anything marked blocking.
2. Run `python -m aeoaudit.cli research yoursite.com --competitor "Rival=rival.com"` and read `research.md`.
3. Read [method/avoiding-false-conclusions.md](method/avoiding-false-conclusions.md) before you show anyone a number.

## Twelve rules

1. Fix access before content. A page AI crawlers cannot read cannot be cited, however good it is.
2. Build prompts from what buyers actually type and ask, collected live, not from what you wish they asked.
3. Keep every prompt's source. A prompt nobody can trace is an opinion.
4. Count prompts that name the company apart from the rest. Being named when asked about yourself proves almost nothing.
5. Cover all four buyer stages: problem, exploring, comparing, checking. Most companies are absent from the first two.
6. Paste the sources with every answer. A mention without its citations tells you who won, not why.
7. Run each prompt more than once. Sources change between runs of the same prompt.
8. Read the pages that win before writing your own.
9. One set of facts, on one dated page, that every other page and profile copies.
10. Every piece in a plan names the answers it should change and its baseline.
11. Ship pieces a week apart and compare against prompts no piece targets.
12. A snapshot shows association. Only a rerun shows cause.
