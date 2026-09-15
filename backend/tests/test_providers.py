"""Provider selection and failure handling.

No test here makes a network call: the real provider functions are replaced
with fakes, so what's under test is the dispatcher's routing and the error
translation — not Gemini or Anthropic themselves.
"""

import pytest
from fastapi.testclient import TestClient

from app import context_store, history, llm
from app.main import app

client = TestClient(app)

FAKE_GEMINI_KEY = "test-gemini-key-not-real"
FAKE_ANTHROPIC_KEY = "test-anthropic-key-not-real"


@pytest.fixture
def temp_data(tmp_path, monkeypatch):
    monkeypatch.setattr(context_store, "CONTEXT_JSON_FILE", tmp_path / "product-marketing.json")
    monkeypatch.setattr(context_store, "CONTEXT_FILE", tmp_path / "product-marketing.md")
    monkeypatch.setattr(history, "HISTORY_FILE", tmp_path / "history.json")
    return tmp_path


@pytest.fixture
def record_calls(monkeypatch):
    """Replace every real provider so routing can be observed safely."""
    calls = []

    for name in ("gemini", "anthropic"):
        monkeypatch.setitem(
            llm.PROVIDERS,
            name,
            lambda system, user, tokens, _n=name: (
                calls.append((_n, system, user, tokens)) or llm.Generation(f"{_n} output")
            ),
        )
    return calls


# ---- Selection -------------------------------------------------------------


def test_defaults_to_mock_when_nothing_is_configured():
    assert llm.active_provider() == "mock"
    assert "Mock mode" in llm.generate("system", "user").text


def test_defaults_to_anthropic_when_only_its_key_is_present(monkeypatch, record_calls):
    monkeypatch.setenv("ANTHROPIC_API_KEY", FAKE_ANTHROPIC_KEY)
    assert llm.active_provider() == "anthropic"
    assert llm.generate("system", "user").text == "anthropic output"


def test_llm_provider_gemini_selects_gemini(monkeypatch, record_calls):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", FAKE_GEMINI_KEY)

    assert llm.active_provider() == "gemini"
    assert llm.generate("system", "user").text == "gemini output"
    assert [c[0] for c in record_calls] == ["gemini"]


def test_gemini_is_chosen_even_when_an_anthropic_key_is_present(monkeypatch, record_calls):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", FAKE_GEMINI_KEY)
    monkeypatch.setenv("ANTHROPIC_API_KEY", FAKE_ANTHROPIC_KEY)

    llm.generate("system", "user")
    assert [c[0] for c in record_calls] == ["gemini"]


def test_explicit_mock_wins_over_configured_keys(monkeypatch, record_calls):
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    monkeypatch.setenv("GEMINI_API_KEY", FAKE_GEMINI_KEY)

    assert "Mock mode" in llm.generate("system", "user").text
    assert record_calls == []


def test_unknown_provider_name_is_rejected(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "hal9000")
    with pytest.raises(llm.ProviderNotConfiguredError) as exc:
        llm.generate("system", "user")
    assert "hal9000" in str(exc.value)


def test_provider_name_is_case_insensitive(monkeypatch, record_calls):
    monkeypatch.setenv("LLM_PROVIDER", "GEMINI")
    monkeypatch.setenv("GEMINI_API_KEY", FAKE_GEMINI_KEY)
    assert llm.active_provider() == "gemini"


# ---- Missing keys never fall back to fake output ---------------------------


