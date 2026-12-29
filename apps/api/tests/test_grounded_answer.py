"""Unit tests for grounded answer mode, validation codes, guards, and error logging."""

import asyncio
import json
from unittest.mock import patch

import httpx
import pytest
from starlette.responses import JSONResponse

from apps.api.app.answering.contracts import AnswerRequest
from apps.api.app.answering.generation import Completion, GenerationError
from apps.api.app.answering.grounded import (
    GroundedAnswerService,
    validate_grounded_draft,
)
from apps.api.app.core.config import PipelineSettings
from apps.api.app.retrieval.service import Evidence, MetadataFilters, RetrievalResult, RetrievalTiming
from deploy.staging.app import Operations, result_metadata
from scripts.documents import Document
from scripts.preprocessing.models import Config, Span

DIGEST = "a" * 64
DIGEST_B = "b" * 64


def _doc(doc_id="faq-2025", title="FAQ 2025", doc_type="faq", programme="B.Tech", term=None, status="verified"):
    return Document(
        document_id=doc_id, title=title, document_type=doc_type,
        source_url="https://old.iiitdm.ac.in/example.pdf", filename=f"{doc_id}.pdf",
        department=None, programme=programme, applicable_batches=None, curriculum_year=2025,
        publication_date=None, effective_from=None, effective_to=None, academic_term=term,
        version_label=None, metadata_verification_status=status,
    )


def _ev(rank, cid, text, doc=None, pages=None, lims=None):
    doc = doc or _doc()
    pages = pages or [1]
    sources = [Span(page=p, segment=0, start=0, end=len(text)) for p in pages]
    return Evidence(
        rank=rank, chunk_id=cid, sha256=DIGEST, strategy="fixed", embedding_text=text,
        token_count=max(1, len(text.split())), page_start=pages[0], page_end=pages[-1],
        pages=pages, sources=sources, section_path=[], methods=["native"],
        config=Config(size=400, overlap=50), warnings=[], limitation_ids=lims or [],
        document=doc, cosine_distance=0.1, cosine_similarity=0.9,
    )


def _retrieval(items, limitations=None):
    return RetrievalResult(
        snapshot_id=DIGEST, configuration_id=DIGEST_B, strategy="fixed",
        filters=MetadataFilters(), limitations=limitations or {"limitations": []},
        timings=RetrievalTiming(query_embedding_ms=1.0, database_search_ms=1.0, end_to_end_ms=2.0),
        results=items,
    )


class _StubRetriever:
    def __init__(self, result):
        self.result = result

    def retrieve(self, request):
        return self.result


class _StubGenerator:
    provider = "stub"
    model = "stub-model"

    def __init__(self, payload):
        self.payload = payload
        self.calls = 0

    def generate(self, messages, schema, settings):
        self.calls += 1
        assert "claims" in schema["properties"]
        return Completion(json.dumps(self.payload), "stop", 5.0)


def _est(messages, question):
    return len(json.dumps(messages)) // 4 + 512


def test_grounded_answer_mode_default_is_extractive():
    with patch.dict("os.environ", {}, clear=False):
        assert PipelineSettings(_env_file=None).answer_mode == "extractive"
    with patch.dict("os.environ", {"ASK_IIITDM_ANSWER_MODE": "grounded"}):
        assert PipelineSettings(_env_file=None).answer_mode == "grounded"


def test_grounded_answer_accepts_valid_quote_across_line_wrap():
    item = _ev(1, "1" * 64, "A student must maintain\nat least 85% attendance in 25CS3001.")
    comp = Completion(json.dumps({
        "disposition": "answer",
        "answer": "You need at least 85% attendance in 25CS3001 [S1].",
        "clarification_question": "",
        "citations": [{"evidence_id": "S1", "quote": "at least 85% attendance in 25CS3001"}],
    }), "stop", 5.0)
    status, disp, text, ids, quotes = validate_grounded_draft(comp, {"S1": item})
    assert (status, disp, ids) == ("answered", "answer", ["S1"])
    assert quotes["S1"] == ["at least 85% attendance in 25CS3001"]


