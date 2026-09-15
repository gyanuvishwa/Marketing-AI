"""End-to-end wiring for each user-facing tool, with a faked provider.

Campaign Builder is the one tool never exercised against a live model, so it
gets the most attention here: a realistic static campaign plan stands in for
the response, and the test follows it all the way to history.

Copy Studio and Customer Research were verified live earlier; these tests pin
the wiring that verification depended on, so a refactor can't quietly undo it.
No test in this file reaches a network.
"""

import pytest
from fastapi.testclient import TestClient

from app import context_store, history, llm
from app.main import app

client = TestClient(app)


# A stand-in for what the launch skill returns: the sections a campaign plan is
# expected to carry. Static on purpose — this file must never call a model.
CAMPAIGN_PLAN_FIXTURE = """## Campaign objective
Drive qualified signups for the spring trends release.

## Target audience
Merchandisers and buyers at mid-size home decor brands.

## Positioning
The commercial layer on top of aesthetic trend data.

## Core message
Know what moves at your price band before you commit to a buy.

## Channels
LinkedIn, founder newsletter, partner communities.

## Campaign phases
1. Pre-launch teaser
2. Launch week
3. Sustain

## Content and assets
Launch post, teardown carousel, email sequence, demo walkthrough.

## Call to action
Book a 20-minute assortment review.

## Timeline
Six weeks, starting four weeks before the buying window.

## Measurement
Signups, demo bookings, reply rate on founder outreach.
"""


@pytest.fixture
def fake_provider(monkeypatch):
    """Serve a canned response and record what the model was asked."""
    seen = {}

    def install(text=CAMPAIGN_PLAN_FIXTURE, truncated=False):
        def fake(system, user, max_output_tokens):
            seen["system"] = system
            seen["user"] = user
            seen["tokens"] = max_output_tokens
            return llm.Generation(
                text,
                truncated=truncated,
                truncation_reason=llm.TRUNCATED_BY_TOKEN_LIMIT if truncated else None,
            )

        monkeypatch.setattr(llm, "generate", fake)
        return seen

    return install


@pytest.fixture
def company():
    return context_store.save_context(
        context_store.MarketingContext(
            company_name="Nimbus Decor",
            product_description="Trend intelligence for home decor brands.",
            target_audience="Buyers and merchandisers",
            key_differentiators="Price-band filtering in one place",
            tone_of_voice="technical",
        )
    )


def generate(skill_id, screen, inputs):
    return client.post(
        "/api/generate",
        json={"skill_id": skill_id, "screen": screen, "inputs": inputs},
    )


# ---- Campaign Builder ------------------------------------------------------


def test_campaign_builder_runs_the_launch_skill_with_company_context(fake_provider, company):
    seen = fake_provider()

    res = generate(
        "launch",
        "campaign-builder",
        {"Campaign goal": "Launch the spring release", "Timeline": "6 weeks"},
    )

    assert res.status_code == 200
    # The launch methodology, and only it, reached the model.
    assert "# Launch Strategy" in seen["system"]
    assert "Clarity Over Cleverness" not in seen["system"]  # copywriting's fingerprint
    # Runtime directive and active company context are both in place.
    assert "# Application runtime directive" in seen["system"]
    assert "Nimbus Decor" in seen["system"]
    # The brief reached the model as the user message.
    assert "Launch the spring release" in seen["user"]


def test_campaign_builder_returns_the_plan_through_the_validator(fake_provider, company):
    fake_provider()

    body = generate("launch", "campaign-builder", {"Campaign goal": "Spring launch"}).json()

    # Whatever the verdict, the plan itself comes back intact and complete.
    assert "Campaign objective" in body["content"]
    assert "Measurement" in body["content"]
    assert body["generation_status"]["truncated"] is False
    assert body["verification"]["status"] in {"clean", "review_required"}


def test_planning_numbers_are_flagged_and_need_human_judgement(fake_provider, company):
    """Known, accepted behaviour, pinned so it can't change unnoticed.

    The validator is deterministic and has no way to tell "book a 20-minute
    review" (a suggestion) from "we cut costs 20%" (a factual assertion). It
    flags both. Planning output — cadences, content splits, durations, example
    prices — therefore trips it routinely, and a human decides. Tuning that
    away would cost real catches, so the noise is deliberate.
    """
    fake_provider()

    body = generate("launch", "campaign-builder", {"Campaign goal": "Spring launch"}).json()

    flagged = [c["claim"] for c in body["verification"]["unverified_claims"]]
    assert any("20-minute" in c for c in flagged)


