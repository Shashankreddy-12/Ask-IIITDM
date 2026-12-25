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
    ({"disposition": "answer", "answer": "Need 85%.", "clarification_question": "",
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


def test_grounded_dispositions_clarify_out_of_scope_not_found():
    item = _ev(1, "1" * 64, "Some text.")
    for payload, exp_status, exp_disp, needle in [
        ({"disposition": "clarify", "answer": "", "clarification_question": "Which semester do you mean?", "citations": []},
         "needs_clarification", "clarify", "Which semester do you mean?"),
        ({"disposition": "out_of_scope", "answer": "That is outside campus documents.", "clarification_question": "", "citations": []},
         "insufficient_evidence", "out_of_scope", "outside campus documents"),
        ({"disposition": "not_found", "answer": "", "clarification_question": "", "citations": []},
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
        "disposition": "answer",
        "answer": "Both ordinances state 85% [S1] [S2].",
        "clarification_question": "",
        "citations": [
            {"evidence_id": "S1", "quote": "Minimum attendance is 85%."},
            {"evidence_id": "S2", "quote": "Minimum attendance is 85%."},
        ],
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
