"""Generation uses the company on the request, not server-side global state.

The bug this pins down only appears once more than one browser talks to the
same backend. `data/active-company.json` is a single global value: if Browser A
starts a launch plan for Designmind.ai and Browser B switches to Decor Mart
while the model is still generating, a backend that reads the global value gets
Decor Mart's positioning into Designmind.ai's plan — and writes a history
record that claims otherwise.

So every test here is a variation on one question: can anything outside a
request change what that request generates? The answer has to be no.

Nothing here touches a provider: `llm.generate` is replaced with a function
that records the prompt it was handed, and `conftest.py` clears every provider
key and redirects every storage path into a temp directory besides.
"""

import json
import threading

import pytest
from fastapi.testclient import TestClient

from app import context_store, history, llm
from app.main import app

client = TestClient(app)

DECOR_MART = {
    "company_name": "Decor Mart",
    "product_description": "Home decor for homeowners",
    "target_audience": "Homeowners furnishing a first house",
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
    "competitors": "Manual trend reports",
}

# Every screen that can reach an LLM, with the skill behind it. The whole point
# of the change is that none of them is special-cased, so they are all checked.
ALL_GENERATION_PATHS = [
    ("copywriting", "copy-studio"),
    ("copy-editing", "copy-studio"),
    ("customer-research", "customer-research"),
    ("content-strategy", "content-studio"),
    ("launch", "campaign-builder"),
]


@pytest.fixture
def prompts(monkeypatch):
    """Records every system prompt handed to the provider, in order."""
    seen = []

    def fake_generate(system, user, tokens=0):
        seen.append(system)
        return llm.Generation("output")

    monkeypatch.setattr(llm, "generate", fake_generate)
    return seen


def save(company: dict) -> dict:
    res = client.post("/api/context", json=company)
    assert res.status_code == 200
    return res.json()


def generate(company_id=None, skill_id="copywriting", screen="copy-studio", brief="test"):
    body = {"skill_id": skill_id, "screen": screen, "inputs": {"Brief": brief}}
    if company_id is not None:
        body["company_id"] = company_id
    return client.post("/api/generate", json=body)


# ---- Two browsers, two companies -------------------------------------------


def test_each_request_generates_for_the_company_it_names(prompts):
    """1 + 2: A gets Company A, B gets Company B."""
    save(DECOR_MART)
    save(DESIGNMIND)

    assert generate("decor-mart").status_code == 200
    assert generate("designmind-ai").status_code == 200

    assert "Decor Mart" in prompts[0]
    assert "Designmind.ai" in prompts[1]


def test_neither_request_sees_the_other_companys_context(prompts):
    """3 + 4: no leakage in either direction."""
    save(DECOR_MART)
    save(DESIGNMIND)

    generate("decor-mart")
    generate("designmind-ai")

    decor_prompt, designmind_prompt = prompts
    assert "Designmind.ai" not in decor_prompt
    assert "Brands and buyers" not in decor_prompt
    assert "Decor Mart" not in designmind_prompt
    assert "Homeowners furnishing a first house" not in designmind_prompt


def test_the_global_active_company_cannot_override_an_explicit_request(prompts):
    """5: the original race. Another browser switches; this request is unmoved."""
    save(DECOR_MART)
    save(DESIGNMIND)

    # Whatever the global file says...
    context_store.set_active_company("designmind-ai")
    assert context_store.load_context().company_name == "Designmind.ai"

    # ...a request that names Decor Mart gets Decor Mart.
    assert generate("decor-mart").status_code == 200
    assert "Decor Mart" in prompts[0]
    assert "Designmind.ai" not in prompts[0]


def test_two_interleaved_requests_for_different_companies_stay_separate(prompts):
    """The two-browser scenario end to end, with the switch landing mid-flight.

    Browser B switches the global company (and edits its own) while Browser A's
    request is inside the provider call. A's prompt was already built and A's
    snapshot already taken, so neither can move.
    """
    save(DECOR_MART)
    save(DESIGNMIND)
    context_store.set_active_company("decor-mart")

    def switch_midflight(system, user, tokens=0):
        # Exactly what Browser B doing its own thing looks like from here.
        context_store.set_active_company("designmind-ai")
        save({**DESIGNMIND, "tone_of_voice": "Rewritten by the other browser"})
        return llm.Generation("output")

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(llm, "generate", switch_midflight)
        assert generate("decor-mart").status_code == 200

    entry = client.get("/api/history").json()[0]
    assert entry["company_id"] == "decor-mart"
    assert entry["company_name"] == "Decor Mart"
    assert entry["context_snapshot"]["tone_of_voice"] == "Warm"

    # And Browser B's own next request still gets its own (now edited) context.
    assert generate("designmind-ai").status_code == 200
    assert "Rewritten by the other browser" in prompts[0]


