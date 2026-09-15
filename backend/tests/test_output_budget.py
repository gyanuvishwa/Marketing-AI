"""Each skill gets output room sized to its deliverable.

A flat ceiling is what cut a real content plan off mid-sentence. The budget now
lives on the skill definition, so these tests check the values are sane and
that the one the model is actually given comes from the skill being run.
"""

import pytest
from fastapi.testclient import TestClient

from app import llm
from app.main import app
from app.skills import (
    EXTENDED_OUTPUT_TOKENS,
    SKILL_REGISTRY,
    STANDARD_OUTPUT_TOKENS,
    get_skill,
)

client = TestClient(app)

# Long-form deliverables: research syntheses, content plans, campaign plans.
EXTENDED_SKILLS = {"customer-research", "content-strategy", "launch"}


@pytest.fixture
def budget_seen(monkeypatch):
    """Capture the token budget handed to the provider, calling nothing real."""
    seen = {}

    def fake(system, user, max_output_tokens):
        seen["tokens"] = max_output_tokens
        return llm.Generation("ok")

    monkeypatch.setattr(llm, "generate", fake)
    return seen


def test_every_skill_declares_a_positive_budget():
    for skill in SKILL_REGISTRY.values():
        assert skill.max_output_tokens > 0, skill.id


@pytest.mark.parametrize("skill_id", sorted(EXTENDED_SKILLS))
def test_long_form_skills_get_the_extended_budget(skill_id):
    assert get_skill(skill_id).max_output_tokens == EXTENDED_OUTPUT_TOKENS


@pytest.mark.parametrize("skill_id", ["copywriting", "copy-editing", "product-marketing"])
def test_short_form_skills_keep_the_standard_budget(skill_id):
    assert get_skill(skill_id).max_output_tokens == STANDARD_OUTPUT_TOKENS


def test_extended_is_larger_than_standard_but_not_extravagant():
    """Room for the long deliverables, without paying for headroom nobody uses."""
    assert EXTENDED_OUTPUT_TOKENS > STANDARD_OUTPUT_TOKENS
    assert EXTENDED_OUTPUT_TOKENS <= 16384


@pytest.mark.parametrize(
    "skill_id,screen,expected",
    [
        ("copywriting", "copy-studio", STANDARD_OUTPUT_TOKENS),
        ("content-strategy", "content-studio", EXTENDED_OUTPUT_TOKENS),
        ("launch", "campaign-builder", EXTENDED_OUTPUT_TOKENS),
    ],
)
def test_the_running_skills_budget_is_what_reaches_the_provider(
    skill_id, screen, expected, budget_seen
):
    client.post(
        "/api/generate",
        json={"skill_id": skill_id, "screen": screen, "inputs": {"Brief": "x"}},
    )
    assert budget_seen["tokens"] == expected


def test_the_budget_reaches_the_gemini_request_config(monkeypatch):
    """Not just passed along — actually set on the SDK call."""
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-not-real")
    seen = {}

    class FakeModels:
        def generate_content(self, *, model, contents, config):
            seen["tokens"] = config.max_output_tokens
            return type(
                "R", (), {"text": "ok", "candidates": [], "prompt_feedback": None}
            )()

    monkeypatch.setattr(
        llm.genai, "Client", lambda **kw: type("C", (), {"models": FakeModels()})()
    )

    client.post(
        "/api/generate",
        json={
            "skill_id": "content-strategy",
            "screen": "content-studio",
            "inputs": {"Topic or theme": "x"},
        },
    )
    assert seen["tokens"] == EXTENDED_OUTPUT_TOKENS
