"""Truncation detection, end to end, with no provider call.

Content Studio shipped a plan that stopped mid-sentence and looked complete:
Gemini had hit its output ceiling, returned partial text, and the backend
passed it through as a normal success. These tests pin the fix at every layer
it has to hold — provider, response, history — using fake SDK response objects
rather than a real request.
"""

import pytest
from fastapi.testclient import TestClient

from app import history, llm
from app.main import app

client = TestClient(app)

FAKE_KEY = "test-key-not-real"


# ---- Fake SDK responses ----------------------------------------------------
# Shaped like the objects google-genai and anthropic actually hand back: only
# the attributes our code reads are present.


class FakeCandidate:
    def __init__(self, finish_reason):
        self.finish_reason = finish_reason


class FakeGeminiResponse:
    def __init__(self, text, finish_reason="STOP"):
        self.text = text
        self.candidates = [FakeCandidate(finish_reason)]
        self.prompt_feedback = None


class FakeTextBlock:
    type = "text"

    def __init__(self, text):
        self.text = text


class FakeAnthropicResponse:
    def __init__(self, text, stop_reason="end_turn"):
        self.content = [FakeTextBlock(text)]
        self.stop_reason = stop_reason


@pytest.fixture
def gemini(monkeypatch):
    """Point the app at Gemini with a fake key and a stubbed SDK client."""
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", FAKE_KEY)

    def install(response):
        captured = {}

        class FakeModels:
            def generate_content(self, *, model, contents, config):
                captured["max_output_tokens"] = config.max_output_tokens
                return response

        class FakeClient:
            def __init__(self, **kwargs):
                self.models = FakeModels()

        monkeypatch.setattr(llm.genai, "Client", FakeClient)
        return captured

    return install


# ---- Provider layer --------------------------------------------------------


def test_partial_text_with_a_max_tokens_finish_is_marked_truncated(gemini):
    gemini(FakeGeminiResponse("A plan that stops mid-sen", finish_reason="MAX_TOKENS"))

    result = llm.generate("system", "user", 4096)

    assert result.truncated is True
    assert result.truncation_reason == llm.TRUNCATED_BY_TOKEN_LIMIT
    # The partial answer is still worth reading — it must not be thrown away.
    assert result.text == "A plan that stops mid-sen"


def test_a_complete_response_is_not_marked_truncated(gemini):
    gemini(FakeGeminiResponse("A finished plan.", finish_reason="STOP"))

    result = llm.generate("system", "user", 4096)

    assert result.truncated is False
    assert result.truncation_reason is None


def test_enum_style_finish_reasons_are_recognised(gemini):
    """The SDK may hand back FinishReason.MAX_TOKENS rather than a bare string."""
    gemini(FakeGeminiResponse("partial", finish_reason="FinishReason.MAX_TOKENS"))

    assert llm.generate("system", "user", 4096).truncated is True


def test_empty_text_at_the_limit_is_still_an_error(gemini):
    """Nothing usable came back, so this stays a failure rather than a warning."""
    gemini(FakeGeminiResponse("", finish_reason="MAX_TOKENS"))

    with pytest.raises(llm.ProviderError, match="output limit"):
        llm.generate("system", "user", 4096)


def test_anthropic_reports_its_own_max_tokens_stop(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", FAKE_KEY)

    class FakeMessages:
        def create(self, **kwargs):
            return FakeAnthropicResponse("cut off here", stop_reason="max_tokens")

    class FakeAnthropic:
        def __init__(self, **kwargs):
            self.messages = FakeMessages()

    monkeypatch.setattr(llm, "Anthropic", FakeAnthropic)

    result = llm.generate("system", "user", 4096)
    assert result.truncated is True
    assert result.text == "cut off here"


# ---- Response and history --------------------------------------------------


def _generate(skill_id="content-strategy", screen="content-studio"):
    return client.post(
        "/api/generate",
        json={"skill_id": skill_id, "screen": screen, "inputs": {"Topic or theme": "Trends"}},
    )


def test_api_response_reports_truncation(gemini):
    gemini(FakeGeminiResponse("half a plan", finish_reason="MAX_TOKENS"))

    body = _generate().json()

    assert body["generation_status"]["truncated"] is True
    assert body["generation_status"]["reason"] == "max_output_tokens"
    assert body["content"] == "half a plan"


def test_api_response_reports_a_clean_finish(gemini):
    gemini(FakeGeminiResponse("a whole plan", finish_reason="STOP"))

    status = _generate().json()["generation_status"]

    assert status == {"truncated": False, "reason": None}


def test_truncated_output_is_still_validated_for_claims(gemini):
    """A cut-off answer can still contain an invented statistic."""
    gemini(FakeGeminiResponse("We are 85% faster than the alternative", finish_reason="MAX_TOKENS"))

    body = _generate().json()

    assert body["generation_status"]["truncated"] is True
    assert body["verification"]["status"] == "review_required"


def test_history_records_the_truncation(gemini, isolate_data_storage):
    gemini(FakeGeminiResponse("half a plan", finish_reason="MAX_TOKENS"))
    _generate()

    entry = history.list_entries()[0]
    assert entry["generation_status"] == {"truncated": True, "reason": "max_output_tokens"}


def test_older_history_records_without_generation_status_still_load(isolate_data_storage):
    """Records written before truncation tracking must keep working."""
    legacy = [
        {
            "id": "old-1",
            "skill_id": "copywriting",
            "screen": "copy-studio",
            "title": "An older run",
            "output": "text",
            "created_at": "2026-01-01T00:00:00+00:00",
        }
    ]
    history.HISTORY_FILE.write_text(__import__("json").dumps(legacy), encoding="utf-8")

    entries = history.list_entries()

    assert entries[0]["title"] == "An older run"
    assert "generation_status" not in entries[0]