# ---- Unknown ids fail loudly -----------------------------------------------


def test_unknown_company_id_is_a_404_not_a_substitution():
    """6: never quietly generate for somebody else."""
    save(DECOR_MART)

    res = generate("no-such-company")
    assert res.status_code == 404
    assert "no-such-company" in res.json()["detail"]


def test_unknown_company_id_does_not_fall_back_to_the_active_company(prompts):
    save(DECOR_MART)
    context_store.set_active_company("decor-mart")

    assert generate("no-such-company").status_code == 404
    assert prompts == []  # the provider was never reached
    assert client.get("/api/history").json() == []  # and nothing was logged


def test_a_path_shaped_company_id_cannot_escape_the_companies_directory():
    save(DECOR_MART)
    assert generate("../../etc/passwd").status_code == 404


def test_omitting_company_id_still_works_for_an_older_client(prompts):
    """The field is optional, so a client written before this change is fine."""
    save(DECOR_MART)
    assert generate(None).status_code == 200
    assert "Decor Mart" in prompts[0]


# ---- Every screen, not just the first one ----------------------------------


@pytest.mark.parametrize("skill_id,screen", ALL_GENERATION_PATHS)
def test_every_generation_path_is_request_scoped(skill_id, screen, prompts):
    """7-11: Copy Write, Copy Edit, Research, Content, Campaign."""
    save(DECOR_MART)
    save(DESIGNMIND)
    context_store.set_active_company("designmind-ai")  # the wrong one, globally

    assert generate("decor-mart", skill_id, screen).status_code == 200

    assert "Decor Mart" in prompts[0]
    assert "Premium looks, accessible prices" in prompts[0]
    assert "Designmind.ai" not in prompts[0]


@pytest.mark.parametrize("skill_id,screen", ALL_GENERATION_PATHS)
def test_every_generation_path_records_the_requested_company(skill_id, screen, prompts):
    save(DECOR_MART)
    save(DESIGNMIND)

    res = generate("decor-mart", skill_id, screen)
    assert res.json()["company_id"] == "decor-mart"
    assert res.json()["company_name"] == "Decor Mart"

    entry = client.get("/api/history").json()[0]
    assert entry["company_id"] == "decor-mart"
    assert entry["screen"] == screen


# ---- History ---------------------------------------------------------------


def test_history_stores_the_requested_company_not_the_active_one(prompts):
    """12."""
    save(DECOR_MART)
    save(DESIGNMIND)
    context_store.set_active_company("designmind-ai")

    generate("decor-mart")

    entry = client.get("/api/history").json()[0]
    assert entry["company_id"] == "decor-mart"
    assert entry["company_name"] == "Decor Mart"


def test_context_snapshot_matches_the_context_the_model_was_given(prompts):
    """13: the record and the prompt describe the same company, field for field."""
    save(DECOR_MART)
    save(DESIGNMIND)

    generate("designmind-ai")

    snapshot = client.get("/api/history").json()[0]["context_snapshot"]
    system_prompt = prompts[0]

    assert snapshot["id"] == "designmind-ai"
    for field in context_store.CONTEXT_FIELDS:
        assert snapshot[field] == DESIGNMIND[field]
        assert snapshot[field] in system_prompt


def test_editing_the_company_after_the_run_does_not_rewrite_the_snapshot(prompts):
    save(DECOR_MART)
    generate("decor-mart")
    save({**DECOR_MART, "tone_of_voice": "Changed tomorrow"})

    entry = client.get("/api/history").json()[0]
    assert entry["context_snapshot"]["tone_of_voice"] == "Warm"


