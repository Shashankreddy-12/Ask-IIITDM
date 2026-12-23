"""Offline controls for the fixed Phase 10.3 capture and review plan."""

from types import SimpleNamespace

import pytest

from scripts.prepare_phase10_3_comparison import (
    CALL_ORDER, CONTROL_ORDER, budgets, eligibility, paired_form, verify_wire_evidence,
)


def provider_row(reservation, *, categories=()):
    return {"disposition": "provider_boundary", "sizes": {"reserved_total": reservation, "completion_reserve": 1024},
            "inspection": {"categories": list(categories)}}


def test_cohort_and_balanced_order_are_fixed():
    assert CALL_ORDER == (
        "A/P4-DD03", "F/P4-DD03", "F/P4-DN03", "A/P4-DN03", "A/P4-DS01", "F/P4-DS01",
        "F/P4-DS02", "A/P4-DS02", "A/P4-DE01", "F/P4-DE01", "F/P4-DN04", "A/P4-DN04",
    )
    assert CONTROL_ORDER == (
        "A/P4-DL01", "F/P4-DL01", "A/P4-DL02", "F/P4-DL02", "A/P4-DL03", "F/P4-DL03",
        "A/P4-DN09", "F/P4-DN09",
    )


def test_control_over_budget_and_sensitive_bodies_never_enter_allowlist():
    rows = {key: {"disposition": "local_no_call"} for key in (*CALL_ORDER, *CONTROL_ORDER)}
    rows[CALL_ORDER[0]] = provider_row(6500)
    rows[CALL_ORDER[1]] = provider_row(6501)
    rows[CALL_ORDER[2]] = provider_row(4000, categories=("contact_label",))
    rows[CONTROL_ORDER[0]] = provider_row(3000)
    eligible, blocked = eligibility(rows, 6500)
    assert eligible == [CALL_ORDER[0]]
    assert blocked == {
        CALL_ORDER[1]: ["over_application_budget"],
        CALL_ORDER[2]: ["payload_inspection_requires_review"],
        CONTROL_ORDER[0]: ["unexpected_provider_bound_control"],
    }


def test_budget_counts_completion_and_margin_exactly_once():
    rows = {"A": provider_row(2400), "F": provider_row(3000)}
    assert budgets(rows, list(rows)) == {
        "max_attempts": 2, "estimated_prompt_tokens": 3352, "maximum_completion_tokens": 2048,
        "per_attempt_margin": 512, "local_daily_reservation": 6424, "largest_minute_reservation": 3512,
    }
    assert budgets(rows, [])["largest_minute_reservation"] == 0


def test_serving_wire_preserves_admitted_page_source_and_text():
    item = SimpleNamespace(document=SimpleNamespace(document_id="synthetic"), pages=[3], embedding_text="Full chunk.")
    evidence = {"id": "S1", "document_id": "synthetic", "physical_pages": [3], "text": "Full chunk."}
    verify_wire_evidence("A", {"evidence": [evidence]}, {"S1": item}, {})
    with pytest.raises(ValueError, match="provenance"):
        verify_wire_evidence("A", {"evidence": [evidence | {"physical_pages": [2]}]}, {"S1": item}, {})


def test_grouped_wire_preserves_exact_excerpt_identity_and_rejects_duplicate():
    catalog = {"E7": SimpleNamespace(document_id="synthetic", quote="Exact excerpt.")}
    group = {"scope": {"document_id": "synthetic"}, "excerpts": {"7": "Exact excerpt."}}
    verify_wire_evidence("F", {"sources": [group]}, {}, catalog)
    with pytest.raises(ValueError, match="duplicated"):
        verify_wire_evidence("F", {"sources": [group, group]}, {}, catalog)
    with pytest.raises(ValueError, match="provenance"):
        verify_wire_evidence("F", {"sources": [group | {"excerpts": {"7": "Shortened."}}]}, {}, catalog)


def test_review_starts_blank_and_preserves_all_arm_slots():
    ids = dict.fromkeys(key.split("/")[1] for key in (*CALL_ORDER, *CONTROL_ORDER))
    saved = SimpleNamespace(packet={"records": {key: {"case": {
        "question": "Synthetic academic question?", "scope_filters": {}, "answerability": "answerable",
        "expected_behavior": ["answer"],
    }} for key in ids}})
    form, private = paired_form(saved, {})
    assert form.count("Answer and cited evidence pending.") == 20
    assert all(key not in form for key in (*CALL_ORDER, *CONTROL_ORDER))
    assert set(private["arm_key"].values()) == set((*CALL_ORDER, *CONTROL_ORDER))
    assert len(private["paired_differences"]) == 6
    assert all(value is None for row in private["operator_metrics"].values() for value in row.values())
