"""Deterministic claim validation.

The must-flag fixtures are real: every one of them was produced by a live
Gemini generation during Steps 7-10, under prompt rules that were supposed to
prevent exactly this. No model is called here — that is the point of the
validator.
"""

import pytest

from app.claims import CLEAN, REVIEW_REQUIRED, validate_claims

DESIGNMIND_CONTEXT = {
    "company_name": "Designmind.ai",
    "product_description": "Trends analysis for home decor companies in one place, plus a catalog module and market study.",
    "target_audience": "Buyers and Home Decor Brands",
    "key_differentiators": "Everything in one place; market study by price, size, colour.",
    "tone_of_voice": "technical",
    "competitors": "no competitors",
}


def flagged(output, context=None, inputs=None):
    return validate_claims(output, context or DESIGNMIND_CONTEXT, inputs or {})


def categories(result):
    return {c["category"] for c in result["unverified_claims"]}


# ---- Must flag: every one of these came out of a real generation ----------


@pytest.mark.parametrize(
    "text,expected_category",
    [
        ("85% faster assortment analysis", "numeric_metric"),
        ("85% Reduction in pre-production market research time", "numeric_metric"),
        ("4x Faster Line Planning", "numeric_metric"),
        ("100% Coverage of price, size, and colorway velocity metrics", "numeric_metric"),
        ("10M products analyzed", "numeric_metric"),
        ("10M+ Home Decor SKUs Analyzed", "numeric_metric"),
        ("Used by 5,000 teams", "numeric_metric"),
        ("#1 analytics platform", "numeric_metric"),
        ("Analyzing across millions of active retail signals", "numeric_metric"),
        ("Trusted by leading home decor brands", "social_proof"),
        ("Trusted by product development and merchandising teams", "social_proof"),
        ("Save hundreds of hours", "performance_claim"),
        ("Teams spend hundreds of hours and thousands of dollars hunting for signals", "numeric_metric"),
        ("No credit card required", "commercial_fact"),
        ("15-minute tailored walkthrough", "numeric_metric"),
        ("Certified by XYZ", "credential"),
        ("Award-winning market intelligence", "credential"),
        ("30-day money-back guarantee", "numeric_metric"),
    ],
)
def test_unsupported_claims_are_flagged(text, expected_category):
    result = flagged(text)
    assert result["status"] == REVIEW_REQUIRED, f"should have flagged: {text}"
    assert expected_category in categories(result)


def test_flagged_claim_carries_a_readable_reason():
    claim = flagged("85% faster assortment analysis")["unverified_claims"][0]
    assert claim["claim"]
    assert claim["category"] == "numeric_metric"
    assert "not found" in claim["reason"].lower()
    # Never asserts falsehood — only that we cannot confirm it.
    assert "false" not in claim["reason"].lower()


# ---- Must NOT flag: supported by the evidence we were given ---------------


def test_number_present_in_context_is_supported():
    context = {**DESIGNMIND_CONTEXT, "product_description": "Analyzes 10 million products."}
    result = validate_claims("Analyze trends across 10 million products", context, {})
    assert result["status"] == CLEAN


def test_trial_terms_present_in_context_are_supported():
    context = {**DESIGNMIND_CONTEXT, "key_differentiators": "14-day free trial, no setup fee."}
    result = validate_claims("Start your 14-day free trial", context, {})
    assert result["status"] == CLEAN


def test_a_figure_supplied_in_the_user_input_is_supported():
    result = validate_claims(
        "Cut reporting from 4 hours to 15 minutes",
        DESIGNMIND_CONTEXT,
        {"Brief": "We cut reporting from 4 hours to 15 minutes."},
    )
    assert result["status"] == CLEAN


def test_social_proof_is_supported_when_the_context_claims_customers():
    context = {**DESIGNMIND_CONTEXT, "key_differentiators": "Trusted by 40 home decor brands."}
    result = validate_claims("Trusted by 40 home decor brands", context, {})
    assert result["status"] == CLEAN


# ---- Must NOT flag: ordinary persuasive copy ------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "Turn fragmented research into actionable insight",
        "Build smarter product decisions",
        "Explore your market with confidence",
        "Simplify your workflow",
        "Turn insights into action",
        "Stop guessing. Build assortments on live market intelligence.",
        "Book a demo",
        "Trend forecasting, pricing tiers, and catalog orchestration in one interface.",
        "Make better decisions about what to stock next season",
    ],
)
def test_qualitative_marketing_language_is_not_flagged(text):
    assert flagged(text)["status"] == CLEAN, f"false positive on: {text}"


@pytest.mark.parametrize(
    "text",
    [
        "## 2. Industry Context",
        "### Step 1: Connect Your Category Focus",
        "From market signal to commercial success in 3 steps",
        "Option A: outcome-focused headline",
        "Module 3: Catalog Intelligence",
        # A calendar table: the gap must not bind "1" to the next "WEEK".
        "WEEK 1                   WEEK 2                   WEEK 3",
    ],
)
def test_structural_numbering_is_not_a_factual_claim(text):
    assert flagged(text)["status"] == CLEAN, f"false positive on structure: {text}"