@pytest.mark.parametrize("payload,expected_code", [
    ({"disposition": "answer", "answer": "Need 75% [S1].", "clarification_question": "",
      "citations": [{"evidence_id": "S1", "quote": "at least 85% attendance"}]}, "unsupported_number"),
    ({"disposition": "answer", "answer": "Course 25CS9999 covers OS [S1].", "clarification_question": "",
      "citations": [{"evidence_id": "S1", "quote": "at least 85% attendance"}]}, "unsupported_course_code"),
    ({"disposition": "answer", "answer": "Need 85% [S1].", "clarification_question": "",
      "citations": [{"evidence_id": "S1", "quote": "invented text 85%"}]}, "quote_not_in_chunk"),
    ({"disposition": "answer", "answer": "Need 85% [S2].", "clarification_question": "",
      "citations": [{"evidence_id": "S2", "quote": "85%"}]}, "unknown_citation_id"),
    ({"disposition": "answer", "answer": "Need 85% [S2].", "clarification_question": "",
      "citations": [{"evidence_id": "S1", "quote": "at least 85% attendance"}]}, "missing_inline_citation"),
    ({"disposition": "clarify", "answer": "", "clarification_question": "", "citations": []}, "invalid_disposition_payload"),
    ({"disposition": "not_found", "answer": "", "clarification_question": "",
      "citations": [{"evidence_id": "S1", "quote": "at least 85% attendance"}]}, "invalid_disposition_payload"),
])
def test_grounded_validation_rejects_with_specific_error_codes(payload, expected_code):
    item = _ev(1, "1" * 64, "A student must maintain at least 85% attendance in 25CS3001.")
    comp = Completion(json.dumps(payload), "stop", 5.0)
    with pytest.raises(GenerationError) as exc:
        validate_grounded_draft(comp, {"S1": item})
    assert exc.value.code == expected_code
    assert exc.value.http_status == 502


def test_grouped_sources_keep_inline_order_and_validate_both_quotes():
    items = [_ev(1, "1" * 64, "Minimum is 85%."), _ev(2, "2" * 64, "Approved floor is 75%.")]
    result = GroundedAnswerService(_StubRetriever(_retrieval(items)), _StubGenerator({
        "disposition": "answer", "clarification_question": "",
        "claims": [{"text": "Approved floor 75%, normal rule 85%.", "refs": ["S2:1", "S1:1"]}],
    }), estimator=_est).answer(AnswerRequest(query="Which attendance rules apply?"))
    assert result.answer.endswith("[S2] [S1].")
    assert [c.evidence_id for c in result.citations] == ["S2", "S1"]


def test_grounded_separates_student_percentage_and_renders_verified_source():
    item = _ev(1, "1" * 64, "Minimum attendance is 85%.")
    generator = _StubGenerator({
        "disposition": "answer", "clarification_question": "",
        "claims": [{"text": "You entered 84.3%. The usual requirement is 85%.", "refs": ["S1:1"]}],
    })
    service = GroundedAnswerService(_StubRetriever(_retrieval([item])), generator, estimator=_est)
    result = service.answer(AnswerRequest(query="My attendance is 84.3%, does it round up?"))
    assert result.answer == "You entered 84.3%. The usual requirement is 85% [S1]."
    assert result.citations[0].quotes == ["Minimum attendance is 85%."]
    assert generator.calls == 1


