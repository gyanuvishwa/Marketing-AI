# MVP Skill Mapping

How each marketing capability is wired, end to end. Verified against the
running code — not a design document.

Four capabilities are treated as core: **product-marketing**, **copywriting**,
**customer-research**, and **content-strategy**. Campaign Builder uses
`launch` internally and Copy Studio's edit mode uses `copy-editing`; both are
documented here for completeness but sit outside the core set.

---

## At a glance

| Capability | UI screen | Endpoint | Skill file | Shared context | Expected output |
|---|---|---|---|---|---|
| product-marketing | Marketing Context | `GET/POST /api/context` | `skills/product-marketing/SKILL.md` (registered, **not invoked**) | **is** the context | Saved context document |
| copywriting | Copy Studio → *Write new copy* | `POST /api/generate` | `skills/copywriting/SKILL.md` | injected | Page copy, annotations, alternatives, meta |
| customer-research | Customer Research | `POST /api/generate` | `skills/customer-research/SKILL.md` | injected | Synthesis, personas, JTBD, VOC quotes |
| content-strategy | Content Studio | `POST /api/generate` | `skills/content-strategy/SKILL.md` | injected | Pillars, priority topics, cluster map |
| copy-editing | Copy Studio → *Improve existing copy* | `POST /api/generate` | `skills/copy-editing/SKILL.md` | injected | Edited copy with change rationale |
| launch | Campaign Builder | `POST /api/generate` | `skills/launch/SKILL.md` | injected | Launch/campaign plan |

Only `SKILL.md` is loaded. No `references/` files exist on disk and none are
fetched. **Exactly one skill file is sent per request** — verified by
`tests/test_core_skill_integration.py`.

---

## 1. product-marketing — the shared context

**This capability deliberately does not call an LLM.**

The Marketing Context screen is structured data capture, not generation. The
user fills six fields; the backend stores them and renders them into the
prompt of every other tool. There is nothing for a model to do, so no model is
called. Verified by `test_saving_context_never_calls_the_llm`.

### Save path

```
Marketing Context form
  -> POST /api/context            main.py:57  update_context()
  -> context_store.save_context() context_store.py:65
       -> data/companies/<company-id>.json  (source of truth, one file per company)
       -> data/active-company.json         (which company the tools use)
       -> data/product-marketing.md        (active company, human-readable)
```

### Injection path

```
POST /api/generate               main.py:88
  -> context_store.context_as_prompt_block()   context_store.py:72
       -> load_context()          reads the JSON
       -> _render_markdown()      renders it again, in memory
  -> appended after the skill text, behind a "---" separator   main.py:97-98
```

### Fields and storage

| Form label | Stored key |
|---|---|
| Company name | `company_name` |
| Product or service | `product_description` |
| Target audience | `target_audience` |
| Positioning and value proposition | `key_differentiators` |
| Brand voice | `tone_of_voice` |
| Competitors | `competitors` |

Stored at `data/companies/<company-id>.json`, one file per company, with
`data/active-company.json` naming the active one. No database.

### Consumers

Every generating tool: Copy Studio (both modes), Customer Research, Content
Studio, Campaign Builder. If the context is unset, `context_as_prompt_block()`
returns `""` and the system prompt is the skill text alone — the skill then
falls back to asking for that information itself.

### On duplication

The context is rendered to markdown twice: once written to
`data/product-marketing.md` on save, and once in memory per generate request.
**The `.md` file is never read back** — JSON is the only read path. The file
exists for transparency and to match the format upstream skills expect. This
is intentional, costs nothing at request time, and is the only duplication
present. The context appears exactly once in any assembled prompt (verified by
`test_shared_context_is_injected_once`).

### Note

`product-marketing/SKILL.md` is registered and loads correctly, but no UI path
invokes it — the screen writes structured data instead of running the skill's
interview workflow. It is reachable only by posting `skill_id:
"product-marketing"` to `/api/generate` directly.

---

## 2. copywriting — Copy Studio

### Full trace