def test_a_plan_with_no_numbers_comes_back_clean(fake_provider, company):
    fake_provider(text="## Campaign objective\nDrive qualified signups this spring.")

    body = generate("launch", "campaign-builder", {"Campaign goal": "Spring launch"}).json()

    assert body["verification"]["status"] == "clean"
    assert body["verification"]["unverified_claims"] == []


def test_campaign_builder_writes_a_complete_history_record(fake_provider, company):
    fake_provider()

    generate("launch", "campaign-builder", {"Campaign goal": "Spring launch"})

    entry = history.list_entries()[0]
    for field in (
        "id",
        "company_id",
        "company_name",
        "skill_id",
        "screen",
        "title",
        "inputs",
        "output",
        "provider",
        "model",
        "context_snapshot",
        "verification",
        "generation_status",
        "created_at",
    ):
        assert field in entry, f"history record is missing {field}"

    assert entry["skill_id"] == "launch"
    assert entry["screen"] == "campaign-builder"
    assert entry["company_name"] == "Nimbus Decor"
    assert entry["context_snapshot"]["product_description"].startswith("Trend intelligence")


def test_campaign_builder_surfaces_an_invented_metric(fake_provider, company):
    """The validator sits in this path too, not just the tools tested live."""
    fake_provider(text="This campaign will increase signups by 40%.")

    body = generate("launch", "campaign-builder", {"Campaign goal": "Spring launch"}).json()

    assert body["verification"]["status"] == "review_required"
    assert "40%" in body["verification"]["unverified_claims"][0]["claim"]


def test_campaign_builder_reports_a_truncated_plan(fake_provider, company):
    fake_provider(text="## Campaign objective\nDrive qual", truncated=True)

    body = generate("launch", "campaign-builder", {"Campaign goal": "Spring launch"}).json()

    assert body["generation_status"]["truncated"] is True
    assert body["content"].startswith("## Campaign objective")


# ---- Copy Studio: two modes, two skills ------------------------------------


@pytest.mark.parametrize(
    "skill_id,fingerprint",
    [
        ("copywriting", "Clarity Over Cleverness"),
        ("copy-editing", "# Copy Editing"),
    ],
)
def test_copy_studio_modes_load_their_own_skill(skill_id, fingerprint, fake_provider, company):
    seen = fake_provider(text="Some copy.")

    res = generate(skill_id, "copy-studio", {"Brief": "Rewrite the hero"})

    assert res.status_code == 200
    assert fingerprint in seen["system"]
    assert "Nimbus Decor" in seen["system"]
    assert "Rewrite the hero" in seen["user"]


def test_copy_studio_write_and_edit_do_not_share_instructions(fake_provider, company):
    seen = fake_provider(text="copy")
    generate("copywriting", "copy-studio", {"Brief": "x"})
    write_prompt = seen["system"]

    generate("copy-editing", "copy-studio", {"Brief": "x"})
    edit_prompt = seen["system"]

    assert write_prompt != edit_prompt
    assert "# Copy Editing" not in write_prompt


# ---- Customer Research -----------------------------------------------------


def test_customer_research_preserves_supplied_quotes(fake_provider, company):
    """Verbatim customer language is the point of the deliverable — it must
    survive the round trip, and must not be flagged as an unsupported claim."""
    quote = '"By the time we agree on a palette the factory slots are gone."'
    fake_provider(text=f"### Voice of Customer\n\n> {quote} — Survey response\n")

    body = generate(
        "customer-research",
        "customer-research",
        {"Research material": f"Survey response: {quote}"},
    ).json()

    assert quote in body["content"]
    assert body["verification"]["status"] == "clean"


def test_a_figure_from_the_supplied_research_is_not_flagged(fake_provider, company):
    """Numbers the user gave us are evidence, not invention."""
    fake_provider(text="Buyers report a 6-month sourcing lead time.")

    body = generate(
        "customer-research",
        "customer-research",
        {"Research material": "Interview: our sourcing lead time is 6-month on average."},
    ).json()

    assert body["verification"]["status"] == "clean"


def test_customer_research_output_is_stored_for_later_reading(fake_provider, company):
    fake_provider(text="### Personas\n\nThe seasonal buyer.")

    generate("customer-research", "customer-research", {"Research material": "notes"})

    entry = history.list_entries()[0]
    assert "The seasonal buyer." in entry["output"]
    assert entry["screen"] == "customer-research"
