"""Central place for paths and settings.

Keeping this in one small file (instead of scattering `Path(...)` calls
everywhere) means there is exactly one spot to look at if a file ever needs
to move — which is exactly what deployment needed.

Two directories are resolved here, and both can be pointed elsewhere by an
environment variable:

    DATA_DIR    where companies, history and the markdown artifact are written
    SKILLS_DIR  where the `SKILL.md` files are read from

Locally neither is set and both resolve inside the repository, so nothing
about `uv run uvicorn` changes. In production `DATA_DIR` points at a mounted
volume, because a container's own filesystem is thrown away on every deploy
and taking the run history with it is not an option.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

# backend/app/config.py -> backend/app -> backend -> project root
BASE_DIR = Path(__file__).resolve().parent.parent.parent
BACKEND_DIR = Path(__file__).resolve().parent.parent

# The project root is the canonical location for .env. backend/.env is also
# read as a fallback, because that is the other place people reasonably put it
# and a key in the "wrong" file failing silently is a miserable way to spend an
# afternoon. Root wins: load_dotenv does not overwrite values already set.
# Neither file exists in production — the platform injects real env vars, and
# load_dotenv leaves those alone.
load_dotenv(BASE_DIR / ".env")
load_dotenv(BACKEND_DIR / ".env")


def dir_from_env(name: str, default: Path) -> Path:
    """An absolute directory from the environment, or the in-repo default.

    Blank counts as unset, so an empty variable in a deployment dashboard
    falls back to the default instead of resolving to the process's current
    working directory — which is rarely what anyone meant.
    """
    value = os.environ.get(name, "").strip()
    return Path(value).expanduser().resolve() if value else default


SKILLS_DIR = dir_from_env("SKILLS_DIR", BASE_DIR / "skills")
DATA_DIR = dir_from_env("DATA_DIR", BASE_DIR / "data")

CONTEXT_FILE = DATA_DIR / "product-marketing.md"
HISTORY_FILE = DATA_DIR / "history.json"

# A mounted volume starts empty, so the first write has to be able to create
# what it needs.
DATA_DIR.mkdir(parents=True, exist_ok=True)
