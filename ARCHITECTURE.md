# Architecture

This document explains how the app is put together and — more importantly —
*why* each decision was made. If you're new to this codebase, read this once
and you'll know where everything lives.

## The one-sentence version

The frontend collects a few form fields, the backend pairs them with a
markdown file describing an expert marketing skill, sends both to an LLM, and
renders the markdown that comes back.

## Request flow

```mermaid
flowchart TD
    A[Browser] --> N[Next.js<br/>form + rendering]
    N -->|POST /api/generate| B[FastAPI]
    B --> C[Skill Registry<br/>which skill? how much output room?]
    C --> D[Skill Loader<br/>read SKILL.md]
    D --> P[Runtime directive<br/>single-shot rules]
    P --> E[Active company<br/>Marketing Context]
    E --> F[Provider abstraction]
    F --> G1[Gemini]
    F --> G2[Anthropic]
    F --> G3[Mock]
    G1 --> O[Generated output<br/>+ truncation flag]
    G2 --> O
    G3 --> O
    O --> V[Claim Validator<br/>deterministic, flags unsupported facts]
    V --> R[Response<br/>markdown + verification + generation_status]
    R --> RP[ResultPanel]
    R --> HI[History<br/>with context snapshot]
```

Concretely, when you click "Generate copy" in Copy Studio:

1. **Next.js** posts `{skill_id: "copywriting", screen: "copy-studio", inputs: {...}}`
   to `/api/generate`.
2. **Skill Registry** (`backend/app/skills.py`) looks up `copywriting` and
   confirms it's available.
3. **Skill Loader** (same file) reads `skills/copywriting/SKILL.md` — about
   8,700 characters of expert instructions — off disk.
4. **Marketing Context** (`backend/app/context_store.py`) renders your saved
   product context as markdown.
5. **Prompt assembly** (`backend/app/prompt.py`) stacks three layers into the
   **system prompt**: a runtime directive explaining that this is a single-shot
   web app, then the skill text, then your product context. Your form fields
   become the **user prompt**, with output requirements attached.
   See [docs/how-prompts-are-built.md](docs/how-prompts-are-built.md).
6. **LLM Provider** (`backend/app/llm.py`) sends both to the model, with the
   output-token budget that skill declares, and reports back whether the model
   finished or ran out of room.
7. **Claim Validator** (`backend/app/claims.py`) checks the output against the
   only two evidence sources available — your form inputs and the context
   snapshot — and flags anything factual it can't find support for.
8. The run is logged to `data/history.json` with a copy of the context it used,
   and returned as JSON: markdown, `verification`, and `generation_status`.
9. **Next.js** renders the markdown with `react-markdown`, above any
   verification or truncation advisory.

## Key decisions

### Skills are markdown files, not code

Each skill is a `SKILL.md` file written as a system prompt: an expert persona,
the questions to consider, and a framework to follow. We load the file and
hand it to the model verbatim.

**Why this matters:** improving a skill means editing a markdown file, not
writing code. A marketer on the team can improve the copywriting skill without
touching TypeScript or Python. It also means upgrading to a newer version of
the upstream skill library is a file copy.

### No database

Local files do the whole job:

```
data/
  companies/<company-id>.json   one file per company's Marketing Context
  active-company.json           which company the tools are using right now
  product-marketing.md          the active company, rendered as markdown
  history.json                  every generation, newest first
```

**Why:** this is a single-team internal tool running on one machine. A
database would add a service to install, a schema to migrate, and a
connection to configure — for data that fits in a handful of small files. If
this ever becomes multi-user, that's when a database earns its place.

**Company context storage.** Each company owns one JSON file, named by a
slug derived from its name, so editing one company cannot touch another.

**Which company a generation uses comes from the request, not the server.**
`active-company.json` used to answer that, and it is a single global value —
fine on one laptop, wrong as soon as two browsers share a backend. If one
person switched to Decor Mart while another was waiting on a launch plan for
Designmind.ai, the second plan came back in the wrong company's voice and was
filed in history under the wrong name.

So each browser keeps its own selection (`frontend/src/lib/company.tsx`,
localStorage) and sends `company_id` with every generation.
`main._resolve_company` looks that id up in `data/companies/`, and an unknown
id is a 404 — never a quiet substitution of some other company. The context is
resolved **once** per request and the same object is used for the prompt, the
claim validator, and the history record, so nothing that happens while the
model is generating can change what that run was based on.

