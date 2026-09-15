"""Multi-company context: switching, isolation, and history snapshots.

The Company Name field is the switch, so the risks worth testing are all about
crossing wires: loading the wrong company, one company's save clobbering
another's fields, a tool reading a stale context, or a context edit rewriting
what past generations were based on.
"""

import json

import pytest
from fastapi.testclient import TestClient

from app import context_store, history, llm
from app.main import app

client = TestClient(app)

DECOR_MART = {
    "company_name": "Decor Mart",
    "product_description": "Home decor for homeowners",
    "target_audience": "Homeowners",
    "key_differentiators": "Premium looks, accessible prices",
    "tone_of_voice": "Warm",
    "competitors": "Big box retailers",
}

DESIGNMIND = {
    "company_name": "Designmind.ai",
    "product_description": "Trend analysis for decor brands",
    "target_audience": "Brands and buyers",
    "key_differentiators": "Everything in one place",
    "tone_of_voice": "Technical",
    "competitors": "None",
}


@pytest.fixture(autouse=True)
def temp_data(tmp_path, monkeypatch):
    """Every test gets an empty data directory."""
    monkeypatch.setattr(context_store, "DATA_DIR", tmp_path)
    monkeypatch.setattr(context_store, "CONTEXT_JSON_FILE", tmp_path / "product-marketing.json")
    monkeypatch.setattr(context_store, "CONTEXT_FILE", tmp_path / "product-marketing.md")
    monkeypatch.setattr(context_store, "COMPANIES_DIR", tmp_path / "companies")
    monkeypatch.setattr(context_store, "ACTIVE_COMPANY_FILE", tmp_path / "active-company.json")
    monkeypatch.setattr(history, "HISTORY_FILE", tmp_path / "history.json")
    return tmp_path


@pytest.fixture
def captured(monkeypatch):
    seen = {}
    monkeypatch.setattr(
        llm,
        "generate",
        lambda system, user, tokens=0: seen.update(system=system, user=user)
        or llm.Generation("output"),
    )
    return seen


def save(company: dict):
    res = client.post("/api/context", json=company)
    assert res.status_code == 200
    return res.json()


def switch(name: str):
    return client.post("/api/context/switch", json={"company_name": name})


def generate(skill_id="copywriting", screen="copy-studio"):
    return client.post(
        "/api/generate",
        json={"skill_id": skill_id, "screen": screen, "inputs": {"Brief": "test"}},
    )


# ---- Loading and switching -------------------------------------------------


def test_existing_company_loads_its_own_context():
    save(DECOR_MART)
    loaded = switch("Decor Mart").json()

    assert loaded["company_name"] == "Decor Mart"
    assert loaded["target_audience"] == "Homeowners"
    assert loaded["tone_of_voice"] == "Warm"


def test_switching_companies_loads_the_right_saved_fields():
    save(DECOR_MART)
    save(DESIGNMIND)

    assert switch("Decor Mart").json()["target_audience"] == "Homeowners"
    assert switch("Designmind.ai").json()["target_audience"] == "Brands and buyers"


def test_switching_back_restores_the_earlier_context():
    save(DECOR_MART)
    save(DESIGNMIND)

    switch("Decor Mart")
    assert client.get("/api/context").json()["company_name"] == "Decor Mart"

    switch("Designmind.ai")
    assert client.get("/api/context").json()["company_name"] == "Designmind.ai"

    switch("Decor Mart")
    assert client.get("/api/context").json()["tone_of_voice"] == "Warm"


def test_unknown_company_name_is_a_404_so_the_ui_can_offer_blank_fields():
    save(DECOR_MART)
    res = switch("NewBrandXYZ")
    assert res.status_code == 404
    assert "NewBrandXYZ" in res.json()["detail"]


def test_company_list_contains_every_saved_company():
    save(DECOR_MART)
    save(DESIGNMIND)

    names = [c["company_name"] for c in client.get("/api/companies").json()]
    assert sorted(names) == ["Decor Mart", "Designmind.ai"]


# ---- Isolation -------------------------------------------------------------


def test_editing_one_company_does_not_affect_another():
    save(DECOR_MART)
    save(DESIGNMIND)

    save({**DECOR_MART, "tone_of_voice": "Warm, modern, and premium"})

    assert switch("Designmind.ai").json()["tone_of_voice"] == "Technical"
    assert switch("Decor Mart").json()["tone_of_voice"] == "Warm, modern, and premium"


def test_editing_one_field_preserves_the_others():
    save(DECOR_MART)
    save({**DECOR_MART, "tone_of_voice": "Warm, modern, and premium"})

    ctx = switch("Decor Mart").json()
    assert ctx["tone_of_voice"] == "Warm, modern, and premium"
    assert ctx["product_description"] == DECOR_MART["product_description"]
    assert ctx["target_audience"] == DECOR_MART["target_audience"]
    assert ctx["competitors"] == DECOR_MART["competitors"]


