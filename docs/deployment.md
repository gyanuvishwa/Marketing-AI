# Deployment

Two services, deployed separately:

| Part | Platform | What it is |
|---|---|---|
| Backend | Railway | The FastAPI app, in a container, with a persistent volume |
| Frontend | Vercel | The Next.js app, built once per deploy |

Nothing here is automated. This is the list of things to click, in order.

---

## Why the backend needs a Dockerfile

The rest of this project avoids extra machinery on purpose, so the one
container image deserves an explanation.

The backend's deployable unit is **two sibling directories**, not one:
`backend/` holds the code, and `skills/` — read at runtime by
`skills.load_skill_prompt` — sits beside it at the repository root. Railway's
**Root Directory** setting only pulls down files from the directory you name,
so a service pointed at `backend/` would deploy an app that starts fine,
passes its health check, and then fails every single generation with
`SKILL.md missing`. Building from the repository root fixes that — but the
repository root has no `pyproject.toml`, so no buildpack would detect a Python
project there either.

The `Dockerfile` settles both questions in about twenty lines, uses the
existing `uv` + `pyproject.toml` + `uv.lock` exactly as they are, and changes
nothing about running the app locally. Railway builds it automatically when it
finds one at the root, with **no Root Directory set at all**.

`backend/tests/test_deployment_config.py` pins this: it fails if the
Dockerfile stops copying either directory, or if `.dockerignore` grows a rule
that would empty `skills/`.

---

## Backend — Railway

### Service settings

| Setting | Value |
|---|---|
| Root Directory | **leave empty** (the repository root) |
| Builder | Dockerfile (auto-detected; also pinned in `railway.json`) |
| Build command | none — the `Dockerfile` is the build |
| Start command | none — the image's `CMD` is the single source of truth |
| Health check path | `/api/health` (set in `railway.json`) |
| Replicas | **1** |

The start command baked into the image is:

```
uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1
```

`--workers 1` is not a performance oversight. The JSON store's write lock is
a Python lock, so it only protects a single process — a second worker could
drop a history record. See `backend/app/storage.py`.

Railway enforces the same thing from its side: a service with a volume
attached cannot be scaled to more than one replica. The constraint and the
platform happen to agree.

### Persistent volume

Add a volume to the backend service and mount it at:

```
/data
```

This has to exist. A container's filesystem is rebuilt on every deploy, so
without a volume every company and every past generation disappears the next
time you push. `/data` is where `DATA_DIR` points, and it is the only state
this application has.

The volume starts empty — the app creates what it needs on first write.

### Environment variables

Set these on the Railway service. `PORT` is provided by Railway; don't set it.

| Variable | Value | Why |
|---|---|---|
| `DATA_DIR` | `/data` | The mounted volume. Without it, data is written into the container and lost on deploy. |
| `LLM_PROVIDER` | `gemini` | Named explicitly, so a missing key is a clear error instead of silent mock output. |
| `GEMINI_API_KEY` | *(your key)* | Paste it into Railway's dashboard only. It must never be committed. |
| `GEMINI_MODEL` | `gemini-3.8-flash` | Optional — this is also the built-in default. |
| `FRONTEND_ORIGIN` | `https://<your-app>.vercel.app` | The CORS allowlist. Comma-separated for more than one. No trailing slash. |

Two that you do **not** need to set:

- `SKILLS_DIR` — the image already sets it to `/app/skills`.
- `ANTHROPIC_API_KEY` / `LLM_MODEL` — only for the Anthropic provider.

A note on `LLM_PROVIDER`: leaving it blank makes the app fall back to mock
output, which looks like a working deployment right up until someone reads the
result. Setting it to `gemini` makes a missing key return a 503 that says so.

### Chicken and egg with CORS

`FRONTEND_ORIGIN` needs the Vercel URL, and Vercel's `NEXT_PUBLIC_API_URL`
needs the Railway URL. Neither exists before its service is created, so:

1. Deploy the backend with `FRONTEND_ORIGIN=http://localhost:3000` for now.
2. Copy the Railway public URL.
3. Deploy the frontend with `NEXT_PUBLIC_API_URL` set to that URL.
4. Copy the Vercel URL, set `FRONTEND_ORIGIN` to it on Railway, and redeploy
   the backend.

Step 4 is the one people forget. Until it is done, every request from the
deployed frontend fails as a CORS error in the browser console while the
backend's own logs look perfectly healthy.

---

## Frontend — Vercel

### Project settings

| Setting | Value |
|---|---|
| Root Directory | `frontend` |
| Framework preset | Next.js (auto-detected) |
| Build command | `next build` (auto-detected from `package.json`) |
| Install command | auto-detected — `bun.lock` selects Bun |
| Output directory | auto-detected |

No `vercel.json` is needed, which is why there isn't one.

### Environment variables

| Variable | Value |
|---|---|
| `NEXT_PUBLIC_API_URL` | The Railway backend URL, e.g. `https://marketing-ai-backend.up.railway.app` — no trailing slash |

**`NEXT_PUBLIC_*` values are compiled into the JavaScript the browser
downloads.** Two consequences worth internalising:

- Changing this variable requires a **redeploy**, not a restart. The old value
  is baked into the last build's bundle.
- Never put a secret in a `NEXT_PUBLIC_*` variable. Anyone using the app can
  read it. The Gemini key belongs on Railway and nowhere near the frontend.

---

## Preview deployments

Vercel gives every branch and pull request its own URL. Those URLs are not in
`FRONTEND_ORIGIN`, so a preview build will be blocked by CORS when it calls
the production backend.

That is the correct default — an allowlist that accepted every preview URL
would accept a good deal else besides. If you want a specific preview to work,
add its exact origin to `FRONTEND_ORIGIN` (comma-separated) and redeploy the
backend.

---

## Verifying a deployment

In order, because each step rules out the layer below it:

1. **Backend is up** — `curl https://<railway-url>/api/health` → `{"status":"ok"}`
2. **Skills shipped** — `curl https://<railway-url>/api/skills` lists six
   skills. This only proves the registry; the next step proves the files.
3. **The volume is mounted** — save a company in Marketing Context, redeploy
   the backend, and reload. If the company is still there, `DATA_DIR` is on
   the volume. If it vanished, it is not, and you are one deploy away from
   losing everything.
4. **CORS is right** — open the Vercel URL and load the Dashboard. If it shows
   "Can't reach the server", check the browser console: a CORS message means
   `FRONTEND_ORIGIN`; a 404 or timeout means `NEXT_PUBLIC_API_URL`.
5. **Gemini works** — run one small generation from Copy Studio. If the output
   opens with "Mock mode", `LLM_PROVIDER` is not set to `gemini`.

---

## What this deployment is not

Stated plainly, so nobody discovers it the hard way:

- **No authentication.** Anyone with the URL can use the app and spend the
  Gemini quota. `FRONTEND_ORIGIN` stops other *websites* calling the API from
  a browser; it stops nothing with `curl`.
- **One instance only.** The JSON store cannot be shared between processes.
- **No backups.** The volume is the only copy of the run history. Railway
  volumes can be backed up; nothing here does it for you.

Each of those is a reasonable trade for a small internal MVP, and each is a
reason to move to PostgreSQL and real auth before it becomes anything more.
See `ARCHITECTURE.md`.