@pytest.mark.parametrize("answer,query,ids,code", [
    ("The minimum is 81% [S1].", "I have 81%", ["S1"], "unsupported_number"),
    ("You entered 81%. Minimum 81%.", "I have 81%", ["S1"], "unsupported_number"),
    ("You entered 81%. Minimum 85%.", "I have 181%", ["S1"], "unsupported_number"),
    ("You entered 81%. Minimum 85%.", "I have 81 credits", ["S1"], "unsupported_number"),
    ("You entered 81%. [S1]", "I have 81%", ["S1"], "invalid_disposition_payload"),
    ("Minimum 85%.", "", ["S1", "S2"], "missing_inline_citation"),
    ("Minimum 85% [S1].", "", ["S1", "S2"], "missing_inline_citation"),
    ("Minimum 85% [s1].", "", ["S1"], "missing_inline_citation"),
])
def test_grounded_rejects_unverified_policy_or_ambiguous_reference(answer, query, ids, code):
    evidence = {cid: _ev(i, str(i) * 64, "Minimum 85%.") for i, cid in enumerate(ids, 1)}
    payload = {
        "disposition": "answer", "answer": answer, "clarification_question": "",
        "citations": [{"evidence_id": cid, "quote": "Minimum 85%."} for cid in ids],
    }
    with pytest.raises(GenerationError) as exc:
        validate_grounded_draft(Completion(json.dumps(payload), "stop", 5.0), evidence, query=query)
    assert exc.value.code == code


def test_grounded_dispositions_clarify_out_of_scope_not_found():
    item = _ev(1, "1" * 64, "Some text.")
    for payload, exp_status, exp_disp, needle in [
        ({"disposition": "clarify", "clarification_question": "Which semester do you mean?", "claims": []},
         "needs_clarification", "clarify", "Which semester do you mean?"),
        ({"disposition": "out_of_scope", "clarification_question": "", "claims": []},
         "insufficient_evidence", "out_of_scope", "outside"),
        ({"disposition": "not_found", "clarification_question": "", "claims": []},
         "insufficient_evidence", "not_found", "could not find enough"),
    ]:
        svc = GroundedAnswerService(_StubRetriever(_retrieval([item])), _StubGenerator(payload), estimator=_est)
        res = svc.answer(AnswerRequest(query="Test question?", strategy="fixed"))
        assert res.status == exp_status and res.disposition == exp_disp and needle in res.answer


def test_grounded_skips_forced_programme_clarification_for_attendance():
    registry = {"limitations": [{
        "id": "historical_regulation_applicability",
        "limitation": "Historical ordinance.",
        "sources": [{"document_id": "btech-ordinance", "pages": [1]}, {"document_id": "dd-ordinance", "pages": [1]}],
    }]}
    e1 = _ev(1, "1" * 64, "Minimum attendance is 85%.", doc=_doc("btech-ordinance", "B.Tech Ordinance", "ordinance", "B.Tech", status="partial"))
    e2 = _ev(2, "2" * 64, "Minimum attendance is 85%.", doc=_doc("dd-ordinance", "DD Ordinance", "ordinance", "Dual Degree", status="partial"))
    gen = _StubGenerator({
        "disposition": "answer", "clarification_question": "",
        "claims": [{"text": "Both ordinances state 85%.", "refs": ["S1:1", "S2:1"]}],
    })
    svc = GroundedAnswerService(_StubRetriever(_retrieval([e1, e2], registry)), gen, estimator=_est)
    res = svc.answer(AnswerRequest(query="What is the minimum attendance?", strategy="fixed"))
    assert gen.calls == 1
    assert res.status == "answered" and res.disposition == "answer"
    assert len(res.citations) == 2
    assert res.citations[0].quotes == ["Minimum attendance is 85%."]


