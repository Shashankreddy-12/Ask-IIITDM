"""Exercise public wire shapes while keeping evidence and coverage internal."""

from copy import deepcopy
import json

from fastapi.testclient import TestClient
import pytest

from apps.api.app.answering.contracts import AnswerRequest
from apps.api.app.answering.coverage import HISTORICAL, NSS, assess_coverage
from apps.api.app.answering.public_context import provider_messages, public_qualifications
from apps.api.app.answering.service import AnswerService, answer_service
from apps.api.app.answering.validation import resolve_citations
from apps.api.app.main import app
from apps.api.app.retrieval.service import retrieval_service
from apps.api.tests.test_answering import Provider, REGISTRY, Retriever, evidence
from apps.api.tests.test_reliable_answer import synthetic_context
from scripts.audit_reliable_answer import SavedContexts
from scripts.evaluation.compact_answer import run_compact
from scripts.evaluation.hosted_readiness import CaptureRequest, RequestCaptured
from scripts.evaluation.reliable_answer import run_candidate
from scripts.prepare_sanitized_pilot import inspect_payload

INTERNAL = "INTERNAL_NOTE_SENTINEL"
PROCESSING = "D:/private/BUILD_SENTINEL.log"


def test_public_answer_and_retrieval_keep_scope_text_and_provenance(monkeypatch):
    item = evidence(1, doc="calendar-jul-nov-2026-new", pages=(2, 3), warnings=[PROCESSING],
                    limitation_ids=[HISTORICAL, INTERNAL])
    item = item.model_copy(update={"document": item.document.model_copy(update={"verification_notes": INTERNAL}),
                                  "section_path": [PROCESSING]})
    registry = deepcopy(REGISTRY)
    registry["source_index"] = PROCESSING
    for entry in registry["limitations"]:
        entry["limitation"] = INTERNAL
    retriever = Retriever(item)
    retrieve = retriever.retrieve
    retriever.retrieve = lambda request: retrieve(request).model_copy(update={"limitations": registry})
    generator = Provider()
    monkeypatch.setitem(app.dependency_overrides, answer_service, lambda: AnswerService(retriever, generator))
    monkeypatch.setitem(app.dependency_overrides, retrieval_service, lambda: retriever)

    with TestClient(app) as client:
        answer = client.post("/answer", json={"query": "What does the calendar say?"})
        hits = client.post("/retrieve", json={"query": "What does the calendar say?", "strategy": "fixed"})
    assert answer.status_code == hits.status_code == 200
    prompt = json.loads(generator.calls[0][0][1]["content"])
    for output in (json.dumps(prompt), answer.text, hits.text):
        assert INTERNAL not in output and PROCESSING not in output
    returned = answer.json()
    assert returned["status"] == "answered" and "[S1]" in returned["answer"]
    citation, = returned["citations"]
    hit, = hits.json()["results"]
    assert citation["evidence_id"] == "S1" and citation["academic_term"] == item.document.academic_term
    assert citation["document_hash"] == hit["sha256"] == item.sha256
    assert citation["pages"] == hit["pages"] == [2, 3]
    assert citation["sources"] == hit["sources"] == [span.model_dump() for span in item.sources]
    assert item.embedding_text == hit["embedding_text"] == prompt["evidence"][0]["text"]
    assert any(q["id"] == HISTORICAL and "current applicability" in q["detail"]
               for q in returned["qualifications"])
    assert any(q["id"].startswith("calendar_metadata:") for q in returned["qualifications"])
    assert hits.json()["limitations"]["limitations"] == prompt["coverage_registry"]["limitations"]


def test_internal_conflict_still_uses_both_exact_passages():
    item = evidence(1, doc="btech-ordinance", pages=(27, 28), limitation_ids=[NSS],
                    text="four NSO classes and two classes for each class missed")
    generator = Provider()
    result = AnswerService(Retriever(item), generator).answer(AnswerRequest(query="Can I make up missed NSS?"))
    assert result.status == "conflicting_evidence" and generator.calls == []
    assert "four NSO classes" in result.answer and "two classes for each class missed" in result.answer
    assert result.citations[0].pages == [27, 28]
    assert any(q.id == NSS and "conflicting NSS" in q.detail for q in result.qualifications)


@pytest.mark.parametrize("run", [run_candidate, run_compact])
def test_experimental_prompt_projects_calendar_note(run):
    context = synthetic_context(document_type="calendar", verification_notes=INTERNAL)
    with pytest.raises(RequestCaptured) as caught:
        run(*context, CaptureRequest())
    wire = caught.value.body["messages"][1]["content"]
    assert INTERNAL not in wire and "verification_notes" not in wire
    assert "Applications close" in wire


@pytest.mark.parametrize("case", ["P4-DN01", "P4-DN06", "P4-DN07"])
def test_saved_calendar_note_is_private_without_losing_public_scope(case, saved_contexts):
    request, retrieval, admitted = saved_contexts.context(case)
    note, = [item.document.verification_notes for item in admitted.values()]
    coverage = assess_coverage(request, retrieval, admitted)
    assert note and note in [entry.detail for entry in coverage.qualifications]
    assert all(note not in entry.detail for entry in public_qualifications(coverage.qualifications))
    assert note not in provider_messages(request, retrieval.limitations, admitted)[1]["content"]
    for citation in resolve_citations(list(admitted), admitted):
        assert note not in citation.model_dump_json() and citation.academic_term


@pytest.fixture(scope="module")
def saved_contexts():
    return SavedContexts()


def test_pilot_inspection_returns_categories_without_values():
    prompt = {"verification_notes": INTERNAL, "text": "Contact: reader@example.invalid"}
    body = {"messages": [{"role": "user", "content": json.dumps(prompt)}]}
    assert inspect_payload(body, {INTERNAL}) == {
        "categories": ["email", "internal_metadata_field", "raw_manifest_note"], "isbn_like_occurrences": 0,
    }
