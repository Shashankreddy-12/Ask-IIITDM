"""Offline contract and consequence tests for the grouped excerpt experiment."""

from datetime import date
import json
from types import SimpleNamespace

import httpx
import pytest

from apps.api.app.answering.generation import Completion
from apps.api.tests.test_reliable_answer import synthetic_context
from scripts import hosted_pilot
from scripts.audit_reliable_answer import PACKET, SavedContexts
from scripts.evaluation.compact_answer import (
    VERSION, GroupedExcerptDraftV1, asks_current_applicability, distinct_excerpts, run_compact,
)
from scripts.evaluation.hosted_readiness import CaptureRequest, RequestCaptured
from scripts.evaluation.reliable_answer import CandidateError, Excerpt
from scripts.phase7c2_review_worksheet import render_worksheet


class MockCompact:
    def __init__(self, response):
        self.response = response
        self.calls = 0

    def generate(self, messages, schema, _settings):
        self.calls += 1
        assert schema == GroupedExcerptDraftV1.model_json_schema()
        context = json.loads(messages[1]["content"])
        response = self.response(context) if callable(self.response) else self.response
        return Completion(response if isinstance(response, str) else json.dumps(response), "stop", 0)


def draft(*selections, missing=()):
    return {"disposition": "respond", "selections": list(selections), "missing_parts": list(missing)}


def pick(context, contains="Applications close", part="P1"):
    return next({"part_id": part, "excerpt_id": int(key)}
                for group in context["sources"] for key, quote in group["excerpts"].items()
                if contains in quote)


@pytest.mark.parametrize("query", [
    "I still have a pending application. What does the 2025 notice say for my cohort?",
    "According to the 2024 circular, when is the deadline for my cohort?",
])
def test_named_source_description_can_use_the_source_without_claiming_current_applicability(query):
    ctx = synthetic_context(query)
    generator = MockCompact(lambda context: draft(pick(context)))
    assert not asks_current_applicability(ctx[0])
    result = run_compact(*ctx, generator)
    assert generator.calls == 1
    assert result.answer == "“Applications close on 12 March.” [S1]"
    support, = [claim.support for claim in result.claims]
    assert support.page == 1 and support.start == 0 and support.end == len(support.quote)
    assert support.document_sha256 == result.citations[0].document_hash


@pytest.mark.parametrize("query", [
    "Does the 2024 circular still apply to my cohort?",
    "What does the 2024 notice state, and is it still valid?",
    "Do I still have to file a form?",
    "Does the 2024 rule apply to me?",
])
def test_present_day_applicability_remains_fail_closed(query):
    ctx = synthetic_context(query)
    generator = MockCompact(lambda _: pytest.fail("unverified current rule reached generation"))
    assert asks_current_applicability(ctx[0])
    assert run_compact(*ctx, generator).decision_code == "current_scope_unverified"
    assert generator.calls == 0


def test_explicit_verified_current_scope_can_pass():
    ctx = synthetic_context("What is the current application deadline for the 2026 cohort?",
                            applicable_batches=["UG/DD 2026"], metadata_verification_status="verified",
                            effective_from=date(2026, 1, 1))
    result = run_compact(*ctx, MockCompact(lambda context: draft(pick(context))), as_of=date(2026, 2, 1))
    assert result.status == "answered"


def test_one_scope_group_and_only_part_id_and_excerpt_id_needed_for_response():
    ctx = synthetic_context()

    def inspect(context):
        assert context["parts"] == {"P1": ctx[0].query} and "question" not in context
        group, = context["sources"]
        assert set(group) == {"scope", "excerpts"}
        assert group["scope"]["document_id"] == ctx[2]["S1"].document.document_id
        assert group["excerpts"] == {
            "1": "Applications close on 12 March.", "2": "The library has a reading room.",
        }
        return draft(pick(context))

    assert run_compact(*ctx, MockCompact(inspect)).status == "answered"
    with pytest.raises(CandidateError, match="malformed_candidate_output"):
        run_compact(*ctx, MockCompact(draft({"part_id": "P1", "excerpt_id": 1, "text": "injected prose"})))
    with pytest.raises(CandidateError, match="malformed_candidate_output"):
        run_compact(*ctx, MockCompact('{"disposition":"respond","selections":[],"selections":[],"missing_parts":[]}'))


