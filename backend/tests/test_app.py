"""Tests for the Marketing AI backend.

These cover the things that would quietly break the app: a skill whose file
is missing, the marketing context not reaching the prompt, or an endpoint
changing shape.

Every test that writes data is redirected to a temp directory, so running the
suite never touches your real `data/` folder.
"""

import json

import pytest
from fastapi.testclient import TestClient

from app import context_store, history, llm
from app.main import app
from app.skills import (
    SKILL_REGISTRY,
    SkillDef,
    SkillNotFoundError,
    SkillStatus,
    SkillUnavailableError,
    get_skill,
    load_skill_prompt,
)

client = TestClient(app)

AVAILABLE_SKILL_IDS = [
    skill_id
    for skill_id, skill in SKILL_REGISTRY.items()
    if skill.status is SkillStatus.AVAILABLE
]


@pytest.fixture
def temp_data(tmp_path, monkeypatch):
    """Point the context and history files at a temp dir for one test."""
    monkeypatch.setattr(context_store, "CONTEXT_JSON_FILE", tmp_path / "product-marketing.json")
    monkeypatch.setattr(context_store, "CONTEXT_FILE", tmp_path / "product-marketing.md")
    monkeypatch.setattr(history, "HISTORY_FILE", tmp_path / "history.json")
    return tmp_path


@pytest.fixture
def no_api_key(monkeypatch):
    """Force the mock provider, so tests never make a real API call."""
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)


# ---- Skill registry and loader --------------------------------------------


def test_every_available_skill_has_a_readable_skill_file():
    for skill_id in AVAILABLE_SKILL_IDS:
        prompt = load_skill_prompt(skill_id)
        assert len(prompt) > 500, f"{skill_id} SKILL.md looks empty or truncated"
        assert prompt.lstrip().startswith("---"), f"{skill_id} is missing YAML frontmatter"


def test_every_screen_maps_to_the_intended_skill():
    """Guards the mapping the UI depends on. Update this if a screen changes."""
    expected = {
        "product-marketing": "marketing-context",
        "copywriting": "copy-studio",
        "copy-editing": "copy-studio",
        "customer-research": "customer-research",
        "content-strategy": "content-studio",
        "launch": "campaign-builder",
    }
    for skill_id, screen in expected.items():
        assert get_skill(skill_id).screen == screen


def test_every_registered_skill_is_available_and_has_a_folder():
    """The MVP advertises only what it can actually run."""
    for skill in SKILL_REGISTRY.values():
        assert skill.status is SkillStatus.AVAILABLE, f"{skill.id} is not runnable"
        assert skill.folder, f"{skill.id} has no SKILL.md folder"


def test_unknown_skill_raises():
    with pytest.raises(SkillNotFoundError):
        get_skill("does-not-exist")


def test_a_skill_without_its_file_cannot_be_loaded(monkeypatch):
    """A registry entry pointing at a missing SKILL.md must fail loudly."""
    broken = SkillDef(
        id="ghost",
        name="Ghost",
        description="Points at a folder that does not exist.",
        screen="ghost",
        status=SkillStatus.AVAILABLE,
        folder="no-such-skill-folder",
    )
    monkeypatch.setitem(SKILL_REGISTRY, "ghost", broken)
    load_skill_prompt.cache_clear()

    with pytest.raises(SkillUnavailableError):
        load_skill_prompt("ghost")

    load_skill_prompt.cache_clear()


# ---- Marketing context -----------------------------------------------------


def test_context_round_trips_through_the_api(temp_data):
    payload = {
        "company_name": "Test Co",
        "product_description": "A thing",
        "target_audience": "People",
        "key_differentiators": "It works",
        "tone_of_voice": "Plain",
        "competitors": "Nobody",
    }
    assert client.post("/api/context", json=payload).status_code == 200

    fetched = client.get("/api/context").json()
    assert fetched["company_name"] == "Test Co"
    assert fetched["updated_at"]

    # The markdown artifact the skills expect should be written too.
    assert "Test Co" in (temp_data / "product-marketing.md").read_text(encoding="utf-8")


def test_context_is_empty_when_nothing_is_saved(temp_data):
    assert client.get("/api/context").json()["company_name"] == ""


def test_context_prompt_block_is_empty_without_saved_context(temp_data):
    assert context_store.context_as_prompt_block() == ""


def test_context_prompt_block_contains_saved_values(temp_data):
    context_store.save_context(context_store.MarketingContext(company_name="Nimbus"))
    block = context_store.context_as_prompt_block()
    assert "Nimbus" in block
    assert "Product Marketing Context" in block