def test_history_written_before_this_change_still_loads(isolate_data_storage):
    """14: records with no company_id, verification or generation_status."""
    legacy = [
        {
            "id": "old-1",
            "skill_id": "copywriting",
            "screen": "copy-studio",
            "title": "An older run",
            "output": "# Hero\n\nSome copy.",
            "created_at": "2026-01-01T00:00:00+00:00",
        }
    ]
    history.HISTORY_FILE.write_text(json.dumps(legacy), encoding="utf-8")

    entries = client.get("/api/history").json()
    assert len(entries) == 1
    assert entries[0]["title"] == "An older run"


def test_a_new_run_appends_to_older_history_without_dropping_it(prompts):
    history.HISTORY_FILE.write_text(
        json.dumps([{"id": "old-1", "title": "An older run", "screen": "copy-studio"}]),
        encoding="utf-8",
    )
    save(DECOR_MART)
    generate("decor-mart")

    titles = [e.get("title") for e in client.get("/api/history").json()]
    assert "An older run" in titles
    assert len(titles) == 2


# ---- Isolation, restated as a test -----------------------------------------


def test_tests_never_touch_the_real_data_directory(isolate_data_storage, prompts):
    """15: the conftest guards are doing their job for this module too."""
    from app import config

    save(DECOR_MART)
    generate("decor-mart")

    assert isolate_data_storage in history.HISTORY_FILE.parents
    assert isolate_data_storage in context_store.COMPANIES_DIR.parents
    assert config.DATA_DIR not in history.HISTORY_FILE.parents


def test_no_provider_call_is_made(monkeypatch):
    """16: reaching a real provider is an assertion failure, not a bill."""
    for name in ("_gemini_generate", "_anthropic_generate"):
        monkeypatch.setattr(
            llm,
            name,
            lambda *a, **k: pytest.fail("a real provider function was called"),
        )
    save(DECOR_MART)

    assert generate("decor-mart").status_code == 200
    assert "Mock mode" in client.get("/api/history").json()[0]["output"]


# ---- JSON concurrency ------------------------------------------------------


def test_concurrent_history_writes_do_not_lose_records():
    """17: the read-modify-write that the lock in storage.py exists to protect.

    Without it, two threads read the same list and the second write silently
    drops the first record. Twenty threads is enough to fail reliably on the
    unguarded version.
    """
    threads = [
        threading.Thread(
            target=history.add_entry,
            kwargs={"skill_id": "copywriting", "screen": "copy-studio", "title": f"run-{i}"},
        )
        for i in range(20)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    titles = {e["title"] for e in history.list_entries(limit=50)}
    assert titles == {f"run-{i}" for i in range(20)}


def test_concurrent_generations_for_different_companies_all_get_logged(prompts):
    save(DECOR_MART)
    save(DESIGNMIND)

    results = {}

    def run(company_id):
        results[company_id] = generate(company_id, brief=company_id).json()

    threads = [threading.Thread(target=run, args=(c,)) for c in ("decor-mart", "designmind-ai")]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert results["decor-mart"]["company_name"] == "Decor Mart"
    assert results["designmind-ai"]["company_name"] == "Designmind.ai"

    logged = {e["company_id"]: e for e in client.get("/api/history").json()}
    assert set(logged) == {"decor-mart", "designmind-ai"}
    assert logged["decor-mart"]["context_snapshot"]["tone_of_voice"] == "Warm"
    assert logged["designmind-ai"]["context_snapshot"]["tone_of_voice"] == "Technical"


def test_a_history_write_leaves_no_partial_file_behind():
    """Atomic replace: the directory holds the file, not a half-written temp."""
    history.add_entry(skill_id="copywriting", screen="copy-studio", title="run")

    siblings = list(history.HISTORY_FILE.parent.iterdir())
    assert [p.name for p in siblings if p.suffix == ".tmp"] == []
    json.loads(history.HISTORY_FILE.read_text(encoding="utf-8"))  # parses


def test_a_failed_write_leaves_the_previous_file_intact(monkeypatch):
    history.add_entry(skill_id="copywriting", screen="copy-studio", title="first")
    before = history.HISTORY_FILE.read_text(encoding="utf-8")

    monkeypatch.setattr("os.replace", lambda *a: (_ for _ in ()).throw(OSError("disk full")))
    with pytest.raises(OSError):
        history.add_entry(skill_id="copywriting", screen="copy-studio", title="second")

    assert history.HISTORY_FILE.read_text(encoding="utf-8") == before