def test_preserves_exact_scope_identifier_and_part_validation():
    ctx = synthetic_context("When do applications close and who can apply?")
    parts = ("When do applications close", "who can apply")
    with pytest.raises(CandidateError, match="incomplete_part_coverage"):
        run_compact(*ctx, MockCompact(lambda context: draft(pick(context))), parts=parts)
    partial = run_compact(*ctx, MockCompact(lambda context: draft(pick(context), missing=["P2"])), parts=parts)
    assert partial.status == "partially_answered" and partial.missing_parts == ["P2"]
    with pytest.raises(CandidateError, match="unknown_or_mismatched_evidence"):
        run_compact(*ctx, MockCompact(draft({"part_id": "P1", "excerpt_id": 999})))
    with pytest.raises(CandidateError, match="duplicate_claim"):
        run_compact(*ctx, MockCompact(lambda context: draft(pick(context), pick(context))))
    wrong_term = synthetic_context("What does the Jul–Nov 2026 circular say?",
                                   academic_term="Jan-May 2026")
    with pytest.raises(CandidateError, match="citation_scope_mismatch"):
        run_compact(*wrong_term, MockCompact(lambda context: draft(pick(context))))
    with pytest.raises(CandidateError, match="requested_identifier_absent"):
        run_compact(*synthetic_context("What is 26EE2030?"), MockCompact(lambda context: draft(pick(context))))


def test_duplicate_span_from_overlapping_chunks_keeps_original_provenance():
    item = Excerpt(excerpt_id="E1", evidence_id="S1", document_id="source", document_sha256="digest",
                   page=2, segment=0, start=4, end=7, quote="abc")
    duplicate = item.model_copy(update={"excerpt_id": "E2", "evidence_id": "S2"})
    same_text_other_page = item.model_copy(update={"excerpt_id": "E3", "page": 3})
    assert distinct_excerpts({"E1": item, "E2": duplicate, "E3": same_text_other_page}) == {
        "E1": item, "E3": same_text_other_page,
    }


def test_saved_named_faq_enters_request_capture_and_historical_applicability_stays_guarded():
    if not PACKET.is_file():
        pytest.skip("This replay requires the archived development packet.")
    saved = SavedContexts()
    with pytest.raises(RequestCaptured) as caught:
        run_compact(*saved.context("P4-DS02", condition="bge_D"), saved.sources, CaptureRequest())
    user = json.loads(caught.value.body["messages"][1]["content"])
    assert any("register for at least one more semester" in quote
               for group in user["sources"] for quote in group["excerpts"].values())
    for condition in saved.replay["conditions"]:
        for mode in ("heuristic", "tokenizer"):
            fixed = saved.context("P4-DN09", condition=condition, mode=mode)
            result = run_compact(*fixed, saved.sources, CaptureRequest())
            assert result.decision_code == "current_scope_unverified" and result.citations == []


def test_hosted_response_replay_recognizes_compact_schema_without_network(monkeypatch):
    draft_json = json.dumps(draft({"part_id": "P1", "excerpt_id": 1}))
    response = httpx.Response(200, json={
        "model": hosted_pilot.GROQ_MODEL, "choices": [{"finish_reason": "stop", "message": {"content": draft_json}}],
        "usage": {"prompt_tokens": 1500, "completion_tokens": 30, "total_tokens": 1530},
    })

    def replay(fixed, _sources, generator, _settings):
        assert fixed.engine == VERSION and generator.generate().content == draft_json
        return SimpleNamespace(status="answered", model_dump=lambda **_: {"answer": "synthetic"})

    monkeypatch.setattr(hosted_pilot, "run_comparison_case", replay)
    row = {"sizes": {"prompt_estimate_messages_schema": 1400, "prompt_estimate_full_wire": 1462,
                     "completion_reserve": 1024, "reserved_total": 2486}}
    captured = hosted_pilot.response_record(response, 1, row, SimpleNamespace(engine=VERSION), None, None)
    assert captured["schema_compliance"] and captured["classification"] == "validated_awaiting_semantic_review"
    assert all(value is None for value in captured["independent_judgments"].values())


def test_worksheet_separates_oracles_and_leaves_judgments_empty():
    regular_ids = {f"P4-DEV{i:02}" for i in range(30)}
    rows = {}
    for cohort, ids in (("regular_development", sorted(regular_ids)), ("oracle", sorted(regular_ids)[:2])):
        for case_id in ids:
            key = f"{case_id}@oracle" if cohort == "oracle" else case_id
            rows[key] = {"review_id": key, "cohort": cohort, "review_status": "not_submitted",
                         "case": {"case_id": case_id, "question": "Question?", "required_facts": []},
                         "response_status": "answered"}
    packet = {"identity": {"split": "development", "run_sha256": "fixture"}, "records": rows}
    rendered = render_worksheet(packet, regular_ids)
    assert rendered.split("## Oracle controls (2)")[1].count("@oracle") == 2
    assert sum(line.endswith("| | | | | |") for line in rendered.splitlines()) == 32
    rows["P4-DEV00"]["review_status"] = "fully_assessed"
    with pytest.raises(ValueError, match="unjudged"):
        render_worksheet(packet, regular_ids)
