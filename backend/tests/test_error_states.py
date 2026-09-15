"""What the user sees when something goes wrong.

Every failure the app can reach should arrive as a sentence a marketer can act
on — never a traceback, a file path, or a key. The per-provider message wording
lives in test_providers.py; this file covers the gaps around it and the rule
that applies to all of them.
"""

import pytest
from fastapi.testclient import TestClient

from app import context_store, llm
from app.main import app

client = TestClient(app)

FAKE_KEY = "test-key-not-real"


def generate(skill_id="copywriting", screen="copy-studio"):
    return client.post(
        "/api/generate",
        json={"skill_id": skill_id, "screen": screen, "inputs": {"Brief": "hi"}},
    )


# ---- Configuration problems the user can fix -------------------------------


def test_an_invalid_provider_name_is_explained_with_the_valid_options(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gpt-9")

    res = generate()

    assert res.status_code == 503
    detail = res.json()["detail"]
    assert "gpt-9" in detail
    for valid in ("gemini", "anthropic", "mock"):
        assert valid in detail


def test_a_missing_key_names_the_variable_to_set(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")

    res = generate()

    assert res.status_code == 503
    assert "GEMINI_API_KEY" in res.json()["detail"]


def test_no_provider_and_no_key_falls_back_to_mock_rather_than_failing():
    """A fresh clone must run without any configuration at all."""
    res = generate()

    assert res.status_code == 200
    assert "Mock mode" in res.json()["content"]


# ---- Provider failures -----------------------------------------------------


def test_a_provider_server_error_becomes_a_readable_502(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", FAKE_KEY)

    def boom(system, user, tokens):
        raise llm.ProviderError("Gemini is temporarily unavailable (503). Wait a moment.")

    monkeypatch.setitem(llm.PROVIDERS, "gemini", boom)

    res = generate()

    assert res.status_code == 502
    assert "temporarily unavailable" in res.json()["detail"]


def test_an_unexpected_crash_still_returns_a_sentence_not_a_traceback(monkeypatch):
    def boom(system, user, tokens):
        raise ValueError("something deep in the SDK went wrong")

    monkeypatch.setitem(llm.PROVIDERS, "mock", boom)

    res = generate()

    assert res.status_code == 502
    detail = res.json()["detail"]
    assert "Traceback" not in detail
    assert ".py" not in detail


# ---- Unknown things --------------------------------------------------------


def test_an_unknown_skill_is_a_404():
    assert generate(skill_id="not-a-skill").status_code == 404


def test_an_unknown_company_is_a_404_the_ui_can_treat_as_new():
    res = client.post("/api/context/switch", json={"company_name": "Never Saved Ltd"})

    assert res.status_code == 404
    assert "Never Saved Ltd" in res.json()["detail"]


def test_a_company_with_no_name_is_rejected():
    res = client.post("/api/context", json={"company_name": "   "})

    assert res.status_code == 422


# ---- The rule that applies to every error ----------------------------------


@pytest.mark.parametrize(
    "provider,env",
    [
        ("gemini", {"LLM_PROVIDER": "gemini", "GEMINI_API_KEY": FAKE_KEY}),
        ("anthropic", {"LLM_PROVIDER": "anthropic", "ANTHROPIC_API_KEY": FAKE_KEY}),
    ],
)
def test_no_error_response_ever_contains_the_key(provider, env, monkeypatch):
    for name, value in env.items():
        monkeypatch.setenv(name, value)

    def boom(system, user, tokens):
        # A provider error that naively includes the key, as a real SDK might.
        raise llm.ProviderError(f"401 Unauthorized for key {FAKE_KEY}")

    monkeypatch.setitem(llm.PROVIDERS, provider, boom)

    res = generate()

    assert res.status_code == 502
    assert FAKE_KEY not in res.text


def test_saved_context_is_untouched_when_a_generation_fails(monkeypatch):
    """A failed run must not corrupt the company the user set up."""
    saved = context_store.save_context(
        context_store.MarketingContext(company_name="Steady Co", product_description="A thing")
    )

    def boom(system, user, tokens):
        raise llm.ProviderError("nope")

    monkeypatch.setitem(llm.PROVIDERS, "mock", boom)
    assert generate().status_code == 502

    after = context_store.load_context()
    assert after.company_name == "Steady Co"
    assert after.product_description == "A thing"
    assert after.id == saved.id