def test_grounded_preserves_nss_conflict_and_current_applicability_guards():
    nss_reg = {"limitations": [{
        "id": "btech_nss_makeup_rate", "limitation": "Conflicting NSS rules.",
        "sources": [{"document_id": "btech-ordinance", "pages": [27, 28]}],
    }]}
    e_nss = _ev(1, "1" * 64, "NSS four NSO classes. NSS two classes.", doc=_doc("btech-ordinance", "B.Tech", "ordinance", "B.Tech", status="partial"), pages=[27, 28], lims=["btech_nss_makeup_rate"])
    gen1 = _StubGenerator({"disposition": "not_found", "answer": "", "clarification_question": "", "citations": []})
    res1 = GroundedAnswerService(_StubRetriever(_retrieval([e_nss], nss_reg)), gen1, estimator=_est).answer(
        AnswerRequest(query="How many makeup classes for a missed B.Tech NSS class?", strategy="fixed"),
    )
    assert res1.status == "conflicting_evidence" and res1.disposition == "conflict" and gen1.calls == 0

    hist_reg = {"limitations": [{
        "id": "historical_regulation_applicability", "limitation": "Historical.",
        "sources": [{"document_id": "btech-ordinance", "pages": [21]}],
    }]}
    e_hist = _ev(1, "2" * 64, "R.7.1 credit load.", doc=_doc("btech-ordinance", "B.Tech", "ordinance", "B.Tech", status="partial"), pages=[21], lims=["historical_regulation_applicability"])
    gen2 = _StubGenerator({"disposition": "not_found", "answer": "", "clarification_question": "", "citations": []})
    res2 = GroundedAnswerService(_StubRetriever(_retrieval([e_hist], hist_reg)), gen2, estimator=_est).answer(
        AnswerRequest(query="Does historical B.Tech R.7.1 still set the semester credit load for my current cohort?", strategy="fixed"),
    )
    assert res2.status == "insufficient_evidence" and res2.disposition == "not_found" and gen2.calls == 0


def test_result_metadata_logs_specific_error_code_and_active_filter_names(caplog):
    body = json.dumps({"detail": {"code": "quote_not_in_chunk", "message": "bad quote"}}).encode()
    meta = result_metadata("/answer", [{"status": 502}, {"type": "http.response.body", "body": body}])
    assert meta == {"error": "invalid_answer", "error_code": "quote_not_in_chunk"}

    async def run():
        async def app(scope, receive, send):
            await receive()
            await JSONResponse({"detail": {"code": "unsupported_number", "message": "bad num"}}, status_code=502)(scope, receive, send)

        ops = Operations(app)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=ops), base_url="http://local") as c:
            r = await c.post("/answer", json={"query": "q", "filters": {"cohort": "UG/DD 2026", "programme": ""}})
            assert r.status_code == 502

    with caplog.at_level("INFO", logger="ask.staging"):
        asyncio.run(run())
    logged = json.loads(caplog.records[-1].message)
    assert logged["error_code"] == "unsupported_number"
    assert logged["active_filters"] == ["cohort"]


@pytest.mark.parametrize("body,refs,reason", [
    ("Attendance is 75%.", ["S1:1"], "unsupported_number"),
    ("Course 25ME1001 is available.", ["S1:1"], "unsupported_course_code"),
    ("Attendance is 85%.", ["S1:9"], "unknown_citation_id"),
    ("Attendance is 85% [S2].", ["S1:1"], "invalid_disposition_payload"),
    ("Attendance is 85%.", [], "invalid_disposition_payload"),
])
def test_each_claim_must_use_its_own_evidence(body, refs, reason):
    item = _ev(1, "3" * 64, "Normal attendance 85%.\n\nApproved exception 75%.")
    plan = {"disposition": "answer", "clarification_question": "", "claims": [
        {"text": body, "refs": refs},
        {"text": "Exception 75%.", "refs": ["S1:2"]},
    ]}
    with pytest.raises(GenerationError) as exc:
        validate_grounded_draft(Completion(json.dumps(plan), "stop", 5.0), {"S1": item}, planned=True)
    assert exc.value.code == reason


