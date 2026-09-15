# TODO

Ordered roughly by value-per-hour. Nothing here blocks using the app today.

## Next up

- [x] ~~**Save and reopen past outputs.**~~ Done — every run stores its
      output, inputs, provider, model and context snapshot, and the
      **Previous Work** screen reads them back.
- [ ] **Load skill `references/`.** Upstream skills ship deeper reference files
      (frameworks, templates, benchmarks) that this MVP skips. Pulling the
      relevant ones into the prompt would noticeably improve output quality.
      Start with `copywriting/references/copy-frameworks.md`.
- [ ] **Stream the response.** A 20-second wait with a spinner is tolerable;
      watching text appear is much better. Anthropic's SDK supports streaming;
      the frontend would read the response as a stream instead of JSON.
- [ ] **Add the next skill.** Pick whichever the team asks for first — see
      `docs/adding-a-skill.md`. Roughly 30 minutes each. The MVP is
      deliberately six skills; this is a deliberate decision to revisit, not
      an oversight.

- [ ] **Reduce validator false positives on planning output.** Cadences,
      content splits, timelines and example prices are flagged as numeric
      claims. Distinguishing a recommendation from an assertion without
      losing real catches is the hard part — it needs its own pass, and
      probably its own test fixtures drawn from real runs.

## Later

- [ ] **Follow-up turns.** Right now each generation is one-shot. Letting users
      reply ("make it shorter", "more technical") means keeping a conversation
      history per session.
- [ ] **Auto-draft the marketing context.** The `product-marketing` skill can
      draft a first version from a website or README. Currently the Marketing
      Context screen only does manual entry, and that skill isn't actually
      called.
- [ ] **Export to markdown/docx.** Copy-to-clipboard works; a download button
      would help for longer deliverables.
- [x] ~~**A basic test or two.**~~ Done — `backend/tests/test_app.py` covers the
      skill registry/loader, context injection, provider separation, endpoint
      shapes, error codes, and CORS. Run with `cd backend && uv run pytest`.
- [ ] **Frontend tests.** There are none; `tsc` + eslint + `bun run build` are
      the only checks. A couple of component tests around `StudioForm` would
      catch mode-switching regressions.

## If this stops being a single-user local tool

These are the "don't do it yet" items — each is real work that only pays off
once more than one person uses the app at once:

- [ ] Authentication
- [ ] A database instead of JSON files (context and history become per-user)
- [ ] Deployment (Docker, hosting, environment management)
- [ ] Rate limiting and cost tracking per user

## Known limitations

- Only `SKILL.md` is loaded per skill — `references/` files are ignored.
- The claim validator is deterministic and cautious. It flags planning numbers
  (publishing cadence, content splits, timelines, example prices) that are
  recommendations rather than factual claims, and it can only check what you
  supplied — so it will not catch every invention. It is a prompt for human
  review, not a fact-checker.
- Long deliverables can still reach the output-token ceiling. The app now says
  so instead of presenting a partial answer as complete, but it will not
  continue the answer for you.
- No retry if the LLM call fails; the user re-submits. This is deliberate —
  an automatic retry is a second billed call.
- `data/` is git-ignored, so context doesn't sync between machines.
- Changing `.env` requires a backend restart.
- History is capped at 200 records, oldest dropped.
