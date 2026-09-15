"""Marketing AI backend.

Importing `config` here guarantees `.env` is loaded before any module reads
`os.environ`. Without it, env loading depends on import order — `llm.py` reads
provider settings but has no reason to import `config` itself, so a script
doing `from app import llm` would silently see no configuration at all.
"""

from . import config  # noqa: F401  (imported for its .env loading side effect)
