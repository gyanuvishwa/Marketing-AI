# CLAUDE.md

Guidance for Claude Code when working in this repository.

## What this is

An internal Marketing AI web app. Next.js frontend, FastAPI backend, and
marketing skills stored as `SKILL.md` files that get used as LLM system
prompts. Read `ARCHITECTURE.md` before making structural changes.

## Commands

```bash
# Backend (port 8000)
cd backend && uv run uvicorn app.main:app --reload

# Frontend (port 3000)
cd frontend && bun run dev

# Add dependencies — use these, not pip or npm
cd backend && uv add <package>
cd frontend && bun add <package>

# Checks — run these before calling a change done
cd backend && uv run pytest          # 255 tests, ~10s
cd frontend && bunx tsc --noEmit     # type check
cd frontend && bun run lint          # eslint
cd frontend && bun run build         # production build
```

Both services must be running for the app to work. The frontend calls the
backend at `NEXT_PUBLIC_API_URL` (defaults to `http://localhost:8000`).

## Real LLM API policy

**Make zero real LLM generation requests unless the user explicitly asks.**

Real Large Language Model API calls are limited and potentially costly. Do not
call `generateContent`, the Anthropic Messages API, or any other provider
generation endpoint while working in this repo — not to check a change, not to
reproduce a bug, not to verify a fix.

Use instead: the mock provider, fixtures, fake provider responses, stored
outputs from previous runs, and deterministic tests.

A real generation may only happen when the user says, in these words:

> "Run the real Gemini acceptance test."

Never automatically retry a failed live provider request.

Real end-to-end generation has already been verified against
`gemini-3.6-flash` for Copy Studio, Customer Research, and Content Studio.
That is considered sufficient proof of provider integration for this MVP — it
does not need re-proving.

## Real LLM API testing policy

The same rule, applied to tests. Never make a real Gemini or Anthropic
generation as part of automated testing.

| Test kind | What it uses |
|---|---|
| Unit tests | mock/fake provider |
| Integration tests | mock/fake provider |
| Frontend tests | mocked backend/provider response |
| Provider error tests | simulated exceptions |
| Max-token / truncation tests | simulated finish reasons |
| Claim-validator tests | static fixtures |
| Regression tests | stored outputs/fixtures |

Two autouse guards in `tests/conftest.py` enforce this: every provider env var
is cleared so the suite cannot make a billable call, and every storage path is
redirected to a temp directory so it cannot touch the real `data/` folder.
Don't remove either.

## Ground rules for this repo

This project is deliberately small. The owner is early in their career and
values being able to read the whole thing. Before adding anything, check it
against these:

- **No new abstractions without at least three real callers.** `StudioForm`
  exists because four screens genuinely needed it. Don't add interfaces,
  factories, or base classes for hypothetical future cases.
- **No authentication, Docker, microservices, or a database.** These were
  ruled out on purpose — see the table in `ARCHITECTURE.md`. If one becomes
  genuinely necessary, discuss it first rather than adding it as part of
  another task.
- **Error handling only at boundaries.** The LLM call and file reads are
  boundaries. Internal function calls are not — don't wrap them in try/except.
- **Comments explain *why*, not *what*.** The existing comments are the
  standard: they justify a decision a reader would otherwise question.

## Where to make common changes

| Change | File |
|---|---|
| Add/edit a form field | `frontend/src/app/<screen>/page.tsx` |
| Change how the prompt is assembled | `backend/app/prompt.py` |
| Change what counts as an unverified claim | `backend/app/claims.py` |
| Change the single-shot runtime rules | `backend/app/prompt.py` (`RUNTIME_DIRECTIVE`) |
| Switch provider or model at runtime | `.env` (`LLM_PROVIDER`, `*_API_KEY`, `*_MODEL`) |
| Add a new LLM provider | `backend/app/llm.py` (one function + one `PROVIDERS` entry) |
| Add a skill | `backend/app/skills.py` + a new page (`docs/adding-a-skill.md`) |
| Change a skill's output length | `backend/app/skills.py` (`max_output_tokens`) |
| Add a sidebar item | `frontend/src/lib/nav.ts` (shows in both the desktop sidebar and the mobile drawer) |
| Change which company a browser is on | `frontend/src/lib/company.tsx` |
| Add a backend endpoint | `backend/app/main.py`, then `frontend/src/lib/api.ts` |
| Change where data or skills live | `backend/app/config.py` (`DATA_DIR`, `SKILLS_DIR`) |
| Change deployment config | `Dockerfile`, `railway.json` (`docs/deployment.md`) |

## Conventions

**Backend**
- One module per concern; they're all small on purpose.
- Pydantic models for request and response bodies.
- `skills.py` is the only place that knows skill ids exist.

**Frontend**
- Every backend call goes through `lib/api.ts`. No bare `fetch` in components.
- Studio screens declare fields and render `<StudioForm />`. They should stay
  near-configuration-only — if a screen needs real logic, that's a signal to
  extend `StudioForm`, not to fork it.
- Field `name` values are sent to the LLM as prompt labels. Write them as
  clear English, not `snake_case` keys.
- Tailwind utility classes only. No CSS modules, no styled-components.

## Tests

`backend/tests/test_app.py` covers the things that break quietly: a skill
whose `SKILL.md` is missing, the marketing context not reaching the prompt,
the mock provider accidentally calling the real one, and CORS.

`test_truncation.py` pins the fix for a real incident: Gemini returned a
partial content plan and the app presented it as complete. It uses fake SDK
response objects — never a request.

`test_tool_flows.py` is the only coverage Campaign Builder has, since it was
never run against a live model. It uses a static campaign-plan fixture.

`tests/conftest.py` has two autouse guards: every provider env var is
cleared (so the suite can never make a real API call), and every storage path
is redirected to a temp directory (so it can never touch the real `data/`
folder). Both were added after real incidents. If you add a new storage path,
add it to `_STORAGE_ATTRS` there.

There are no frontend tests; `tsc`, eslint, and the build are the checks there.

## Gotchas

- `load_skill_prompt` is `@lru_cache`d — editing a `SKILL.md` needs a backend
  restart to take effect.
- `.env` is read once at startup; changing the API key needs a restart too.
  Both the project root and `backend/.env` are read, root taking precedence.
- `DATA_DIR` and `SKILLS_DIR` are blank locally and resolve inside the repo.
  Production sets `DATA_DIR` to a mounted volume — see `docs/deployment.md`.
- `NEXT_PUBLIC_API_URL` is compiled into the browser bundle at build time, so
  changing it needs a frontend **rebuild**, not a restart.
- With no `LLM_PROVIDER` and no keys, `llm.generate` returns mock text rather
  than failing. If output looks like a placeholder, that's why. But a provider
  named in `LLM_PROVIDER` with no key raises instead — mock is the default,
  never a silent fallback.
- Tests clear every provider env var via an autouse fixture in
  `tests/conftest.py`, so the suite can never make a real API call no matter
  what your `.env` says. Don't remove it.
- `uv init` and `create-next-app` both try to create their own `.git`
  directory. There should be exactly one repo, at the project root.

## Other instruction files

`frontend/AGENTS.md` ships with the Next.js 16 scaffold and covers
version-specific API changes. Read it before writing frontend code.

## Skills

`skills/` holds markdown files copied from
[coreyhaines31/marketingskills](https://github.com/coreyhaines31/marketingskills)
(MIT). Don't rewrite them to fit the code — they're upstream content, and
keeping them close to upstream makes updating easy. Only `SKILL.md` is loaded;
`references/` is not (see `TODO.md`).