def test_each_company_is_stored_in_its_own_file(temp_data):
    save(DECOR_MART)
    save(DESIGNMIND)

    files = sorted(p.name for p in (temp_data / "companies").iterdir())
    assert files == ["decor-mart.json", "designmind-ai.json"]


def test_saving_a_new_company_persists_it_and_makes_it_active():
    save(DECOR_MART)
    save({**DESIGNMIND, "company_name": "NewBrandXYZ"})

    assert client.get("/api/context").json()["company_name"] == "NewBrandXYZ"
    assert "NewBrandXYZ" in [c["company_name"] for c in client.get("/api/companies").json()]


def test_company_name_is_required():
    assert client.post("/api/context", json={**DECOR_MART, "company_name": "  "}).status_code == 422


def test_company_ids_are_safe_slugs_not_raw_names():
    assert context_store.slugify("Decor Mart") == "decor-mart"
    assert context_store.slugify("Designmind.ai") == "designmind-ai"
    # A name that would otherwise escape the data directory.
    assert "/" not in context_store.slugify("../../etc/passwd")
    assert ".." not in context_store.slugify("../../etc/passwd")


# ---- Tools use the active company ------------------------------------------


@pytest.mark.parametrize(
    "skill_id,screen",
    [
        ("copywriting", "copy-studio"),
        ("customer-research", "customer-research"),
        ("content-strategy", "content-studio"),
        ("launch", "campaign-builder"),
    ],
)
def test_every_tool_uses_the_active_company_context(skill_id, screen, captured):
    save(DECOR_MART)
    save(DESIGNMIND)
    switch("Decor Mart")

    assert generate(skill_id, screen).status_code == 200

    system = captured["system"]
    assert "Decor Mart" in system
    assert "Homeowners" in system
    assert "Designmind.ai" not in system  # no leakage from the other company


def test_switching_company_changes_what_the_next_generation_sees(captured):
    save(DECOR_MART)
    save(DESIGNMIND)

    switch("Decor Mart")
    generate()
    assert "Decor Mart" in captured["system"]

    switch("Designmind.ai")
    generate()
    assert "Designmind.ai" in captured["system"]
    assert "Decor Mart" not in captured["system"]


# ---- History ---------------------------------------------------------------


def test_history_records_the_company_that_produced_it(captured):
    save(DECOR_MART)
    generate()

    entry = client.get("/api/history").json()[0]
    assert entry["company_id"] == "decor-mart"
    assert entry["company_name"] == "Decor Mart"


def test_history_records_the_context_snapshot_and_provider(captured):
    save(DECOR_MART)
    generate()

    entry = client.get("/api/history").json()[0]
    assert entry["context_snapshot"]["tone_of_voice"] == "Warm"
    assert entry["output"] == "output"
    assert entry["inputs"] == {"Brief": "test"}
    assert entry["provider"] == "mock"
    assert entry["model"] == "n/a"


def test_editing_context_later_does_not_rewrite_old_history(captured):
    save(DECOR_MART)
    generate()

    # The exact scenario from the requirement: Brand Voice changes tomorrow.
    save({**DECOR_MART, "tone_of_voice": "Warm and premium"})

    entry = client.get("/api/history").json()[0]
    assert entry["context_snapshot"]["tone_of_voice"] == "Warm"
    assert client.get("/api/context").json()["tone_of_voice"] == "Warm and premium"


def test_history_keeps_each_company_run_separate(captured):
    save(DECOR_MART)
    generate()
    save(DESIGNMIND)
    generate()

    entries = client.get("/api/history").json()
    assert entries[0]["company_name"] == "Designmind.ai"
    assert entries[1]["company_name"] == "Decor Mart"
    assert entries[1]["context_snapshot"]["target_audience"] == "Homeowners"


# ---- Migration -------------------------------------------------------------


def test_legacy_single_context_migrates_without_data_loss(temp_data):
    legacy = {**DECOR_MART, "updated_at": "2026-01-01T00:00:00+00:00"}
    (temp_data / "product-marketing.json").write_text(json.dumps(legacy), encoding="utf-8")

    ctx = client.get("/api/context").json()

    assert ctx["company_name"] == "Decor Mart"
    assert ctx["target_audience"] == "Homeowners"
    assert (temp_data / "companies" / "decor-mart.json").exists()
    # The original file is a backup, not something to delete.
    assert (temp_data / "product-marketing.json").exists()


def test_migration_runs_once_and_does_not_clobber_later_edits(temp_data):
    legacy = {**DECOR_MART, "updated_at": "2026-01-01T00:00:00+00:00"}
    (temp_data / "product-marketing.json").write_text(json.dumps(legacy), encoding="utf-8")

    client.get("/api/context")  # triggers migration
    save({**DECOR_MART, "tone_of_voice": "Changed after migration"})
    client.get("/api/context")  # must not re-migrate over the edit

    assert client.get("/api/context").json()["tone_of_voice"] == "Changed after migration"


def test_no_context_at_all_returns_blank_rather_than_failing():
    assert client.get("/api/context").json()["company_name"] == ""
