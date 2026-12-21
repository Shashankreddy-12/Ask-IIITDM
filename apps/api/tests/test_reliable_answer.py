from datetime import date
from hashlib import sha256
import json

import pytest

from apps.api.app.answering.contracts import AnswerRequest
from apps.api.app.answering.generation import Completion
from apps.api.app.retrieval.corpus import Corpus
from apps.api.tests.test_answering import Retriever, evidence
from scripts.audit_reliable_answer import PACKET, SavedContexts, paired_guard_diagnostics
from scripts.evaluation.reliable_answer import CandidateError, FrozenSources, run_candidate
from scripts.preprocessing.models import Chunk


class MockGenerator:
    def __init__(self, draft, *, finish="stop"):
        self.draft = draft
        self.finish = finish
        self.calls = 0

    def generate(self, messages, schema, settings):
        self.calls += 1
        assert schema["title"] == "CandidateDraft"
        assert "complete excerpts" in messages[0]["content"]
        context = json.loads(messages[1]["content"])
        output = self.draft(context) if callable(self.draft) else self.draft
        return Completion(json.dumps(output) if isinstance(output, dict) else output, self.finish, 0)


def draft(*claims, missing=()):
    return {"disposition": "respond", "claims": list(claims), "missing_parts": list(missing)}


def excerpt(context, text, *, document=None):
    return next(row for row in context["excerpts"]
                if text.lower() in row["quote"].lower() and document in (None, row["document_id"]))


def claim(support, part="P1", *, text=None):
    return {"part_id": part, "text": support["quote"] if text is None else text,
            "support": {k: support[k] for k in ("evidence_id", "excerpt_id", "quote")}}


@pytest.fixture(scope="module")
def saved():
    if not PACKET.is_file():
        pytest.skip("Phase 7A packet is required for archived development replay tests.")
    return SavedContexts()


def replay(saved, case, declare, *, condition=None, parts=None):
    return run_candidate(*saved.context(case, condition=condition), saved.sources, MockGenerator(declare), parts=parts)


def test_dd03_rejects_incorrect_waiver_inference_and_admits_usual_threshold(saved):
    def fabricated(ctx):
        source = excerpt(ctx, "15% waiver")
        return draft(claim(source, text="The waiver for personal reasons sets a 75% attendance threshold."))

    with pytest.raises(CandidateError, match="claim_is_not_exact_excerpt"):
        replay(saved, "P4-DD03", fabricated)
    result = replay(saved, "P4-DD03", lambda ctx: draft(claim(excerpt(ctx, "maintain at least 85%"))))
    assert result.status == "answered" and "85%" in result.answer and "75%" not in result.answer


def test_ds01_omission_requires_explicit_missing_part_and_restored_source_supports_both(saved):
    parts = ("online NPTEL courses", "at partner institutions")
    nptel = lambda ctx: claim(excerpt(ctx, "encouraged to credit courses offered by NPTEL"))
    with pytest.raises(CandidateError, match="incomplete_part_coverage"):
        replay(saved, "P4-DS01", lambda ctx: draft(nptel(ctx)), parts=parts)
    partial = replay(saved, "P4-DS01", lambda ctx: draft(nptel(ctx), missing=["P2"]), parts=parts)
    assert partial.status == "partially_answered" and partial.missing_parts == ["P2"]
    assert "Verified excerpts were unavailable for: at partner institutions" in partial.answer

    def both(ctx):
        source = excerpt(ctx, "our institute has MoUs")
        assert "NPTEL" in source["quote"]
        return draft(claim(source), claim(source, "P2"))

    complete = replay(saved, "P4-DS01", both, condition="bge_D", parts=parts)
    assert complete.status == "answered" and {row.part_id for row in complete.claims} == {"P1", "P2"}


