"""Guards for single-shot prompt assembly.

The marketing skills assume an interactive agent with tools. This application
is a single-shot form. The runtime directive is what reconciles the two, so
these tests check that it is present, present exactly once, and that adding it
did not displace the skill text, the saved context, or the user's task.

They also check the two things that must stay true of the source material:
the upstream SKILL.md files are untouched, and nothing we wrote ourselves
names a model vendor.
"""

import hashlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import context_store, history, llm, prompt
from app.config import SKILLS_DIR
from app.main import app
from app.skills import load_skill_prompt

client = TestClient(app)

CORE_SKILLS = ["product-marketing", "copywriting", "customer-research", "content-strategy"]

# A line that appears only in the runtime directive, used to count occurrences.
DIRECTIVE_MARKER = "# Application runtime directive"

PROVIDER_WORDS = [
    "claude",
    "anthropic",
    "openai",
    "gpt",
    "gemini",
    "google",
    "llama",
    "mistral",
    "copilot",
    "bard",
    "grok",
]


@pytest.fixture
def temp_data(tmp_path, monkeypatch):
    monkeypatch.setattr(context_store, "CONTEXT_JSON_FILE", tmp_path / "product-marketing.json")
    monkeypatch.setattr(context_store, "CONTEXT_FILE", tmp_path / "product-marketing.md")
    monkeypatch.setattr(history, "HISTORY_FILE", tmp_path / "history.json")
    return tmp_path


@pytest.fixture
def captured(temp_data, monkeypatch):
    """Capture what would be sent to the provider, without calling one."""
    seen = {}
    monkeypatch.setattr(
        llm,
        "generate",
        lambda system, user, tokens=0: seen.update(system=system, user=user)
        or llm.Generation("ok"),
    )
    return seen


def generate(skill_id="copywriting", screen="copy-studio", inputs=None):
    return client.post(
        "/api/generate",
        json={
            "skill_id": skill_id,
            "screen": screen,
            "inputs": inputs if inputs is not None else {"Brief": "Write a homepage hero"},
        },
    )


# ---- The four layers are all present --------------------------------------


def test_runtime_directive_is_included(captured):
    generate()
    assert DIRECTIVE_MARKER in captured["system"]
    assert "single-turn request" in captured["system"]


def test_skill_text_is_still_included(captured):
    generate()
    assert "Clarity Over Cleverness" in captured["system"]  # from copywriting SKILL.md


def test_saved_context_is_still_included(captured):
    context_store.save_context(
        context_store.MarketingContext(company_name="Nimbus", target_audience="PMs")
    )
    generate()
    assert "Nimbus" in captured["system"]
    assert "PMs" in captured["system"]


def test_user_task_is_still_included(captured):
    generate(inputs={"Page type": "Homepage", "Brief": "Write a hero for the pricing page"})
    assert "**Page type:**\nHomepage" in captured["user"]
    assert "Write a hero for the pricing page" in captured["user"]


def test_output_requirements_are_included(captured):
    generate()
    assert "## Output requirements" in captured["user"]
    assert "Deliverable: Write New Copy." in captured["user"]


# ---- Ordering and uniqueness ----------------------------------------------


def test_layers_appear_in_the_documented_order(captured):
    context_store.save_context(context_store.MarketingContext(company_name="Nimbus"))
    generate()

    system = captured["system"]
    directive_at = system.index(DIRECTIVE_MARKER)
    skill_at = system.index("Clarity Over Cleverness")
    context_at = system.index("Nimbus")

    assert directive_at < skill_at < context_at


def test_runtime_directive_appears_exactly_once(captured):
    context_store.save_context(context_store.MarketingContext(company_name="Nimbus"))
    generate()

    whole_prompt = captured["system"] + captured["user"]
    assert whole_prompt.count(DIRECTIVE_MARKER) == 1


@pytest.mark.parametrize("skill_id", CORE_SKILLS)
def test_directive_is_applied_to_every_core_skill(skill_id, captured):
    generate(skill_id=skill_id, screen="any", inputs={"Brief": "test"})
    assert captured["system"].count(DIRECTIVE_MARKER) == 1


def test_directive_is_present_even_without_saved_context(captured):
    generate()
    assert DIRECTIVE_MARKER in captured["system"]
    assert captured["system"].startswith(prompt.RUNTIME_DIRECTIVE)


# ---- The directive covers the runtime mismatches --------------------------


def test_directive_forbids_follow_up_questions():
    text = prompt.RUNTIME_DIRECTIVE.lower()
    assert "do not ask the user questions" in text
    assert "single-turn" in text


def test_directive_forbids_claiming_to_browse_or_read_files():
    text = prompt.RUNTIME_DIRECTIVE.lower()
    assert "cannot browse the web" in text
    assert "read files" in text
    assert "companion reference files" in text