`active-company.json` still exists and is still written on save and switch,
but only as the default a browser is offered before it has chosen anything.
Nothing authoritative depends on it.

`data/product-marketing.md` is *generated* from the active company's JSON on
every save. It exists because that's the format the upstream skills expect for
shared context, and because a markdown file is something a human can open.

**History storage.** `history.json` is an append-at-the-front array, capped at
200 records. Each record carries a **snapshot** of the marketing context that
produced it, copied in at write time. Editing a company's context tomorrow
must not rewrite what yesterday's run was based on — so the snapshot is stored,
never looked up later. The same reasoning applies to `verification`: the
verdict is recorded as it stood, not recomputed on read, because the record
should show what the marketer was actually warned about.

Records written before a field existed simply lack it. Readers default the
missing value rather than migrating the file.

**Concurrent writes.** Appending to `history.json` is a read-modify-write of
the whole file. Two requests finishing at the same moment both read the same
list, and the second write drops the first record — in a thread test, twenty
concurrent appends left nothing readable at all. Two guards in
`backend/app/storage.py` fix it:

- `DATA_LOCK`, one process-wide lock held across each read-modify-write, so
  the sequence cannot interleave.
- `atomic_write_text`, which writes a temp file in the same directory and
  `os.replace`s it. Replacement is atomic on Windows and POSIX alike, so a
  reader sees either the whole old file or the whole new one — never a
  half-written one — and a failed write leaves the previous file intact.

**The limit, stated plainly:** a Python lock is process-local. This makes JSON
storage safe for **one backend instance**, which is the deployment this MVP
supports — a small team, limited concurrent use. Two uvicorn workers, or two
machines behind a load balancer, could still lose a history record. If usage
grows past a single instance, PostgreSQL is the answer, not a bigger lock.

### The LLM provider is one entry point

`llm.py` exposes one function to the rest of the app:
`generate(system_prompt, user_prompt, max_output_tokens)`, which returns a
`Generation` — the text, plus whether the model hit its ceiling before
finishing. Behind it sit three private provider
functions with the same signature — `_gemini_generate`, `_anthropic_generate`,
and `_mock_generate` — and `generate` does nothing but pick one, based on the
`LLM_PROVIDER` environment variable.

Keeping providers as separate peer functions means none can drift into
depending on another, and a test can assert the mock path never constructs a
real client.

**Why:** adding a provider means adding one function and one registry entry.
Nothing outside `llm.py` knows which provider is active — not the routes, not
the prompt assembly, not the frontend. No interfaces, no factory classes, no
plugin system.

### Mock mode by default, but never as a silent substitute

With no `LLM_PROVIDER` set and no keys present, `generate()` returns a
clearly-labelled placeholder.

**Why:** the app is fully clickable the moment you clone it. New team members
can explore every screen before anyone hands them a key, and the UI can be
developed without spending tokens on every refresh.

The important nuance: mock is a *default*, never a *fallback*. If you
explicitly select a provider and its key is missing, the request fails with a
503 naming the variable to set. Serving placeholder text in response to a
request for real output would be worse than an error — it looks like a real
deliverable.

### Two error types, two status codes

`ProviderNotConfiguredError` means the user can fix it in `.env` (missing key,
unknown provider name) and maps to **503**. `ProviderError` means the call was
made and failed (invalid key, rate limit, timeout, empty response) and maps to
**502**. API keys are redacted from every message before it leaves the backend.

### One shared form component for four screens

Copy Studio, Customer Research, Content Studio, and Campaign Builder all do
the same thing: collect inputs, POST them, render markdown. They share
`StudioForm.tsx`; each page just declares its own fields.

**Why:** this is the *right* kind of shared code — four real screens with
identical behavior already exist. Compare that to building an abstraction for
screens you *might* add later, which is the kind we deliberately avoided.

A screen that needs more than one skill (Copy Studio: write vs. edit) declares
multiple "modes", which is why the mode switcher exists.

### Form field labels double as prompt labels

A field named `"Primary action you want visitors to take"` is sent to the LLM
under exactly that label.

**Why:** one string serves as both the UI label and the prompt label, so
they can never drift apart. Rename the field and the prompt updates with it.

### Everything is a client component

Next.js can render pages on the server, but every page here fetches from the
browser with `useEffect` + `fetch`.