def test_verified_partial_answer_and_followup_are_preserved():
    item = _ev(1, "1" * 64, "Minimum 85%.\n\nAsk the adviser.")
    plan = {"disposition": "answer", "clarification_question": "Which term?", "claims": [
        {"text": "Minimum 85%.", "refs": ["S1:1"]},
    ]}
    result = GroundedAnswerService(_StubRetriever(_retrieval([item])), _StubGenerator(plan), estimator=_est).answer(
        AnswerRequest(query="What is the attendance rule and when do classes start?"))
    assert result.answer == "Minimum 85% [S1].\n\nWhich term?"
    assert result.citations[0].quotes == ["Minimum 85%."]


@pytest.mark.parametrize("query,claim,source", [
    ("I paid my fees. Who issues my receipt?", "Ask Academics.", "Submit leave to Academics."),
    ("How do I join a society?", "Selection requires an interview.", "Club directory: Students Society."),
])
def test_nearby_contact_or_directory_cannot_establish_procedure(query, claim, source):
    item = _ev(1, "4" * 64, source)
    draft = {"disposition": "answer", "claims": [{"text": claim, "refs": ["S1:1"]}],
             "clarification_question": ""}
    result = validate_grounded_draft(Completion(json.dumps(draft), "stop", 1), {"S1": item}, query=query, planned=True)
    assert result[0] == "insufficient_evidence"
    assert not result[3] and not result[4]


def test_truncation_has_a_distinct_reason_without_a_second_generation():
    with pytest.raises(GenerationError) as err:
        validate_grounded_draft(Completion("{", "length", 2), {}, planned=True)
    assert err.value.code == "model_output_truncated"

@pytest.mark.parametrize("query,expected", [
    ("my attndance is 81%", "needs_clarification"),
    ("When is the deadline?", "insufficient_evidence"),
])
def test_rejected_claim_never_reaches_student(query, expected, caplog):
    item = _ev(1, "1" * 64, "Minimum 85%.")
    plan = {"disposition": "answer", "clarification_question": "", "claims": [
        {"text": "Minimum 81%.", "refs": ["S1:1"]},
    ]}
    service = GroundedAnswerService(_StubRetriever(_retrieval([item])), _StubGenerator(plan), estimator=_est)
    result = service.answer(AnswerRequest(query=query))
    assert result.status == expected
    assert not result.citations and "81" not in result.answer
    assert "unsupported_number" in caplog.text


def test_scoped_partial_preserves_only_verified_claims(caplog):
    rules = _ev(1, "1" * 64, "Changes close in August.")
    unrelated = _ev(2, "2" * 64, "Submit leave applications here.")
    plan = {"disposition": "answer", "missing": [], "clarification_question": "", "claims": [
        {"text": "Changes close in August.", "refs": ["S1:1"]},
        {"text": "Late drops appear on the transcript.", "refs": ["S1:1"]},
        {"text": "Submit within 14 days.", "refs": ["S2:1"]},
        {"text": "All students qualify.", "refs": ["S9:1"]},
    ]}
    generator = _StubGenerator(plan)
    service = GroundedAnswerService(_StubRetriever(_retrieval([rules, unrelated])), generator, estimator=_est)
    result = service.answer(AnswerRequest(query="Can I withdraw and will it appear on my transcript?"))
    assert "Changes close in August (B.Tech, 2025 curriculum) [S1]." in result.answer
    assert "academic record" in result.answer
    assert "Late drops" not in result.answer and "14" not in result.answer
    assert [c.evidence_id for c in result.citations] == ["S1"]
    assert "unsupported_number" in caplog.text and "unknown_citation_id" in caplog.text
    assert generator.calls == 1


