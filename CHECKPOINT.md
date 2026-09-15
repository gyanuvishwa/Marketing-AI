# Checkpoint — 2026-09-14

MVP consolidation complete. The app is finished and stable for its intended
scope: one team, one machine, six marketing tools.

## Status

Nothing is half-built. There is no "resume here" step — the next piece of work
is whatever the team decides it wants, not a continuation of this one.

## What is verified, and how

**Against a real model (`gemini-3.6-flash`), already done — do not repeat:**

| Tool | Result |
|---|---|
| Copy Studio | Real generation succeeded |
| Customer Research | Real generation succeeded; claim validator confirmed live |
| Content Studio | Real generation succeeded; revealed the truncation bug |

That is considered sufficient proof of provider integration. Campaign Builder
has never been run against a live model and is covered deterministically
instead.

**Everything else is verified deterministically**, with zero provider calls:

- 226 backend tests (`cd backend && uv run pytest`)
- TypeScript, eslint, and a production build on the frontend

See the **Real LLM API policy** in `CLAUDE.md`. A real generation happens only
when the user explicitly asks for it, in those words.

## What changed in this pass

1. **Fixed the truncation bug.** Gemini returned a partial content plan and the
   app served it as complete. Providers now report whether the model hit its
   ceiling; the response and history carry `generation_status`, and the UI shows
   a plain advisory. The partial text is kept, and nothing is re-requested
   automatically.
2. **Output room is now per skill.** 4,096 tokens for copy-length work, 8,192
   for research, content plans and campaign plans.
3. **Previous Work screen.** Every run was already stored; now it can be read
   back, with the company, tool and time, and its original warnings.
4. **Dropped the eight coming-soon placeholders** and the `/soon` route.
5. **Second redaction gate** at the HTTP boundary, so an error raised outside a
   provider can't carry a key to the browser.
6. **Docs rewritten** to match: `README.md`, `ARCHITECTURE.md`,
   `docs/adding-a-skill.md`, and two permanent policies in `CLAUDE.md`.

## Known behaviour worth remembering

The claim validator is deliberately noisy on planning output. A publishing
cadence, a 60/30/10 content split, a 12-week timeline and an example price band
all get flagged as numeric claims. This is the accepted trade — tuning it down
costs real catches. `TODO.md` tracks it as future work; a test in
`test_tool_flows.py` pins the behaviour so it can't change unnoticed.

## Running it

```bash
cd backend && uv run uvicorn app.main:app --reload    # port 8000
cd frontend && bun run dev                            # port 3000
```

Both must be running. See `README.md`.
