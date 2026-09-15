"""Safe writes for the JSON files under `data/`.

Everything this app persists is a whole file rewritten at once. That is fine
until two browsers use the deployed app at the same time, at which point the
plain `path.write_text(...)` this started with has two failure modes:

1. **A torn file.** A write is not atomic. If the process is interrupted (or a
   reader opens the file) partway through, what lands on disk is half a JSON
   document, and every later read fails to parse it. `atomic_write_text` writes
   to a temp file in the same directory and then `os.replace`s it, which is
   atomic on both Windows and POSIX — a reader sees either the old file or the
   new one, never a half-written one.

2. **A lost update.** `history.add_entry` reads the list, prepends, and writes
   it back. Two requests finishing at the same moment both read the same list
   and the second write drops the first record. Atomic writes do not help here
   — the fix is to make read-modify-write one indivisible step, which is what
   `DATA_LOCK` is for.

One lock for all of `data/`, not one per file: the files are small, writes take
microseconds, and a single lock is impossible to get wrong by forgetting which
one guards what.

Scope, stated plainly: this protects **one backend process**. A Python lock is
process-local, so two uvicorn workers (or two machines behind a load balancer)
could still lose a history record. That is an accepted limit of the JSON store
— see `ARCHITECTURE.md`.
"""

import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Any

# Held across a read-modify-write of any file in data/. Reentrant so a guarded
# function can call another one without deadlocking itself.
DATA_LOCK = threading.RLock()


def atomic_write_text(path: Path, text: str) -> None:
    """Replace `path`'s contents in one step, or leave the old file intact."""
    path.parent.mkdir(parents=True, exist_ok=True)

    # Same directory as the target, because os.replace is only atomic within a
    # filesystem and a temp dir may well be on another one.
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def atomic_write_json(path: Path, data: Any) -> None:
    atomic_write_text(path, json.dumps(data, indent=2))