def test_gemini_without_a_key_raises_instead_of_faking_output(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")

    with pytest.raises(llm.ProviderNotConfiguredError) as exc:
        llm.generate("system", "user")

    message = str(exc.value)
    assert "GEMINI_API_KEY" in message
    assert "Mock mode" not in message


def test_anthropic_without_a_key_raises_instead_of_faking_output(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")

    with pytest.raises(llm.ProviderNotConfiguredError) as exc:
        llm.generate("system", "user")
    assert "ANTHROPIC_API_KEY" in str(exc.value)


# ---- The assembled prompt reaches Gemini unchanged -------------------------


def test_gemini_receives_the_same_assembled_prompt(monkeypatch, record_calls, temp_data):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", FAKE_GEMINI_KEY)
    context_store.save_context(context_store.MarketingContext(company_name="Nimbus"))

    res = client.post(
        "/api/generate",
        json={
            "skill_id": "copywriting",
            "screen": "copy-studio",
            "inputs": {"Brief": "Write a hero"},
        },
    )
    assert res.status_code == 200

    provider_name, system, user, _tokens = record_calls[0]
    assert provider_name == "gemini"
    assert "# Application runtime directive" in system  # layer 1
    assert "Clarity Over Cleverness" in system  # layer 2, the skill
    assert "Nimbus" in system  # layer 3, product context
    assert "**Brief:**\nWrite a hero" in user  # layer 4
    assert "## Output requirements" in user


# ---- Failure handling ------------------------------------------------------


def test_missing_key_surfaces_as_503_with_a_fixable_message(monkeypatch, temp_data):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")

    res = client.post(
        "/api/generate",
        json={"skill_id": "copywriting", "screen": "copy-studio", "inputs": {"Brief": "hi"}},
    )
    assert res.status_code == 503
    assert "GEMINI_API_KEY" in res.json()["detail"]


def test_provider_failure_surfaces_as_502(monkeypatch, temp_data):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", FAKE_GEMINI_KEY)
    monkeypatch.setitem(
        llm.PROVIDERS,
        "gemini",
        lambda system, user, tokens: (_ for _ in ()).throw(
            llm.ProviderError("Gemini rate limit reached.")
        ),
    )

    res = client.post(
        "/api/generate",
        json={"skill_id": "copywriting", "screen": "copy-studio", "inputs": {"Brief": "hi"}},
    )
    assert res.status_code == 502
    assert "rate limit" in res.json()["detail"]


@pytest.mark.parametrize(
    "code,expected",
    [
        (429, "rate limit"),
        (403, "invalid or restricted"),
        (404, "could not use the model"),
    ],
)
def test_gemini_client_errors_get_actionable_messages(code, expected):
    error = type("FakeClientError", (Exception,), {"code": code})()
    message = llm._gemini_client_error(error, "gemini-3.8-flash", FAKE_GEMINI_KEY)
    assert expected in message


def test_client_error_carries_the_providers_own_message_through():
    """Our wording must never contradict the provider's. A 404 can mean the
    model is retired for this key, not that the name is wrong."""
    error = type(
        "FakeClientError",
        (Exception,),
        {"code": 404, "message": "This model is no longer available to new users."},
    )()
    message = llm._gemini_client_error(error, "gemini-2.5-flash", FAKE_GEMINI_KEY)
    assert "no longer available to new users" in message


def test_empty_response_is_reported_not_returned_as_blank():
    response = type(
        "FakeResponse", (), {"text": None, "prompt_feedback": None, "candidates": []}
    )()
    assert "empty response" in llm._gemini_empty_response(response, "gemini-3.8-flash")


def test_blocked_response_explains_the_block():
    feedback = type("Feedback", (), {"block_reason": "SAFETY"})()
    response = type("FakeResponse", (), {"text": "", "prompt_feedback": feedback, "candidates": []})()
    assert "blocked" in llm._gemini_empty_response(response, "gemini-3.8-flash").lower()


# ---- The key never leaks ---------------------------------------------------


def test_api_key_is_redacted_from_error_messages():
    leaky = f"401 Unauthorized for key {FAKE_GEMINI_KEY} at endpoint"
    redacted = llm._redact(leaky, FAKE_GEMINI_KEY)

    assert FAKE_GEMINI_KEY not in redacted
    assert "***redacted***" in redacted


def test_key_is_not_echoed_in_the_http_error_body(monkeypatch, temp_data):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", FAKE_GEMINI_KEY)
    monkeypatch.setitem(
        llm.PROVIDERS,
        "gemini",
        lambda system, user: (_ for _ in ()).throw(
            llm.ProviderError(llm._redact(f"bad key {FAKE_GEMINI_KEY}", FAKE_GEMINI_KEY))
        ),
    )

    res = client.post(
        "/api/generate",
        json={"skill_id": "copywriting", "screen": "copy-studio", "inputs": {"Brief": "hi"}},
    )
    assert FAKE_GEMINI_KEY not in res.text


def test_generate_response_never_includes_provider_credentials(monkeypatch, temp_data):
    """The frontend must never receive a key, on success or failure."""
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", FAKE_GEMINI_KEY)
    monkeypatch.setitem(
        llm.PROVIDERS, "gemini", lambda system, user, tokens: llm.Generation("some copy")
    )

    res = client.post(
        "/api/generate",
        json={"skill_id": "copywriting", "screen": "copy-studio", "inputs": {"Brief": "hi"}},
    )
    assert res.status_code == 200
    assert FAKE_GEMINI_KEY not in res.text
    assert "GEMINI_API_KEY" not in res.text