# ---- LLM provider ----------------------------------------------------------


def test_mock_provider_is_used_when_no_api_key_is_set(no_api_key):
    assert "Mock mode" in llm.generate("system", "user").text


def test_mock_provider_does_not_touch_the_real_provider(no_api_key, monkeypatch):
    """The mock path must not construct an Anthropic client."""

    def explode(*args, **kwargs):
        raise AssertionError("real provider was called in mock mode")

    monkeypatch.setattr(llm, "_anthropic_generate", explode)
    assert "Mock mode" in llm.generate("system", "user").text


def test_provider_errors_become_a_readable_502(temp_data, monkeypatch):
    def explode(system_prompt, user_prompt, max_output_tokens=0):
        raise RuntimeError("rate limited")

    monkeypatch.setattr(llm, "generate", explode)

    res = client.post(
        "/api/generate",
        json={"skill_id": "copywriting", "screen": "copy-studio", "inputs": {"Brief": "hi"}},
    )
    assert res.status_code == 502
    assert "rate limited" in res.json()["detail"]


# ---- Endpoints -------------------------------------------------------------


def test_health():
    assert client.get("/api/health").json() == {"status": "ok"}


def test_skills_endpoint_lists_only_runnable_skills():
    skills = client.get("/api/skills").json()
    assert {s["status"] for s in skills} == {"available"}
    assert {s["id"] for s in skills} == set(AVAILABLE_SKILL_IDS)
    assert len(skills) == len(SKILL_REGISTRY)


def test_generate_returns_content_and_logs_history(temp_data, no_api_key):
    res = client.post(
        "/api/generate",
        json={
            "skill_id": "copywriting",
            "screen": "copy-studio",
            "inputs": {"Page type": "Homepage", "Brief": "Write a hero"},
        },
    )
    assert res.status_code == 200

    body = res.json()
    assert body["skill_id"] == "copywriting"
    assert body["content"]
    assert body["title"].startswith("Write New Copy")

    logged = json.loads((temp_data / "history.json").read_text(encoding="utf-8"))
    assert logged[0]["id"] == body["id"]

    assert client.get("/api/history").json()[0]["skill_id"] == "copywriting"


def test_generate_injects_marketing_context_into_the_system_prompt(temp_data, no_api_key, monkeypatch):
    context_store.save_context(context_store.MarketingContext(company_name="Nimbus Analytics"))

    captured = {}

    def capture(system_prompt, user_prompt, max_output_tokens=0):
        captured["system"] = system_prompt
        captured["user"] = user_prompt
        return llm.Generation("ok")

    monkeypatch.setattr(llm, "generate", capture)

    client.post(
        "/api/generate",
        json={"skill_id": "launch", "screen": "campaign-builder", "inputs": {"Brief": "Launch it"}},
    )

    assert "Nimbus Analytics" in captured["system"]
    assert "Launch Strategy" in captured["system"]  # the skill file itself
    # The user message carries the form data plus the output requirements block
    # (see app/prompt.py), so match the task rather than the whole string.
    assert "**Brief:**\nLaunch it" in captured["user"]


def test_generate_rejects_unknown_skill():
    res = client.post("/api/generate", json={"skill_id": "nope", "screen": "x", "inputs": {}})
    assert res.status_code == 404


def test_generate_rejects_a_retired_skill_id():
    """Ids that used to exist (seo, ads, pricing...) are now unknown, not 409."""
    for retired in ("seo", "ads", "cro", "analytics", "pricing", "email", "referral", "churn"):
        res = client.post(
            "/api/generate", json={"skill_id": retired, "screen": retired, "inputs": {}}
        )
        assert res.status_code == 404, retired


def test_empty_inputs_still_produce_a_prompt(temp_data, no_api_key):
    res = client.post(
        "/api/generate",
        json={"skill_id": "copywriting", "screen": "copy-studio", "inputs": {"Brief": "   "}},
    )
    assert res.status_code == 200


# ---- CORS ------------------------------------------------------------------


def test_cors_allows_the_frontend_origin():
    res = client.get("/api/skills", headers={"Origin": "http://localhost:3000"})
    assert res.headers["access-control-allow-origin"] == "http://localhost:3000"


def test_cors_preflight_allows_post():
    res = client.options(
        "/api/generate",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert res.status_code == 200
    assert res.headers["access-control-allow-origin"] == "http://localhost:3000"


def test_cors_blocks_an_unknown_origin():
    res = client.get("/api/skills", headers={"Origin": "http://evil.example.com"})
    assert "access-control-allow-origin" not in res.headers