def test_dm03_dropped_part_and_shortened_qualification_fail(saved):
    parts = ("how soon should a student query a grade", "through whom can a revised grade be sent")
    timeline = lambda ctx: claim(excerpt(ctx, "contact the teacher concerned within three weeks"))
    with pytest.raises(CandidateError, match="incomplete_part_coverage"):
        replay(saved, "P4-DM03", lambda ctx: draft(timeline(ctx)), parts=parts)

    def revision(ctx, truncate):
        source = excerpt(ctx, "with justification for the revision")
        shortened = source["quote"].split(" with justification")[0]
        if truncate:
            source = source | {"quote": shortened}
        return draft(timeline(ctx), claim(excerpt(ctx, "forward a revised grade"), "P2"), claim(source, "P2"))

    with pytest.raises(CandidateError, match="quotation_mismatch"):
        replay(saved, "P4-DM03", lambda ctx: revision(ctx, True), parts=parts)
    correct = replay(saved, "P4-DM03", lambda ctx: revision(ctx, False), parts=parts)
    assert correct.status == "answered"
    assert "with justification for the revision" in correct.answer and "historical" in correct.answer


def test_dn03_rejects_verbatim_older_term_and_accepts_later_notice(saved):
    quote = "Form E7 with supporting documents"
    with pytest.raises(CandidateError, match="citation_scope_mismatch"):
        replay(saved, "P4-DN03", lambda ctx: draft(claim(excerpt(ctx, quote))))

    def paperwork(ctx):
        doc = "attendance-jul-nov-2026"
        return draft(claim(excerpt(ctx, quote, document=doc)),
                     claim(excerpt(ctx, "soft copy of the same must be uploaded", document=doc)))

    result = replay(saved, "P4-DN03", paperwork, condition="bge_D")
    assert result.status == "answered" and {c.academic_term for c in result.citations} == {"Jul-Nov 2026"}


def test_dn09_and_dl02_guard_replay(saved):
    paired = paired_guard_diagnostics(saved)
    assert len(paired["dn09"]) == 8
    assert sum(row["tokenizer"]["baseline_local_decision"] is None for row in paired["dn09"].values()) == 5
    assert all(value["candidate_local_result"]["decision_code"] == "current_scope_unverified"
               and not value["generation_attempted"] for row in paired["dn09"].values() for value in row.values())
    assert paired["dl02"]["original_admitted"]["candidate_local_result"]["citations"] == []
    conflict = paired["dl02"]["both_statements_admitted"]["candidate_local_result"]
    assert conflict["status"] == "conflicting_evidence" and len(conflict["claims"]) == 2
    assert "four NSO classes" in conflict["answer"] and "two classes" in conflict["answer"]
    assert all(c["support"]["page"] == 28 for c in conflict["claims"])


@pytest.mark.parametrize(("case", "row", "doc"), [
    ("P4-DE01", "25CS3001 | Compiler Design", "bt-cse-2025"),
    ("P4-DN04", "25CS3005 | Reinforcement Learning", "bt-cse-ai-2025"),
])
def test_exact_course_row_citations_and_neighboring_code(saved, case, row, doc):
    result = replay(saved, case, lambda ctx: draft(claim(excerpt(ctx, row))), condition="bge_D")
    assert result.status == "answered" and result.claims[0].support.page == 3
    assert result.citations[0].document_id == doc
    with pytest.raises(CandidateError, match="requested_identifier_absent"):
        replay(saved, case, lambda ctx: draft(claim(excerpt(ctx, "25CS3000 | Computer Networks"))), condition="bge_D")


def synthetic_context(query="When do applications close?", **scope):
    text = "Applications close on 12 March. The library has a reading room."
    item = evidence(1, text=text)
    item = item.model_copy(update={"document": item.document.model_copy(update=scope),
                                  "sources": [item.sources[0].model_copy(update={"end": len(text)})]})
    clean = json.dumps({"document_id": item.document.document_id, "sha256": item.sha256, "page": 1,
                        "status": "ready", "warnings": [],
                        "segments": [{"text": text, "bbox": [0, 0, 1, 1]}]}).encode()
    corpus = Corpus({"hashes": {"data/processed/cleaned_pages.jsonl": sha256(clean).hexdigest()}},
                    {"limitations": []}, {item.document.document_id: (item.document, item.sha256)},
                    (Chunk.model_validate(item.model_dump(include=set(Chunk.model_fields))),))
    request = AnswerRequest(query=query)
    result = Retriever(item).retrieve(request).model_copy(update={
        "snapshot_id": corpus.snapshot_id, "limitations": corpus.limitations,
    })
    return request, result, {"S1": item}, FrozenSources(corpus, clean)


