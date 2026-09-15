# Backend container image (Railway builds this; the frontend deploys separately).
#
# Why a Dockerfile, when the rest of this project deliberately avoids extra
# machinery: the backend's deployable unit is two sibling directories, not one.
# `backend/` holds the code, and `skills/` — read at runtime by
# `skills.load_skill_prompt` — sits next to it at the repository root. Railway's
# Root Directory setting only pulls down files from the directory you name, so
# pointing a service at `backend/` would deploy an app whose every generation
# fails with "SKILL.md missing". Building from the repository root fixes that,
# but the root has no `pyproject.toml` for a buildpack to detect, so nothing
# would auto-detect Python either.
#
# A Dockerfile settles both questions in one file and changes nothing about how
# the project is laid out or how it runs locally. Railway builds it
# automatically when it finds one at the root, with no Root Directory set.

FROM python:3.12-slim-bookworm

# The documented way to get uv into an image. Pinned, because "latest" turning
# into a breaking release on a Tuesday is not a debugging session anyone wants.
COPY --from=ghcr.io/astral-sh/uv:0.11.32 /uv /uvx /bin/

# Compile to bytecode so the first request after a deploy isn't the slow one,
# and copy rather than hardlink because the cache and the target are on
# different filesystems in most builders.
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Dependencies before source, so editing a Python file doesn't reinstall 49
# packages. `--locked` fails the build if uv.lock has drifted from
# pyproject.toml rather than quietly resolving something different; `--no-dev`
# leaves pytest and httpx out of the runtime image.
COPY backend/pyproject.toml backend/uv.lock backend/.python-version ./backend/
WORKDIR /app/backend
RUN uv sync --locked --no-dev

WORKDIR /app
COPY backend/ ./backend/
COPY skills/ ./skills/

# Both are read by app/config.py. SKILLS_DIR is fixed by this image's layout;
# DATA_DIR is where the Railway volume gets mounted, and is the one thing that
# must survive a redeploy.
ENV SKILLS_DIR=/app/skills \
    DATA_DIR=/data \
    PATH="/app/backend/.venv/bin:$PATH"

WORKDIR /app/backend

# Railway assigns $PORT; the fallback keeps `docker run -p 8000:8000` working.
# One worker on purpose — the JSON store's lock is process-local, so a second
# worker could lose a history record (see backend/app/storage.py).
EXPOSE 8000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
