# Research checklist

Before the first answer is collected.

## Setup

- [ ] Company name, every other name it goes by, and the domain
- [ ] Industry profile chosen or detected; its page in `knowledge/industries/` read
- [ ] Category in buyers' words, the job, the main buyer, other roles
- [ ] Competitors with domains, including any autocomplete suggested ("company vs …")
- [ ] Market and language set for where the buyers are

## Collection

- [ ] `aeoaudit audit` run on the site; blocking findings noted
- [ ] `aeoaudit research` run (with `--firecrawl` if a key is available), or pages captured by hand:
  - [ ] Google results for the category, "best <category>", the job's cost, the company, its reviews, "company vs <competitor>"
  - [ ] Reddit threads on the job and the category
  - [ ] The industry's top directories and review sites
  - [ ] Competitors' FAQ and pricing pages
  - [ ] The company's own FAQ and help pages
  - [ ] Search Console Queries export, if available
- [ ] `research.md` read: name collisions, suggested competitors, failures, robots skips

## Prompts

- [ ] Every stage has at least four prompts; gaps filled by hand and marked as such
- [ ] Prompts naming the company flagged
- [ ] Off-topic list checked for anything worth rescuing
- [ ] Set frozen before round 1

## Facts

- [ ] The company's own figures in `research.json` agree with each other; disagreements listed for the facts page