def test_conflicting_curricula_require_independent_claims():
    new = _ev(1, "1" * 64, "Total 157 credits.")
    old = _ev(2, "2" * 64, "Total 166 credits.", doc=_doc().model_copy(update={"curriculum_year": 2020}))
    plan = {"disposition": "answer", "missing": [], "clarification_question": "Which curriculum applies?", "claims": [
        {"text": "Either total works.", "refs": ["S1:1", "S2:1"]},
        {"text": "The total is 157 credits.", "refs": ["S1:1"]},
        {"text": "The total is 166 credits.", "refs": ["S2:1"]},
    ]}
    service = GroundedAnswerService(_StubRetriever(_retrieval([new, old])), _StubGenerator(plan), estimator=_est)
    result = service.answer(AnswerRequest(query="What are the degree credit totals?"))
    assert "Either" not in result.answer
    assert "157 credits (B.Tech, 2025 curriculum)" in result.answer
    assert "166 credits (B.Tech, 2020 curriculum)" in result.answer
    assert result.answer.endswith("Which curriculum applies?")


def test_unrelated_faq_entries_cannot_supply_scheme_grade_rules():
    items = [
        _ev(1, "1" * 64, "A maximum of only 9 credits can be transferred from NPTEL."),
        _ev(2, "2" * 64, "Completed Honors courses are accounted under PEC."),
        _ev(3, "3" * 64, "In-house electives are considered for CGPA calculation."),
    ]
    plan = {"disposition": "answer", "missing": [], "clarification_question": "", "claims": [
        {"text": "NPTEL courses are counted in the CGPA calculation.", "refs": ["S3:1"]},
        {"text": "Completed Honors courses are recorded under PEC.", "refs": ["S2:1"]},
        {"text": "A maximum of 9 credits can be transferred from NPTEL.", "refs": ["S1:1"]},
    ]}
    service = GroundedAnswerService(_StubRetriever(_retrieval(items)), _StubGenerator(plan), estimator=_est)
    result = service.answer(AnswerRequest(query="Does NPTEL affect my CGPA, is an H recorded, and how many credits transfer?"))
    assert "9 credits" in result.answer and "academic record" in result.answer
    assert "couldn't verify the effect" in result.answer
    assert "counted" not in result.answer and "Honors" not in result.answer
    assert [c.evidence_id for c in result.citations] == ["S1"]


def test_opt_in_trace_separates_scope_year_from_unverified_policy_values():
    from apps.api.app.answering.grounded import GroundedTrace

    item = _ev(1, "1" * 64, "Total 157 credits.\n\nRegister for another semester.")
    plan = {"disposition": "answer", "missing": [], "clarification_question": "", "claims": [
        {"text": "The curriculum for 2025 requires 157 credits.", "refs": ["S1:1"]},
        {"text": "The curriculum for 2025 requires 199 credits.", "refs": ["S1:1"]},
        {"text": "The curriculum for 2020 requires 157 credits.", "refs": ["S1:1"]},
        {"text": "Register for another semester at 157 credits.", "refs": ["S1:2"]},
    ]}
    trace = GroundedTrace()
    service = GroundedAnswerService(_StubRetriever(_retrieval([item])), _StubGenerator(plan), estimator=_est)
    result = service.answer(AnswerRequest(query="How many credits are required?"), trace=trace)
    assert json.loads(trace.draft) == plan
    assert trace.decision_reason == "answered"
    assert trace.checks[0]["reason"] == "accepted"
    assert trace.checks[0]["passages"] == {"S1:1": "Total 157 credits."}
    assert [entry["unmatched_numbers"] for entry in trace.checks] == [[], ["199"], ["2020"], ["157"]]
    assert "157 credits" in result.answer and "199" not in result.answer
    assert "checks" not in result.model_dump() and "draft" not in result.model_dump()


def test_student_percentage_is_not_a_policy_condition():
    from apps.api.app.answering.grounded import GroundedTrace

    plan = {"disposition": "answer", "missing": [], "clarification_question": "", "claims": [
        {"text": "A student with 81% attendance must submit Form E6.", "refs": ["S1:1"]},
    ]}
    item = _ev(1, "1" * 64, "Hospital leave requires Form E6.")
    trace = GroundedTrace()
    service = GroundedAnswerService(_StubRetriever(_retrieval([item])), _StubGenerator(plan), estimator=_est)
    result = service.answer(AnswerRequest(query="My attendance is 81%."), trace=trace)
    assert trace.decision_reason == "unsupported_number"
    assert trace.checks[0]["unmatched_numbers"] == ["81"]
    assert "81" not in result.answer


