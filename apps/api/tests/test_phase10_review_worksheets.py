"""Review views preserve evidence and keep independent judgments blank."""

from copy import deepcopy
from types import SimpleNamespace

import pytest

from scripts import phase10_review_worksheets as sheets


@pytest.fixture
def packet():
    document = {
        "document_id": "notice", "title": "Term notice", "academic_term": "Jul-Nov 2025",
        "source_url": "https://www.iiitdm.ac.in/notice.pdf", "verification_notes": "Check the notice's term.",
    }
    span = {"document_id": "notice", "page": 4, "segment": 1, "start": 7, "end": 23,
            "method": "native", "text": "Read the notice."}
    label = {
        "case_id": "P4-DTEST", "question": "What are both requirements?", "answerability": "answerable",
        "expected_behavior": ["answer"], "scope_filters": {"programme": "B.Tech", "cohort": None},
        "provisional_reference_answer": "Read the notice and verify its term.",
        "required_facts": [{"id": "f1", "text": "Check the notice and its term.", "evidence": ["u1"]}],
        "sources": {"notice": {"document": document, "label_scope": {"pages": [4], "term": "Jul-Nov 2025"},
                               "physical_pages": [{"page": 4, "status": "ready", "warnings": ["Check the term"]}]}},
        "expected_evidence": [{"id": "u1", "alternatives": [[span, span | {"text": "Verify its term."}]]}],
        "limitations": ["term_applicability"],
    }
    record = {
        "review_id": "P4-DTEST", "cohort": "regular_development", "case": label, "technical_failure": None,
        "response": {"status": "answered", "answer": "Read the notice [S1].", "qualifications": [],
                     "model": "hidden-model-preference"},
        "resolved_citations": [{"resolved": document | {"evidence_id": "S1", "pages": [4], "warnings": []},
                                "exact_cited_spans": [span]}],
        "admitted_sources": {
            "S1": {"chunk": {"document": document, "pages": [4], "warnings": [], "embedding_text": span["text"]},
                   "exact_source_spans": [span]},
            "S2": {"chunk": {"document": document, "pages": [4], "warnings": [],
                             "embedding_text": "Separate admitted passage."},
                   "exact_source_spans": [span | {"text": "Separate admitted passage."}]},
        },
        "draft_claim_inventory": [{"id": "claim-01", "text": "Read the notice", "citation_links": [{"id": "S1"}]}],
        "review_focus": "hidden-mentor-verdict", "ranked_top_five": "hidden-ranking",
    }
    return {"identity": {"dataset_version": "v1", "dataset_sha256": "d", "run_sha256": "a"},
            "coverage_registry": {"limitations": [{"id": "term_applicability", "limitation": "Historical scope only."}]},
            "records": {"P4-DTEST": record}}


def test_label_view_shows_combined_anchors_without_prior_answer_outcomes(packet):
    view = sheets.label_worksheet(packet)
    for value in ("programme = B.Tech", "physical PDF pages 4", "term = Jul-Nov 2025", "Historical scope only.",
                  "`f1`", "`u1` · alternative 1", "Read the notice.", "Verify its term.",
                  "**Verdict** (approved / correction required / rejected / unjudged): ____________________"):
        assert value in view
    assert "alternative 2" not in view
    assert "Read the notice \\[S1\\]." not in view


def test_semantic_view_separates_cohorts_and_preserves_evidence_without_anchoring(packet):
    oracle = deepcopy(packet["records"]["P4-DTEST"])
    oracle.update(review_id="P4-DTEST@oracle", cohort="oracle")
    packet["records"]["P4-DTEST@oracle"] = oracle
    view = sheets.answer_worksheet(packet)
    assert view.index("### P4-DTEST\n") < view.index("## Oracle controls") < view.index("### P4-DTEST@oracle")
    assert "Read the notice \\[S1\\]." in view
    assert "**Actual cited evidence**" in view and "Other admitted evidence `S2`" in view
    assert "Separate admitted passage." in view and "label-review.md#p4-dtest" in view
    assert "Full admitted text" not in view
    assert "Grounding verdict and source rationale: ____________________" in view
    assert all(value not in view for value in ("hidden-model-preference", "hidden-mentor-verdict", "hidden-ranking"))


def test_semantic_view_preserves_chunk_text_outside_cited_and_uncited_spans(packet):
    admitted = packet["records"]["P4-DTEST"]["admitted_sources"]
    later_text = "Verify every deadline."
    admitted["S1"]["exact_source_spans"].append(admitted["S1"]["exact_source_spans"][0] | {"text": later_text})
    cited_chunk_text = f"Spring term\nRead the notice.\n\n{later_text}"
    admitted["S1"]["chunk"]["embedding_text"] = cited_chunk_text
    uncited_chunk_text = "General policy\nSeparate admitted passage."
    admitted["S2"]["chunk"]["embedding_text"] = uncited_chunk_text

    view = sheets.answer_worksheet(packet)
    cited_excerpts, full_cited_chunk = view.split("**Full admitted text `S1`**", 1)
    assert "Read the notice." in cited_excerpts and later_text not in cited_excerpts
    assert sheets.quote(cited_chunk_text) in full_cited_chunk
    assert "**Full admitted text `S2`**" in view and sheets.quote(uncited_chunk_text) in view


def test_mismatched_record_keys_and_non_development_packets_are_rejected(monkeypatch):
    manifest = SimpleNamespace(model_dump=lambda **kwargs: {})
    case_ids = {f"P4-DT{i:02}" for i in range(28)} | {key.split("@")[0] for key in sheets.ORACLE_IDS}
    monkeypatch.setattr(sheets, "read_development", lambda: (manifest, [SimpleNamespace(id=key) for key in case_ids]))
    packet = {"identity": {"split": "development"}, "dataset_manifest": {}, "records": {}}
    for key in case_ids | sheets.ORACLE_IDS:
        case_id, _, oracle = key.partition("@")
        packet["records"][key] = {"review_id": key, "case": {"case_id": case_id},
                                  "review_status": "not_submitted", "cohort": "oracle" if oracle else "regular_development"}
    monkeypatch.setattr(sheets, "verified_trace", lambda *args: packet)
    assert sheets.load_packet() == packet
    packet["records"]["P4-DD01@oracle"]["cohort"] = "regular_development"
    with pytest.raises(ValueError, match="unjudged development or oracle identity"):
        sheets.load_packet()
    packet["identity"]["split"] = "holdout"
    with pytest.raises(ValueError, match="pinned development labels"):
        sheets.load_packet()
