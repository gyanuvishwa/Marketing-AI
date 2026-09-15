# How a prompt is built

The single most important thing to understand in this codebase: what actually
gets sent to the model. It is assembled in `backend/app/prompt.py`.

## Four layers, four jobs

A request is built from four pieces, each answering a different question:

| Layer | Source | Answers |
|---|---|---|
| 1. Runtime directive | `app/prompt.py` | *How does this application behave?* |
| 2. `SKILL.md` | `skills/<name>/` | *What is the marketing methodology?* |
| 3. Product context | `data/companies/<slug>.json` (the active company) | *What is true about this company?* |
| 4. User request | the form on screen | *What is the task right now?* |

Layers 1–3 become the **system prompt**. Layer 4 becomes the **user message**,
with the output requirements attached to it.

Keeping them separate is what lets each change independently: a marketer can
improve the methodology by editing a markdown file, the company context is
edited on a screen, and the app's own behaviour rules live in code.

## Why layer 1 exists

The skills in `skills/` were written for an interactive agent — one that can
ask the user follow-up questions, open companion reference files, and search
the web. Read them and you'll find instructions like:

- *"Gather this context (ask if not provided)"* — copywriting, content-strategy
- *"Ask the user which deliverable(s) they need before generating output"* — customer-research
- *"read `references/interviews-and-surveys.md`"* — customer-research
- *"Use web search to analyze competitor content"* — content-strategy

This application is none of those things. It is a form that makes exactly one
model call and renders one response. There is no second turn in which to answer
a question, no reference files on disk, and no browsing.

There were two ways to resolve that mismatch. We could edit the skill files to
remove the interactive instructions — but they are upstream content, and every
future update would mean redoing that work. Instead we put a short directive in
front of them explaining the runtime they are actually executing in.

**The skill files are never modified.** A test pins their SHA-256 hashes so an
accidental edit fails loudly.

## What the directive says

The full text is `RUNTIME_DIRECTIVE` in `app/prompt.py`. In summary, it tells
the model:

- this is a single-turn request, and there is no follow-up turn
- do not ask the user questions, and do not close with clarifying questions
- work only from the methodology, the product context, and the request
- you cannot browse, search, open URLs, or read files — never imply that you
  did, and do not present invented sources or statistics as researched
- where the methodology says to read reference files, study a codebase, or
  search online, skip those steps rather than inventing their contents
- where the methodology says to ask questions first, treat the form data and
  product context as the answers
- where optional information is missing, make a conservative assumption and
  state it briefly
- otherwise follow the methodology — its frameworks and output format are the
  point
- never invent evidence — statistics, customer counts, performance gains,
  awards, testimonials, customer names — and use a labelled placeholder such as
  `[Insert verified customer metric]` when proof would help but none was given
- keep writing persuasively: the rule restricts factual claims only, not
  headlines, benefits, positioning or CTAs
- produce the finished deliverable, and don't comment on yourself or your
  limitations

It names no model and no vendor, so it works with any capable
instruction-following model. A test asserts that no provider name appears in
any text this application authors.

## What a request looks like

**System prompt:**

```
# Application runtime directive
You are running inside a marketing web application — not an interactive chat…
[~2,590 characters]

---

---
name: copywriting
description: When the user wants to write, rewrite, or improve marketing copy…
# Copywriting
You are an expert conversion copywriter…
[the entire SKILL.md, 8,000–19,000 characters depending on the skill]

---

The following is the team's product marketing context. Use it instead of
asking the user to repeat themselves:

# Product Marketing Context
## Company
Nimbus Analytics
## Target Audience
Product managers and founders at 10-50 person B2B SaaS companies…
```

**User message:**

```
**Page type:**
Homepage

**Brief:**
Write a hero for the pricing page

---

## Output requirements

Deliverable: Write New Copy.

Follow the Output Format section of the marketing methodology you were given.
Return markdown that a marketer can use directly. If you had to assume anything
material, list those assumptions briefly under an "Assumptions" heading first,
then give the deliverable. Do not ask questions.
```

If no product context has been saved, layer 3 is simply absent — no empty
section is inserted, and the skill falls back to asking for that information
itself.