def test_evidence_selection_keeps_versions_and_rejects_excluded_references():
    from apps.api.app.answering.grounded import GroundedTrace

    items = [
        _ev(1, "1" * 64, "Total | 157 | 100", doc=_doc(doc_type="curriculum")),
        _ev(2, "2" * 64, "Total | 166 | 100", doc=_doc(doc_type="curriculum").model_copy(update={"curriculum_year": 2020})),
        _ev(3, "3" * 64, "Course lab fee 100."),
    ]
    plan = {"disposition": "answer", "missing": [], "clarification_question": "", "claims": [
        {"text": "Total 157 credits.", "refs": ["S1:1"]},
        {"text": "Total 166 credits.", "refs": ["S2:1"]},
        {"text": "The lab fee is 100.", "refs": ["S3:1"]},
    ]}
    trace = GroundedTrace()
    svc = GroundedAnswerService(_StubRetriever(_retrieval(items)), _StubGenerator(plan), estimator=_est)
    result = svc.answer(AnswerRequest(query="What are the total degree credits?"), trace=trace)
    assert set(trace.selected) == {"S1:1", "S2:1"}
    assert "166" in result.answer and "157" in result.answer and "lab fee" not in result.answer
    assert trace.checks[-1]["reason"] == "unknown_citation_id"


def test_personal_percentage_is_separate_from_official_threshold():
    from apps.api.app.answering.grounded import grounded_messages

    messages = grounded_messages(AnswerRequest(query="My attendance is 81%. Is the threshold 85%?"), {}, [])
    assert "81%" not in messages[1]["content"] and "85%" in messages[1]["content"]


def test_dated_window_has_a_verbatim_source_and_no_transcript_inference():
    quote = "ADD/DROP of elective courses is permitted during 06.08.2025-08.08.2025."
    item = _ev(1, "1" * 64, quote, doc=_doc(doc_type="circular", term="Jul-Nov 2025"))
    generator = _StubGenerator({})
    svc = GroundedAnswerService(_StubRetriever(_retrieval([item])), generator, estimator=_est)
    result = svc.answer(AnswerRequest(query="If I drop now, will my transcript change?"))
    assert generator.calls == 0 and "Jul-Nov 2025" in result.answer
    assert "couldn't verify" in result.answer and result.citations[0].quotes == [quote]


def test_credit_table_completes_omitted_version_and_checks_sum():
    from apps.api.app.answering.evidence import curriculum_totals

    items = [
        _ev(1, "1" * 64, "Total | 22 | 21 | 23 | 22 | 22 | 23 | 15 | 9 | 157 | 100", doc=_doc(doc_type="curriculum")),
        _ev(2, "2" * 64, "| Total | 25 | 25 | 25 | 25 | 21 | 21 | 12 | 12 | 166.0 | 100.0 |",
            doc=_doc(doc_type="curriculum").model_copy(update={"curriculum_year": 2020})),
    ]
    query = "What are the total graduation credits?"
    plan = {"disposition": "answer", "missing": [], "clarification_question": "",
            "claims": [{"text": "Total 157 credits.", "refs": ["S1:1"]}]}
    svc = GroundedAnswerService(_StubRetriever(_retrieval(items)), _StubGenerator(plan), estimator=_est)
    answer = svc.answer(AnswerRequest(query=query))
    assert "157 credits" in answer.answer and "166 credits" in answer.answer
    assert len(answer.citations) == 2
    assert not curriculum_totals(query, {"S1": items[0]}, {"S1:1": items[0].embedding_text.replace("157", "159")})