def test_forged_sources_missing_citations_and_unrelated_quote_rejected():
    ctx = synthetic_context()

    def bad(ctx, field, value):
        proposed = claim(excerpt(ctx, "Applications close"))
        proposed["support"][field] = value
        return draft(proposed)

    for field, value, error in (("evidence_id", "S99", "unknown_or_mismatched_evidence"),
                                ("excerpt_id", "E99", "unknown_or_mismatched_evidence"),
                                ("quote", "Applications close on 1 April.", "quotation_mismatch")):
        with pytest.raises(CandidateError, match=error):
            run_candidate(*ctx, MockGenerator(lambda request: bad(request, field, value)))
    with pytest.raises(CandidateError, match="claim_is_not_exact_excerpt"):
        run_candidate(*ctx, MockGenerator(lambda request: draft(claim(
            excerpt(request, "reading room"), text="Applications close on 12 March."
        ))))
    for output, finish, error in (("{bad", "stop", "malformed_candidate_output"),
                                  (draft({"part_id": "P1", "text": "Unsupported."}), "stop", "malformed_candidate_output"),
                                  (draft(missing=["P1"]), "length", "incomplete_candidate_output")):
        with pytest.raises(CandidateError, match=error):
            run_candidate(*ctx, MockGenerator(output, finish=finish))
    tampered = ctx[2]["S1"].model_copy(update={"embedding_text": "Fake receipt."})
    with pytest.raises(CandidateError, match="admitted_source_provenance_mismatch"):
        run_candidate(ctx[0], ctx[1], {"S1": tampered}, ctx[3], MockGenerator(draft(missing=["P1"])))


@pytest.mark.parametrize(("query", "scope"), [
    ("When did Dual Degree applications close?", {"programme": "B.Tech"}),
    ("When did applications close for the 2024 batch?", {"applicable_batches": ["2023"]}),
    ("When did applications close for the 2026 batch?",
     {"applicable_batches": ["All UG, DD and PG batches except UG/DD 2026"]}),
    ("When did applications close for B.Tech CSE (AI)?", {"programme": "B.Tech in Computer Science and Engineering"}),
])
def test_known_programme_and_cohort_mismatch(query, scope):
    ctx = synthetic_context(query, **scope)
    with pytest.raises(CandidateError, match="citation_scope_mismatch"):
        run_candidate(*ctx, MockGenerator(lambda request: draft(claim(excerpt(request, "Applications close")))))


def test_valid_answer_renders_only_verified_text_and_valid_quote_relevance_stays_open():
    ctx = synthetic_context()
    result = run_candidate(*ctx, MockGenerator(lambda request: draft(claim(excerpt(request, "Applications close")))))
    assert result.answer == "“Applications close on 12 March.” [S1]"
    assert result.claims[0].support.start == 0
    assert result.claims[0].support.end == len("Applications close on 12 March.")
    unrelated = run_candidate(*ctx, MockGenerator(lambda request: draft(claim(excerpt(request, "reading room")))))
    assert unrelated.status == "answered"
    assert "reading room" in unrelated.answer  # An intact excerpt can still fail semantic relevance.


def test_current_scope_requires_explicit_verified_cohort_and_date():
    ctx = synthetic_context("What is the current application deadline for the 2026 cohort?",
                            applicable_batches=["UG/DD 2026"], metadata_verification_status="verified",
                            effective_from=date(2026, 1, 1), effective_to=date(2026, 12, 31))
    generator = MockGenerator(lambda request: draft(claim(excerpt(request, "Applications close"))))
    unresolved = run_candidate(*ctx, generator)
    assert unresolved.decision_code == "current_scope_unverified" and generator.calls == 0
    scoped = run_candidate(*ctx, generator, as_of=date(2026, 2, 1))
    assert scoped.status == "answered" and generator.calls == 1