**Why:** one mental model instead of two. Server components would save a
round-trip on initial load, which doesn't matter for an internal tool where
the interesting request (the LLM call) takes 10–30 seconds anyway.

### The registry lists only skills you can run

`SKILL_REGISTRY` holds the six working skills and nothing else. Placeholder
entries for SEO, Ads, CRO and the rest were removed: an MVP that advertises
eight things it can't do reads as unfinished rather than focused, and the
Dashboard was already filtering them out.

**Why the `status` field survives:** `load_skill_prompt` refuses to load a
skill that isn't `AVAILABLE` or has no folder, which is the guard that catches
a new registry entry pointing at a `SKILL.md` nobody wrote yet.

### Output room is sized per skill, not globally

Each `SkillDef` declares `max_output_tokens`:

| Skill | Screen | Budget | Why |
|---|---|---|---|
| `product-marketing` | Marketing Context | 4,096 | A structured context document |
| `copywriting` | Copy Studio | 4,096 | One page's worth of copy |
| `copy-editing` | Copy Studio | 4,096 | A rewrite of copy you pasted in |
| `customer-research` | Customer Research | 8,192 | Personas, JTBD, verbatim quotes, objections |
| `content-strategy` | Content Studio | 8,192 | Pillars, themes, a topic queue and a calendar |
| `launch` | Campaign Builder | 8,192 | Phases, channels, assets, timeline |

**Why:** a single flat ceiling either cuts the long deliverables short or buys
headroom the short ones never use. This was not theoretical — a real content
plan came back cut off mid-sentence at the old flat 4,096.

The budget lives on the skill definition because `skills.py` is already the
only module that knows skill ids exist. No new lookup table, no config file.

### Truncation is reported, never hidden or silently retried

When a provider returns text *and* signals it stopped at the token limit
(Gemini's `finish_reason: MAX_TOKENS`, Anthropic's `stop_reason: "max_tokens"`),
`llm.py` keeps the partial text and marks it truncated. That travels to the
response and into history as `generation_status`.

**Why it matters:** the failure mode this replaces was the dangerous one. A
truncated plan looks complete — it reads normally right up to the sentence
where it stops. The UI now shows a plain advisory above the content.

Three things it deliberately does **not** do: it doesn't discard the partial
answer (it's still useful), it doesn't present truncation as an error (nothing
failed), and it doesn't automatically re-request the remainder (that would be a
second billed call the user never asked for).

## What we deliberately did not build

| Not built | Why |
|---|---|
| Authentication | Internal tool, runs on localhost |
| Docker | `uv run` and `bun run dev` are enough |
| Microservices | Two processes is already the maximum reasonable number |
| A database | JSON files hold everything; safe for one backend instance (see above) |
| A frontend container | Vercel builds Next.js natively; only the backend needs an image |
| Streaming responses | A loading state is fine for a 20-second wait |
| Auto-continuing a truncated answer | A second billed call the user didn't ask for |
| A full fact-checker | The validator flags claims for a human; it does not verify them |

Each of these is a real feature with a real cost. None of them make the MVP
more useful today. `TODO.md` tracks the ones worth revisiting.

## File map

```
backend/app/
  main.py           FastAPI routes — the only file that knows about HTTP
  prompt.py         Prompt assembly + the single-shot runtime directive
  claims.py         Deterministic claim validation (post-generation safety net)
  skills.py         Skill Registry + Skill Loader
  context_store.py  Read/write the marketing context
  llm.py            The LLM provider
  history.py        Append-only run log
  config.py         Paths and .env loading

frontend/src/
  app/page.tsx                 Dashboard
  app/context/page.tsx         Marketing Context
  app/copy-studio/page.tsx     } each of these is just
  app/customer-research/       } a list of form fields
  app/content-studio/          } plus <StudioForm />
  app/campaign-builder/        }
  app/previous-work/page.tsx   Past runs: pick one, read it, copy it
  components/StudioForm.tsx    The shared form + generate + render logic
  components/ResultPanel.tsx   Markdown output, verification + truncation notices
  components/ToolIntro.tsx     "You provide / you get" panel above each form
  components/Sidebar.tsx       Navigation
  components/ui.tsx            Buttons, inputs, cards
  lib/api.ts                   Every backend call lives here
  lib/nav.ts                   Sidebar config
  lib/tools.ts                 What each tool is, in business language
```