```
Copy Studio UI (app/copy-studio/page.tsx)
  mode "write"  -> skillId "copywriting"
  inputs: Page type | Primary action you want visitors to take | Brief (required)
    -> api.generate()                       lib/api.ts
    -> POST /api/generate {skill_id, screen, inputs}
    -> get_skill("copywriting")             skills.py  (registry lookup)
    -> load_skill_prompt("copywriting")     skills.py  (reads SKILL.md, lru_cached)
    -> context_as_prompt_block()            context_store.py
    -> system = SKILL.md + "\n\n---\n\n" + context
    -> user   = "**Page type:**\n…\n\n**Brief:**\n…"     main.py:79 _format_user_prompt
    -> llm.generate(system, user)           llm.py  (mock today)
    -> history.add_entry()
    -> GenerateResponse {id, skill_id, title, content, created_at}
    -> ResultPanel renders content as markdown
```

### Why two skills exist here

`copywriting` writes new copy; `copy-editing` improves copy that already
exists. They are different tasks with different inputs — one takes a brief,
the other takes existing copy to change. Upstream treats them as complementary
(the copywriting skill's own "Related Skills" section says to use copy-editing
*after* a draft).

**`copy-editing` is not loaded during generation.** The two are separate modes
sending separate `skill_id`s; a "Write new copy" request loads only
`copywriting`. Verified by
`test_generate_sends_exactly_one_skill_to_the_provider`. There is no overhead
on the write path and no redundancy — this is correct as built.

### Expected output (from the skill's Output Format section)

Page copy organized by section (headline, subheadline, CTA, section headers,
body copy, secondary CTAs), annotations explaining each choice, 2–3
alternatives for headlines and CTAs, and optional meta title/description.
This matches what the UI promises the user.

---

## 3. customer-research — Customer Research

### Full trace

```
Customer Research UI
  skillId "customer-research"
  inputs: What you want out of this | Who are we researching |
          Research material | Specific question to answer (required)
    -> POST /api/generate -> registry -> SKILL.md -> + context -> provider
    -> markdown rendered in ResultPanel
```

### Material the skill expects

The skill's "Asset Types" section handles: customer interview and sales-call
transcripts, survey results, customer support conversations, win/loss and
churn notes, and NPS verbatims. Its second mode covers mined public sources
(G2/Capterra, Reddit, app-store reviews, forums). This lines up with what the
UI asks for: reviews, interviews, survey responses, support feedback,
transcripts.

### Expected output

Its extraction framework produces jobs-to-be-done (functional, emotional,
social), pain points, trigger events, desired outcomes, customer language and
vocabulary, and alternatives considered. Its deliverable formats are: research
synthesis report, VOC quote bank, persona document, JTBD map, competitive
intelligence summary, and research gap analysis. Objections and buying
motivations come out of the transcript extraction and trigger-event work.

---

## 4. content-strategy — Content Studio

### Full trace

```
Content Studio UI
  skillId "content-strategy"
  inputs: What you need | Channel focus | Topic or theme |
          Business goal and constraints (required)
    -> POST /api/generate -> registry -> SKILL.md -> + context -> provider
```

### What this skill is actually for

**Planning and ideation — not drafting.** The skill's own description says to
use it "whenever someone needs help deciding what content to produce, not just
writing it," and routes writing elsewhere: "For writing individual pieces, see
copywriting."

Its body is planning machinery: content pillars and topic clusters, keyword
research by buyer stage, six ideation sources, a weighted prioritization model
(customer impact 40%, content-market fit 30%, search potential 20%, resources
10%), a 60/30/10 calendar split, and distribution.

Its Output Format asks for content pillars with rationale, priority topics
with type/keyword/buyer stage/justification, and a topic cluster map.

It should stay framed as a planner. Using it as a generic "write me a blog
post" generator would waste most of the skill and duplicate `copywriting`.

---

## Provider portability

No Claude-, Anthropic-, or Claude-Code-specific instruction appears in any of
the four core skill files. A search for `Claude`, `Anthropic`, and
`claude-code` across all skill files returns zero matches. There is no
mention of a specific model, no vendor tool names, no XML tool-call
conventions, and no required response schema.

Splitting the content:

