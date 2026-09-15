# Marketing AI

An internal web app that runs proven marketing skills against your product
context. You fill in who you are and who you sell to once, then every tool —
copy, research, content, campaigns — uses that context automatically.

Built with Next.js + TypeScript on the front, FastAPI + Python on the back,
and marketing skills from
[coreyhaines31/marketingskills](https://github.com/coreyhaines31/marketingskills).

## What works today

| Screen | What it does |
|---|---|
| **Dashboard** | Which company you're on, whether context is set up, the tools, recent work |
| **Marketing Context** | Fill in your product, audience, and positioning once — per company |
| **Copy Studio** | Write new marketing copy, or get an editing pass on copy you have |
| **Customer Research** | Turn transcripts, reviews, and tickets into personas and insight |
| **Content Studio** | Plan content: pillars, themes, topics, angles, priorities, a plan |
| **Campaign Builder** | Plan a launch or campaign end to end |
| **Previous Work** | Reread, and copy, anything you've generated before |

That's the whole app on purpose. It does six things properly rather than
listing a dozen it can't do yet.

## The four tools you need installed

If you've not met these before, here's what each one is and why it's here:

| Tool | What it is | Why this project needs it |
|---|---|---|
| **[Bun](https://bun.sh)** | A JavaScript runtime and package manager | Installs the frontend's packages and runs the dev server |
| **[uv](https://docs.astral.sh/uv/)** | A Python package and environment manager | Installs the backend's packages and runs it, without you managing a virtualenv by hand |
| **Python 3.12+** | The language the backend is written in | uv will use it |
| **Uvicorn** | The web server that runs a FastAPI app | FastAPI describes the API; Uvicorn is what actually listens on port 8000. It comes with the backend's dependencies — you never install it separately |

And the two halves of the app itself:

- **Frontend** — the Next.js application you click around in, at
  <http://localhost:3000>. It contains no marketing logic and holds no API key;
  it collects form fields and renders what comes back.
- **Backend** — the FastAPI application at <http://localhost:8000>. It does the
  real work: choosing the skill, assembling the prompt, attaching your company
  context, calling the model provider, validating claims, and saving history.

You need **both running at once**. The frontend talks to the backend at
`NEXT_PUBLIC_API_URL`, which defaults to `http://localhost:8000`.

You do **not** need an API key to try it. Without one, the app runs in mock
mode and returns clearly-labelled placeholder responses, so every screen works.

## Setup

```bash
# 1. Configure (optional — skip to run in mock mode)
cp .env.example .env

# 2. Install backend dependencies
cd backend
uv sync

# 3. Install frontend dependencies
cd ../frontend
bun install
```

## Running it

You need two terminals — one per service.

**Terminal 1 — backend (port 8000):**

```bash
cd backend
uv run uvicorn app.main:app --reload
```

**Terminal 2 — frontend (port 3000):**

```bash
cd frontend
bun run dev
```

Then open <http://localhost:3000>.

Interactive API docs are at <http://localhost:8000/docs> (FastAPI generates
these for free).

## Configuring a model provider

Set these in `.env` at the **project root** (`backend/.env` also works; the
root file wins if both set the same value). `.env` is read once at startup, so
**restart the backend after editing it**.

**Gemini:**

```bash
LLM_PROVIDER=gemini
GEMINI_API_KEY=your-key-here        # https://aistudio.google.com/apikey
GEMINI_MODEL=gemini-3.8-flash
```

**Anthropic:**

```bash
LLM_PROVIDER=anthropic
ANTHROPIC_API_KEY=your-key-here     # https://console.anthropic.com
LLM_MODEL=claude-sonnet-5
```

**No provider (default):** leave `LLM_PROVIDER` blank and the app runs in mock
mode — every screen works and returns clearly-labelled placeholder text.

Your key stays on the backend. It is read from `.env` at startup, never sent
to the browser, and redacted from any error message. Keep real keys in `.env`
(git-ignored), never in `.env.example` (committed).

If you name a provider but leave its key blank, generating returns a `503`
explaining which variable is missing — the app will not quietly fall back to
mock output and pass it off as real.

To check which provider is active without generating anything:

```bash
cd backend && uv run python -c "from app import llm; print(llm.active_provider())"
```

## Working with companies

Everything the tools produce is based on **one active company** at a time. The
Company Name field on the Marketing Context screen is the control for all of
it — there's no separate "create company" page.

**Add a new company.** Type a name that isn't saved yet. The fields clear, you
fill them in, you hit Save. That company now exists and becomes active.

**Switch to an existing company.** Type or pick a name you've already saved.
Its saved context loads into the fields and it becomes the active company.
Every tool immediately starts using it.

**Edit a company.** Load it, change only the fields you want, and Save. The
fields you didn't touch keep their values.

Each company lives in its own file under `data/companies/`, so editing one can
never affect another. Past work keeps the context it was generated with — see
below.

## Using the tools

1. Start at **Marketing Context** and fill it in. Everything else reads from it.
2. Pick a tool. Each screen tells you what it does, when to use it, what you
   provide, and what you get back.
3. Fill in the short form and generate. It usually takes 10–30 seconds.
4. Read the result, copy it, and check any advisory notices above it.

**Previous Work** keeps every run: pick one from the list on the left to read
the full output again, with the company, tool, and time it was generated. Runs
that need a fact-check or that came back incomplete are labelled in the list.

## Understanding the two advisory notices

Neither one means something broke. Both sit above the output, which stays
readable and usable.

**"Verification required"** (amber) — the claim validator found factual-looking
statements it couldn't trace to your Marketing Context or your brief. It lists
each one. Check them before publishing, or replace them with real figures.

It is deliberately cautious and cannot tell a recommendation from an assertion.
Planning output trips it routinely: *"post twice a week"*, *"a 60/30/10 content
split"*, *"a 12-week timeline"*, or an example price band are all flagged as
numbers even though nobody is claiming them as fact. Treat the list as "look at
these", not "these are wrong". It is a prompt for human judgement, not a
fact-checker — and it can only check what you supplied, so it will never catch
every invention.

**"Output may be incomplete"** (grey) — the model reached its output length
limit and stopped early, so the last section may end mid-sentence. What you can
see is real. Shorten the brief and run it again if you need the rest; the app
will never silently re-request it for you.

## Running the checks

```bash
cd backend && uv run pytest        # backend tests
cd frontend && bunx tsc --noEmit   # type check
cd frontend && bun run lint        # eslint
cd frontend && bun run build       # production build
```

No test ever calls a real model provider. See the testing policy in
[CLAUDE.md](CLAUDE.md).

## First five minutes

1. Open the app and go to **Marketing Context**.
2. Enter a company name, fill in the fields, and hit Save.
3. Go to **Copy Studio**, pick a page type, write a one-line brief, and
   generate.
4. That request went to FastAPI, which loaded `skills/copywriting/SKILL.md`,
   attached your marketing context, called the provider, checked the output for
   unsupported claims, and saved the run.
5. Open **Previous Work** and read it back.

## Project layout

```
frontend/     Next.js app (the UI)
backend/      FastAPI app (the API + skill loading + LLM calls)
skills/       Marketing skills as SKILL.md files
data/         Your saved companies and run history (git-ignored)
docs/         Notes on how things fit together
```

## Where things live

- **Add a field to a form** → `frontend/src/app/<screen>/page.tsx`
- **Change how the prompt is assembled** → `backend/app/prompt.py`
- **Change what counts as an unverified claim** → `backend/app/claims.py`
- **Switch provider or model** → `.env`, then restart the backend
- **Add a provider** → `backend/app/llm.py` (one function + one registry entry)
- **Change a skill's output length** → `backend/app/skills.py`
- **Add a skill and a screen** → `docs/adding-a-skill.md`

See [ARCHITECTURE.md](ARCHITECTURE.md) for how a request flows through the
system, [docs/mvp-skill-mapping.md](docs/mvp-skill-mapping.md) for exactly
which skill each screen uses, and [TODO.md](TODO.md) for what's next.