# ---- Fabricated factual claims ---------------------------------------------
# A real generation invented "10M+ SKUs analyzed" and "85% faster" out of
# nothing. Copy that ships with made-up numbers is worse than copy with none.


def test_directive_forbids_inventing_evidence():
    text = prompt.RUNTIME_DIRECTIVE.lower()
    assert "evidence must be real" in text
    for forbidden in [
        "statistics",
        "percentages",
        "customer or user\n  counts",
        "revenue figures",
        "performance gains",
        "guarantees",
        "awards",
        "certifications",
        "testimonials",
    ]:
        assert forbidden in text, f"directive should name {forbidden!r}"


def test_directive_allows_facts_that_were_actually_supplied():
    text = prompt.RUNTIME_DIRECTIVE.lower()
    assert "only if it appears in the request or in the product" in text


def test_directive_offers_labelled_placeholders_instead_of_invention():
    text = prompt.RUNTIME_DIRECTIVE
    assert "[Insert verified customer metric]" in text
    assert "[Add verified performance result]" in text
    assert "never dress one up as a fact" in text.lower()


def test_directive_covers_methodology_mandated_proof_sections():
    """A live run invented "4x Faster Line Planning" to fill the skill's
    required Social Proof section. A mandated section is not permission to
    invent its contents."""
    text = prompt.RUNTIME_DIRECTIVE.lower()
    assert "social-proof section" in text
    assert "not permission to invent" in text
    assert "multipliers" in text


def test_directive_does_not_over_correct_into_banning_marketing_language():
    """The rule targets invented facts, not persuasive writing."""
    text = prompt.RUNTIME_DIRECTIVE.lower()
    assert "restricts factual claims only" in text
    for allowed in ["headlines", "benefits", "positioning", "calls to action"]:
        assert allowed in text, f"directive should still permit {allowed}"


def test_factual_claim_rule_appears_exactly_once(captured):
    context_store.save_context(context_store.MarketingContext(company_name="Nimbus"))
    generate()

    whole_prompt = captured["system"] + captured["user"]
    assert whole_prompt.lower().count("evidence must be real") == 1


@pytest.mark.parametrize("skill_id", CORE_SKILLS)
def test_factual_claim_rule_reaches_every_core_skill(skill_id, captured):
    generate(skill_id=skill_id, screen="any", inputs={"Brief": "test"})
    assert "Evidence must be real" in captured["system"]


def test_factual_claim_rule_does_not_displace_the_other_layers(captured):
    """Adding the rule must not push out skill text, context, or the task."""
    context_store.save_context(
        context_store.MarketingContext(company_name="Nimbus", target_audience="PMs")
    )
    generate(inputs={"Brief": "Write a hero for the pricing page"})

    system, user = captured["system"], captured["user"]
    assert "Evidence must be real" in system  # layer 1
    assert "Clarity Over Cleverness" in system  # layer 2, the skill
    assert "Nimbus" in system and "PMs" in system  # layer 3, active company
    assert "Write a hero for the pricing page" in user  # layer 4
    assert "## Output requirements" in user


# ---- Source material is untouched -----------------------------------------


# Upstream content, pinned so an accidental edit fails loudly. A deliberate
# upstream update means updating these hashes in the same commit.
CORE_SKILL_HASHES = {
    "product-marketing": "6dfd6bd485f62448385844cb9eceefcee0977c843d7a1c9e6077590d4e19d1ec",
    "copywriting": "ce18137ae31ab37f261078501431649865ab6b403054d97490754e82acb002d8",
    "customer-research": "ae4769147f63dd5aea1308a0fddd85473601164893f58111dce738738226317e",
    "content-strategy": "0ad572d607884c561668810f77cd21bbe3e0508c64090f2997661a728360f946",
}


@pytest.mark.parametrize("skill_id", CORE_SKILLS)
def test_original_skill_files_are_unchanged(skill_id):
    path: Path = SKILLS_DIR / skill_id / "SKILL.md"
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    assert digest == CORE_SKILL_HASHES[skill_id], (
        f"{skill_id}/SKILL.md changed. Skill files are upstream content and "
        "should not be edited to suit this app — adjust the runtime directive "
        "in app/prompt.py instead."
    )


@pytest.mark.parametrize("skill_id", CORE_SKILLS)
def test_runtime_directive_is_not_written_into_skill_files(skill_id):
    assert DIRECTIVE_MARKER not in load_skill_prompt(skill_id)


# ---- Provider independence -------------------------------------------------


@pytest.mark.parametrize("word", PROVIDER_WORDS)
def test_no_provider_wording_in_text_we_author(word):
    """Scoped to text this app writes. The skill files mention `.claude/`
    paths of their own, and we must not edit them to satisfy this."""
    ours = (prompt.RUNTIME_DIRECTIVE + prompt.build_user_prompt({"Brief": "x"}, "A Plan")).lower()
    assert word not in ours