@pytest.mark.parametrize("text, accepted", [
    ("For Jan‑May 2026 the split is 50% each.", True),
    ("Under the 2025 curriculum the split is 50% each.", True),
    ("For Jan-May 2025 the split is 50% each.", False),
    ("The deadline is in 2026.", False),
    ("For Jan-May 2026 the charge is 2026.", False),
    ("The 2025 curriculum awards 2025 credits.", False),
])
def test_scope_never_justifies_unrelated_numbers(text, accepted):
    item = _ev(1, "1" * 64, "The assessment split is 50% each.", doc=_doc(term="Jan-May 2026"))
    plan = {"disposition": "answer", "missing": [], "clarification_question": "",
            "claims": [{"text": text, "refs": ["S1:1"]}]}
    svc = GroundedAnswerService(_StubRetriever(_retrieval([item])), _StubGenerator(plan), estimator=_est)
    result = svc.answer(AnswerRequest(query="What is the assessment split?"))
    assert (result.status == "answered") == accepted


def test_course_lookup_respects_programme_year_and_credit_column():
    from apps.api.app.retrieval.course_tables import course_rows, course_scope
    query = "In ECE 2025 what semester is Field Practice and how many credits?"
    table = ("Semester 4\nS.No | Code | Name | Category | L | T | P | C\n"
             "2 | EC2000 | Field Practice | PCC | 0 | 0 | 16 | 0")
    scope = course_scope(query)
    assert not list(course_rows(query, "bt-me-2025", table, scope))
    assert not list(course_rows(query, "bt-ece-2020", table, scope))
    assert not list(course_rows(query, "bt-ece-2025", table[11:], scope))
    assert not list(course_rows(query, "bt-ece-2025", table.replace("P | C", "C | P"), scope))
    item = _ev(1, "1" * 64, table, doc=_doc("bt-ece-2025", "ECE", "curriculum", "B.Tech ECE"))
    generator = _StubGenerator({})
    svc = GroundedAnswerService(_StubRetriever(_retrieval([item])), generator, estimator=_est)
    result = svc.answer(AnswerRequest(query=query))
    assert generator.calls == 0
    assert "Semester 4 for 0 credits" in result.answer
    assert result.citations[0].quotes == [table]


def test_notice_retains_conditional_floor_and_approval():
    text = ("At least 90% attendance is expected. An additional 5% leave approved by the competent Authority "
            "on the grounds of medical rest (with proof) is possible. A minimum of 85% attendance is required.")
    item = _ev(1, "1" * 64, text, doc=_doc(doc_type="circular", term="Jan-May 2026"))
    plan = {"disposition": "answer", "missing": [], "clarification_question": "",
            "claims": [{"text": "Attendance required is 90%.", "refs": ["S1:1"]}]}
    svc = GroundedAnswerService(_StubRetriever(_retrieval([item])), _StubGenerator(plan), estimator=_est)
    answer = svc.answer(AnswerRequest(query="What attendance is needed?"))
    assert "90%" in answer.answer and "85%" in answer.answer and "approval" in answer.answer
    assert answer.citations[0].quotes == [text]


def test_complete_notice_keeps_medical_steps_and_asks_for_approval():
    text = ("At least 90% attendance is expected. An additional 5% leave approved by the competent Authority "
            "on the grounds of medical rest (with proof) is possible. A minimum of 85% attendance is required. "
            "Submit Form E6.")
    item = _ev(1, "1" * 64, text, doc=_doc(doc_type="circular"))
    plan = {"disposition": "answer", "missing": [], "clarification_question": "Was E6 submitted?", "claims": [
        {"text": "90% is usual. Approval requires Form E6 and a minimum of 85%.", "refs": ["S1:1"]},
    ]}
    svc = GroundedAnswerService(_StubRetriever(_retrieval([item])), _StubGenerator(plan), estimator=_est)
    result = svc.answer(AnswerRequest(query="What attendance is needed?"))
    assert "Form E6" in result.answer and "approved?" in result.answer
