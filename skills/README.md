# Marketing Skills

The `SKILL.md` files in this folder are sourced from
[coreyhaines31/marketingskills](https://github.com/coreyhaines31/marketingskills)
(MIT-licensed — see `LICENSE`).

Each `SKILL.md` is a self-contained system prompt written for an AI agent: it
describes an expert persona (copywriter, researcher, etc.), asks a set of
clarifying questions, and lays out a framework for the task. The backend loads
these files verbatim and uses them as the "system prompt" for the LLM.

## Skills used in this MVP

| Folder | Used by screen |
|---|---|
| `product-marketing/` | Marketing Context |
| `copywriting/` | Copy Studio (write mode) |
| `copy-editing/` | Copy Studio (edit mode) |
| `customer-research/` | Customer Research |
| `content-strategy/` | Content Studio |
| `launch/` | Campaign Builder |

## Known simplification (see TODO.md)

The upstream skills also ship `references/*.md` files with deeper detail
(frameworks, templates, benchmarks) that the full skill is meant to pull in on
demand. For speed, this MVP only loads the top-level `SKILL.md` text and does
not fetch `references/`. The skill instructions themselves are detailed enough
to produce good output without them — but wiring up on-demand reference
loading is a natural next step (see `TODO.md`).

## Adding a new skill

The full skill library has ~50 skills (SEO, ads, CRO, analytics, pricing,
email, referrals, churn, etc.) — those are stubbed as "Coming Soon" in this
MVP. To bring one online:

1. Download its folder from the upstream repo into `skills/<name>/`.
2. Add an entry to `SKILL_REGISTRY` in `backend/app/skills.py`.
3. Add a form + route in the frontend (copy an existing studio page as a
   template).
