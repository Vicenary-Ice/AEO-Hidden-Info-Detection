# Avoiding false conclusions

The ways an audit produces a confident, wrong answer, and the check for each.

**Counting branded prompts.** A company named in 98 of 828 answers sounds visible. 55 of those came from 7 prompts that named it. Always report unbranded prompts on their own.

**Prompts in the company's own words.** If the prompts say "AI-native legal services platform" and buyers say "someone to check our contracts fast", the audit measures a market that doesn't exist. Build prompts from live research and keep their sources (see [live-research.md](live-research.md)).

**One round.** Sources vary between runs of the same prompt. A site seen once may not be seen again. Three rounds before naming the sources to work on.

**Memory and personalisation.** An assistant that has talked about the company before will name it. New chat, memory off, every time.

**Answers about someone else.** A company that shares its name with a town, a sports figure or another firm gets answers about them. In the original audit, one price question was answered with an athlete's contract figures. Check `research.md` for name collisions and read the answers on branded prompts.

**Association taken for cause.** "Pages with tables get cited more" may be true of the pages that won and still not be why they won. Ship, rerun and compare against controls before claiming a cause.

**A model update taken for a win.** If competitors' numbers move the same way the same week, the index changed, not the page.

**API taken for app.** API answers are labelled; don't mix them with app answers in one number without saying so.

**A fresh page judged too soon.** A page no crawler has fetched can't be cited. Start the clock at the first search-crawler visit in the logs.

**Inaccessible pages blamed on content.** Before deciding a page "isn't good enough", check that crawlers can read it (`aeoaudit audit`).

**Autocomplete as demand.** Autocomplete shows what people type, roughly ordered by popularity. It is not search volume and says nothing about what people type into assistants. Use it for wording and coverage, not for sizing.

**Fabricated proof.** Never write reviews, testimonials or forum posts in other people's voices, and never present invented figures as measured. Beyond the ethics and the rules (most review sites and regulators forbid it), it gets found, and then every true claim on the site is doubted.