def test_a_number_binds_to_its_unit_only_across_one_separator():
    assert flagged("20-minute walkthrough")["status"] == REVIEW_REQUIRED
    assert flagged("Book a 30 minute call")["status"] == REVIEW_REQUIRED
    assert flagged("WEEK 1     WEEK 2")["status"] == CLEAN


# ---- Edge cases ----------------------------------------------------------


def test_empty_output_is_clean():
    result = validate_claims("", DESIGNMIND_CONTEXT, {})
    assert result["status"] == CLEAN
    assert result["unverified_claims"] == []


def test_no_context_still_validates():
    """With nothing supplied, nothing can be supported."""
    result = validate_claims("85% faster", None, None)
    assert result["status"] == REVIEW_REQUIRED


def test_multiple_distinct_claims_are_all_reported():
    output = """
    ## Proof
    * **85% Reduction** in research time
    * Trusted by leading home decor brands
    * No credit card required
    """
    result = flagged(output)
    assert len(result["unverified_claims"]) == 3
    assert categories(result) == {"numeric_metric", "social_proof", "commercial_fact"}


def test_the_same_claim_repeated_is_reported_once():
    output = "85% faster analysis\n\nLater on: 85% faster analysis"
    result = flagged(output)
    assert len(result["unverified_claims"]) == 1


def test_percentages_with_punctuation_and_markdown():
    for text in ["**85%** faster", "85 % faster", "(85%) faster", "85%, measured"]:
        assert flagged(text)["status"] == REVIEW_REQUIRED, text


def test_currency_amounts_are_flagged():
    for text in ["Save $2 million a year", "Plans start at $49 per seat", "Worth £10,000"]:
        assert flagged(text)["status"] == REVIEW_REQUIRED, text


def test_multiplier_notation_variants_are_flagged():
    for text in ["4x faster", "10X more coverage", "2.5x improvement"]:
        assert flagged(text)["status"] == REVIEW_REQUIRED, text


def test_result_shape_is_stable():
    result = flagged("85% faster")
    assert set(result) == {"status", "unverified_claims"}
    assert set(result["unverified_claims"][0]) >= {"claim", "category", "reason"}


# ---- API and history wiring ------------------------------------------------


def test_generate_response_carries_a_verification_verdict(monkeypatch):
    from fastapi.testclient import TestClient
    from app import context_store, llm
    from app.main import app

    client = TestClient(app)
    context_store.save_context(context_store.MarketingContext(company_name="Designmind.ai"))
    monkeypatch.setattr(
        llm, "generate", lambda s, u, n=0: llm.Generation("Trusted by 5,000 teams. 85% faster.")
    )

    body = client.post(
        "/api/generate",
        json={"skill_id": "copywriting", "screen": "copy-studio", "inputs": {"Brief": "hi"}},
    ).json()

    assert body["verification"]["status"] == REVIEW_REQUIRED
    assert body["verification"]["unverified_claims"]
    assert body["content"], "the copy itself must still be returned"


def test_clean_output_reports_clean(monkeypatch):
    from fastapi.testclient import TestClient
    from app import context_store, llm
    from app.main import app

    client = TestClient(app)
    context_store.save_context(context_store.MarketingContext(company_name="Designmind.ai"))
    monkeypatch.setattr(
        llm, "generate", lambda s, u, n=0: llm.Generation("Turn fragmented research into insight.")
    )

    body = client.post(
        "/api/generate",
        json={"skill_id": "copywriting", "screen": "copy-studio", "inputs": {"Brief": "hi"}},
    ).json()

    assert body["verification"]["status"] == CLEAN
    assert body["verification"]["unverified_claims"] == []


def test_history_stores_the_verdict_alongside_the_output(monkeypatch):
    from fastapi.testclient import TestClient
    from app import context_store, llm
    from app.main import app

    client = TestClient(app)
    context_store.save_context(context_store.MarketingContext(company_name="Designmind.ai"))
    monkeypatch.setattr(llm, "generate", lambda s, u, n=0: llm.Generation("85% faster than spreadsheets."))

    client.post(
        "/api/generate",
        json={"skill_id": "copywriting", "screen": "copy-studio", "inputs": {"Brief": "hi"}},
    )

    entry = client.get("/api/history").json()[0]
    assert entry["verification"]["status"] == REVIEW_REQUIRED
    assert entry["output"] == "85% faster than spreadsheets."


def test_older_history_records_without_verification_still_load(isolate_data_storage):
    """Records written before this feature must not break the Dashboard."""
    import json
    from fastapi.testclient import TestClient
    from app.main import app

    legacy = [{
        "id": "old-1", "skill_id": "copywriting", "screen": "copy-studio",
        "title": "Write New Copy: Homepage", "created_at": "2026-09-14T05:39:22+00:00",
    }]
    (isolate_data_storage / "history.json").write_text(json.dumps(legacy), encoding="utf-8")

    entries = TestClient(app).get("/api/history").json()
    assert entries[0]["id"] == "old-1"
    assert "verification" not in entries[0]
