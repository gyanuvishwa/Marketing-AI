"""Integration guards for the four core marketing capabilities.

These lock down the things a future change could quietly break:
the four skills stay registered, each resolves to its own file, exactly one
skill's instructions reach the model, the shared context is injected once,
and saving context never calls an LLM.

Scoped deliberately narrow — the broader endpoint/CORS coverage lives in
test_app.py.
"""

import pytest
from fastapi.testclient import TestClient

from app import context_store, history, llm, prompt
from app.main import app
from app.skills import SKILL_REGISTRY, SkillStatus, get_skill, load_skill_prompt

client = TestClient(app)

CORE_SKILLS = ["product-marketing", "copywriting", "customer-research", "content-strategy"]

# The sentence the backend prepends to the rendered context document. Matching
# this (rather than the topic) distinguishes injected context from the skills'
# own talk about product marketing context.
INJECTION_MARKER = "The following is the team's product marketing context"

# A phrase that appears only in that skill's own SKILL.md body, used to prove
# no other skill's instructions leaked into a prompt.
SKILL_FINGERPRINTS = {
    "product-marketing": "Auto-draft from codebase",
    "copywriting": "Clarity Over Cleverness",
    "customer-research": "Digital Watering Hole",
    "content-strategy": "Searchable vs Shareable",
    "copy-editing": "# Copy Editing",
    "launch": "# Launch Strategy",
}


@pytest.fixture
def temp_data(tmp_path, monkeypatch):
    monkeypatch.setattr(context_store, "CONTEXT_JSON_FILE", tmp_path / "product-marketing.json")
    monkeypatch.setattr(context_store, "CONTEXT_FILE", tmp_path / "product-marketing.md")
    monkeypatch.setattr(history, "HISTORY_FILE", tmp_path / "history.json")
    return tmp_path


# ---- Registration ----------------------------------------------------------


@pytest.mark.parametrize("skill_id", CORE_SKILLS)
def test_core_skill_is_registered_and_available(skill_id):
    skill = get_skill(skill_id)
    assert skill.status is SkillStatus.AVAILABLE
    assert skill.screen, f"{skill_id} must be attached to a screen"


# ---- Dependency resolution -------------------------------------------------


@pytest.mark.parametrize("skill_id", CORE_SKILLS)
def test_core_skill_resolves_to_its_own_file(skill_id):
    """The registry's folder must point at the matching SKILL.md, and that
    file must declare the same name in its frontmatter."""
    assert get_skill(skill_id).folder == skill_id

    prompt = load_skill_prompt(skill_id)
    assert f"name: {skill_id}" in prompt[:600]
    assert SKILL_FINGERPRINTS[skill_id] in prompt


# ---- No unrelated skill loading -------------------------------------------


@pytest.mark.parametrize("skill_id", CORE_SKILLS)
def test_only_the_requested_skill_is_loaded(skill_id, temp_data):
    context_store.save_context(context_store.MarketingContext(company_name="Acme"))

    prompt = load_skill_prompt(skill_id)
    system = f"{prompt}\n\n---\n\n{context_store.context_as_prompt_block()}"

    leaked = [
        other
        for other, fingerprint in SKILL_FINGERPRINTS.items()
        if other != skill_id and fingerprint in system
    ]
    assert not leaked, f"{skill_id} prompt also contained: {leaked}"


def test_generate_sends_exactly_one_skill_to_the_provider(temp_data, monkeypatch):
    captured = {}
    monkeypatch.setattr(
        llm,
        "generate",
        lambda system, user, tokens=0: captured.update(system=system) or llm.Generation("ok"),
    )

    client.post(
        "/api/generate",
        json={"skill_id": "copywriting", "screen": "copy-studio", "inputs": {"Brief": "hi"}},
    )

    system = captured["system"]
    assert SKILL_FINGERPRINTS["copywriting"] in system
    assert SKILL_FINGERPRINTS["copy-editing"] not in system
    assert SKILL_FINGERPRINTS["launch"] not in system


# ---- Context injection -----------------------------------------------------


@pytest.mark.parametrize("skill_id", ["copywriting", "customer-research", "content-strategy"])
def test_shared_context_is_injected_once(skill_id, temp_data, monkeypatch):
    context_store.save_context(
        context_store.MarketingContext(company_name="Nimbus", target_audience="PMs")
    )

    captured = {}
    monkeypatch.setattr(
        llm,
        "generate",
        lambda system, user, tokens=0: captured.update(system=system) or llm.Generation("ok"),
    )

    screen = get_skill(skill_id).screen
    res = client.post(
        "/api/generate",
        json={"skill_id": skill_id, "screen": screen, "inputs": {"Brief": "test"}},
    )
    assert res.status_code == 200

    system = captured["system"]
    assert system.count("Nimbus") == 1, "context should appear exactly once"
    assert "PMs" in system
    assert system.index(SKILL_FINGERPRINTS[skill_id]) < system.index("Nimbus"), (
        "context must be appended after the skill instructions"
    )


def test_no_context_block_when_context_is_unset(temp_data, monkeypatch):
    captured = {}
    monkeypatch.setattr(
        llm,
        "generate",
        lambda system, user, tokens=0: captured.update(system=system) or llm.Generation("ok"),
    )

    client.post(
        "/api/generate",
        json={"skill_id": "copywriting", "screen": "copy-studio", "inputs": {"Brief": "hi"}},
    )

    # The skill file talks about product marketing context on its own, so match
    # the injection's own lead-in sentence rather than the topic.
    assert INJECTION_MARKER not in captured["system"]
    # With no context saved the system prompt is exactly the runtime directive
    # plus the skill text — no empty third section.
    assert captured["system"] == f"{prompt.RUNTIME_DIRECTIVE}\n\n---\n\n{load_skill_prompt('copywriting')}"


# ---- Marketing Context saves without an LLM --------------------------------


def test_saving_context_never_calls_the_llm(temp_data, monkeypatch):
    """Marketing Context is structured data capture, not a generation step."""

    def explode(*args, **kwargs):
        raise AssertionError("saving context must not call the LLM")

    monkeypatch.setattr(llm, "generate", explode)

    res = client.post(
        "/api/context",
        json={
            "company_name": "Acme",
            "product_description": "A thing",
            "target_audience": "People",
            "key_differentiators": "It works",
            "tone_of_voice": "Plain",
            "competitors": "Nobody",
        },
    )
    assert res.status_code == 200
    assert client.get("/api/context").json()["company_name"] == "Acme"


def test_core_skills_are_the_only_available_generation_skills():
    """Campaign Builder's `launch` and Copy Studio's `copy-editing` are the
    only available skills beyond the four core ones. Adding another should be
    a deliberate change, not a surprise."""
    available = {
        skill_id
        for skill_id, skill in SKILL_REGISTRY.items()
        if skill.status is SkillStatus.AVAILABLE
    }
    assert available == set(CORE_SKILLS) | {"copy-editing", "launch"}