## What the model may and may not assert

The directive draws a hard line between language the model writes and facts it
claims. This exists because it was learned from a real generation: the first
live run produced a polished homepage that also contained "10M+ Home Decor SKUs
Analyzed" and "85% Faster Assortment Analysis" — numbers that appeared nowhere
in the brief or the product context. Copy that ships with invented figures is
worse than copy with none.

| Category | Source | Rule |
|---|---|---|
| **Verified facts** | The saved Marketing Context, or the current user request | May be used and repeated freely |
| **Generated marketing language** | The model | Headlines, benefits, positioning, qualitative claims, CTAs — all fair game |
| **Unsupported factual claims** | Nowhere | Never invented: statistics, percentages, customer counts, revenue, performance gains, guarantees, awards, certifications, testimonials, customer and partner names |
| **Placeholders** | The model | Allowed only when plainly marked, e.g. `[Insert verified customer metric]` — never dressed up as a fact |

The distinction is *factual claim* versus *persuasive writing*, not
"conservative" versus "bold". The model is still expected to write a strong
headline; it just may not tell you 85% of anything without being told so first.

If a number would help and none was supplied, the model has two honest options:
leave it out, or leave a labelled gap for a human to fill.

This holds even when the skill *demands* a proof section. The copywriting skill
prescribes a Social Proof block, and a live run filled it with "4x Faster Line
Planning" — invented. A required section is not permission to invent its
contents, so the rule says so explicitly, and names multipliers and vague
magnitudes ("4x faster", "100% unified", "millions of hours saved") as
inventions too. Verify this class of claim in any copy generated before this
rule existed.

## The claim validator (the actual safety net)

The prompt rules above are necessary but **not sufficient**. Measured across
three live generations with an identical brief:

| Prompt rules in force | Hard fabricated metrics |
|---|---|
| none | 3 |
| evidence rule | 1 |
| evidence + proof-section + multiplier clauses | 2 |

The third clause made things *worse*: the model avoided the literal examples it
named ("4x faster", "100% unified") and produced "85% Reduction" and "100%
Coverage" instead. A model asked to write a proof section will produce
proof-shaped text whether or not it has evidence.

So `app/claims.py` runs **after** the model, in plain Python:

```
Gemini → generated draft → validate_claims() → API response → ResultPanel
```

It segments the output, detects five categories of factual assertion (numeric
metrics, social proof, performance claims with a measurable, commercial terms,
credentials), and checks each against the **only** two sources of truth: the
active company's context snapshot and the user's form inputs. Anything it can't
match is returned as an `unverified_claims` entry, and ResultPanel shows an
amber advisory above the copy — which stays fully visible and usable.

### Its limitation, stated plainly

**This is a safety net, not a fact-checking system.** It can tell you a claim
was not supported by what you supplied. It cannot tell you whether a claim is
true in the world — it has no knowledge of your actual customer count, your
real performance numbers, or your genuine certifications. A flagged claim may
well be true; an unflagged one may still be wrong.

**Human review is required before publication.** The validator narrows what a
marketer must check; it does not remove the need to check.

Two known false-positive classes, both in planning output rather than copy: a
proposed content mix ("60% insight, 30% thought leadership") and a proposed
cadence ("a 4-week plan") are the model's *suggestions*, not assertions about
the world, but they look identical to a regex. Distinguishing proposal from
assertion needs intent, which a deterministic matcher does not have.

## Output requirements are deliberately light

Each skill defines its own Output Format — page copy with alternatives for
copywriting, a research synthesis for customer-research, pillars and priority
topics for content-strategy. Forcing one shared schema across all of them would
flatten what makes each skill useful. So the output requirements point back at
the skill's own format rather than replacing it.

## Cost

The directive adds roughly 2,960 characters (~740 tokens) to every request,
constant across skills. Assembled system prompts run about 2,900–5,400 tokens.

## Seeing it for yourself

The fastest way to understand this is to print the prompt. In `main.py`'s
`generate()`, temporarily add:

```python
print("=== SYSTEM ===")
print(system_prompt)
print("=== USER ===")
print(user_prompt)
```

Then submit a form and watch the backend terminal. Remove it when you're done.
