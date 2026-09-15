"""Shared test setup.

Two isolation guards, both autouse, both load-bearing:

1. Provider env vars are cleared, so a run can never make a real, billable
   API call using whatever is in a developer's `.env`.
2. Every storage path is redirected into a temp directory, so a run can never
   read or write the real `data/` folder.

Guard 2 exists because it was learned the hard way: individual tests each
patched the storage paths they knew about, and when a new path was added
(`companies/`, `active-company.json`) those fixtures silently kept writing to
the real data directory. Patching centrally means a new path is covered
everywhere at once — add it to `_STORAGE_ATTRS` and every test is protected.
"""

import pytest

PROVIDER_ENV_VARS = [
    "LLM_PROVIDER",
    "LLM_MODEL",
    "ANTHROPIC_API_KEY",
    "GEMINI_API_KEY",
    "GEMINI_MODEL",
]

# module attribute -> filename inside the temp directory
_STORAGE_ATTRS = {
    "DATA_DIR": "",
    "CONTEXT_JSON_FILE": "product-marketing.json",
    "CONTEXT_FILE": "product-marketing.md",
    "COMPANIES_DIR": "companies",
    "ACTIVE_COMPANY_FILE": "active-company.json",
}


@pytest.fixture(autouse=True)
def isolate_provider_env(monkeypatch):
    """No test sees a real key, whatever is in the developer's .env."""
    for name in PROVIDER_ENV_VARS:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture(autouse=True)
def isolate_data_storage(tmp_path, monkeypatch):
    """No test reads or writes the real data/ directory."""
    from app import context_store, history

    for attr, filename in _STORAGE_ATTRS.items():
        monkeypatch.setattr(context_store, attr, tmp_path / filename if filename else tmp_path)

    monkeypatch.setattr(history, "HISTORY_FILE", tmp_path / "history.json")
    return tmp_path
