"""Append-only history log, used to power the Dashboard's recent activity list.

Just a JSON array in a file. At MVP scale (one internal team, local use) this
is plenty — no need for a database.

Each record keeps a **snapshot** of the marketing context used for that
generation. Editing a company's context later must not rewrite what past runs
were actually based on, so the snapshot is copied in at write time rather than
looked up at read time.

Records written before company support existed simply lack the newer fields;
readers tolerate that rather than migrating them.

Appending is a read-modify-write of the whole file, which is the one operation
here that can *lose* data when two requests finish at the same moment: both
read the same list and the second write drops the first record. `DATA_LOCK`
makes the sequence indivisible and `atomic_write_json` makes the write itself
all-or-nothing. Both hold for one backend process, which is the deployment
this MVP supports — see `storage.py`.
"""

import json
import uuid
from datetime import datetime, timezone

from .config import HISTORY_FILE
from .storage import DATA_LOCK, atomic_write_json

MAX_ENTRIES = 200


def _read_all() -> list[dict]:
    if not HISTORY_FILE.exists():
        return []
    try:
        return json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []


def add_entry(
    *,
    skill_id: str,
    screen: str,
    title: str,
    company_id: str = "",
    company_name: str = "",
    inputs: dict[str, str] | None = None,
    output: str = "",
    provider: str = "",
    model: str = "",
    context_snapshot: dict | None = None,
    verification: dict | None = None,
    generation_status: dict | None = None,
) -> dict:
    entry = {
        "id": str(uuid.uuid4()),
        "company_id": company_id,
        "company_name": company_name,
        "skill_id": skill_id,
        "screen": screen,
        "title": title,
        "inputs": inputs or {},
        "output": output,
        "provider": provider,
        "model": model,
        "context_snapshot": context_snapshot or {},
        # The verdict as it stood when this was generated. Never recomputed:
        # re-running the validator later could disagree, and the record should
        # show what the marketer was actually warned about at the time.
        "verification": verification or {},
        # Whether the model ran out of output room on this run. Records written
        # before this existed simply lack the key, and readers default it to
        # "not truncated" rather than migrating the file.
        "generation_status": generation_status or {"truncated": False, "reason": None},
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    with DATA_LOCK:
        entries = _read_all()
        entries.insert(0, entry)
        atomic_write_json(HISTORY_FILE, entries[:MAX_ENTRIES])
    return entry


def list_entries(limit: int = 20, company_id: str | None = None) -> list[dict]:
    entries = _read_all()
    if company_id:
        entries = [e for e in entries if e.get("company_id") == company_id]
    return entries[:limit]