**A. Pure marketing instruction — provider-independent.** The overwhelming
majority. Frameworks, principles, page structures, extraction models,
prioritization scoring, persona formats, output formats. This is prose
guidance any capable instruction-following model can use.

**B. Runtime/tool instruction — environment-specific.** A small minority, and
none of it is Anthropic-specific; it assumes an *agent with tools*, which our
backend is not:

| Assumption | Where | Effect here |
|---|---|---|
| Read `.agents/product-marketing.md` from disk | all four skills, near the top | Harmless — we inject the same content directly below, introduced by its own lead-in sentence |
| Read `references/*.md` companion files | copywriting ×10, customer-research ×3, content-strategy ×2 | Pointers resolve to nothing; the model can only use what's in `SKILL.md` |
| "Study the repo — README, package.json" | product-marketing, auto-draft option | Not applicable; that skill isn't invoked |
| "Use web search" for forum and competitor research | content-strategy §4–5, customer-research mode 2 | Model has no browsing; it will fall back to generic advice |
| Ask the user clarifying questions first | all four | See the risk note below |

**Verdict:** these skills are portable. They would work with Anthropic,
OpenAI, Gemini, or any other capable instruction-following model, because what
makes them valuable is domain prose rather than vendor mechanics. Practical
compatibility notes, in order of importance:

1. **Length.** Assembled system prompts run ~2.2k–4.8k tokens. Comfortable for
   every current frontier model; only a concern for small local models with
   short context.
2. **Instruction adherence.** The skills are long and layered. Stronger models
   follow the Output Format sections more faithfully; smaller ones tend to
   drift toward generic output.
3. **No structured-output contract.** The skills request markdown prose, not
   JSON. Anything expecting typed JSON would need a separate instruction —
   nothing here is model-specific, but nothing enforces a schema either.
4. **Unavailable capabilities.** Instructions to browse or open reference files
   fail silently on every provider equally. Not a portability issue; a
   capability gap.

---

## Prompt size

Measured on the running app, with a populated context (431-char block) and the
runtime directive (1,855 chars) that `app/prompt.py` prepends to every request.

| Skill | `SKILL.md` | directive | system prompt | ≈ tokens |
|---|---|---|---|---|
| copywriting | 8,359 | 1,855 | 10,652 | ~2,660 |
| product-marketing | 9,389 | 1,855 | 11,682 | ~2,920 |
| customer-research | 14,759 | 1,855 | 17,052 | ~4,260 |
| copy-editing | 14,974 | 1,855 | 17,267 | ~4,320 |
| launch | 15,131 | 1,855 | 17,424 | ~4,360 |
| content-strategy | 18,533 | 1,855 | 20,826 | ~5,210 |

The full `SKILL.md` is always loaded — no section selection. No reference
files are loaded. No conversation history is kept, so there is no growth
across requests. Nothing unrelated is included.

Opportunities, for later — **not acted on**:

- Content-strategy and customer-research carry large tables (content types,
  source guides per ICP) that are irrelevant to most single requests. Section
  selection driven by the form's dropdown could cut them substantially.
- The `lru_cache` on `load_skill_prompt` means a `SKILL.md` edit needs a
  backend restart.
- Every request re-sends the same large system prompt. Prompt caching would
  make repeat requests cheaper on providers that support it.

---

## Single-shot hardening (resolved)

All four skills are written for a **conversational agent that asks questions
first**, while `/api/generate` is single-shot and stateless:

- copywriting & content-strategy: *"Gather this context (ask if not provided)"*
- customer-research: *"Ask the user which deliverable(s) they need before
  generating output"* and a "Questions to Ask Before Proceeding" section
- product-marketing: *"Walk through each section conversationally"*

This is now handled by a runtime directive prepended to every system prompt in
`app/prompt.py`. It tells the model that it gets one turn, not to ask
questions, to treat the form data and product context as the answers, to skip
methodology steps needing unavailable capabilities (reference files, disk,
browsing) rather than inventing their contents, and to state conservative
assumptions instead of asking for missing details.

The skill files themselves were not edited — a test pins their SHA-256 hashes.
See `docs/how-prompts-are-built.md` for the full layering.
