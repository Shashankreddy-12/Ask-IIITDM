"""Contracts for offline review evidence and unjudged denominators."""

from hashlib import sha256
import json

import pytest

from apps.api.tests.test_evaluation import anchor, case
from scripts.prepare_semantic_review import claims_for, judgment_fields, response_record, review_counts, source_span
from scripts.evaluation.dataset import DATASET, read_development
from scripts.preprocessing.models import CleanedPage


def test_exact_excerpt_preserves_offsets_and_rejects_held_source():
    page = CleanedPage(
        document_id="source", sha256="a" * 64, page=2, status="ready", warnings=[],
        segments=[{"text": "X café Y", "bbox": (0, 0, 10, 10), "method": "native"}],
    )
    pages = {("source", 2): page}
    span = {"page": 2, "segment": 0, "start": 2, "end": 6}
    assert source_span(pages, "source", span)["text"] == "café"
    with pytest.raises(ValueError, match="out-of-range"):
        source_span(pages, "source", span | {"end": 100})
    page.segments[0].ready = False
    with pytest.raises(ValueError, match="Excluded"):
        source_span(pages, "source", span)


def test_repeated_citation_markers_keep_separate_locations_and_judgments_empty():
    answer = {"answer": "First [S1]. Second [S1].", "status": "answered", "citations": [{"evidence_id": "S1"}]}
    text = answer["answer"]
    first, last = text.index("[S1]"), text.rindex("[S1]")
    start = text.index("Second")
    plan = [{"start": 0, "end": 5, "kind": "factual_claim", "citation_marker_offsets": [first]},
            {"start": start, "end": start + 6, "kind": "factual_claim", "citation_marker_offsets": [last]}]
    claims = claims_for(answer, plan)
    assert [c["text"] for c in claims] == ["First", "Second"]
    assert [c["citation_links"][0]["marker_start"] for c in claims] == [first, last]
    template = judgment_fields(claims)
    assert template["reviewer"] is template["factual_correctness"] is template["addressed_fact_ids"] is None
    assert template["abstention_appropriate"] is None and not template["claims_complete"]
    assert all(c["supported_by_admitted_evidence"] is None and c["citations"] == {"S1": None}
               for c in template["claims"])
    with pytest.raises(ValueError, match="occurrence"):
        claims_for(answer, plan[:1])
    with pytest.raises(ValueError, match="offsets"):
        claims_for(answer, [plan[0], plan[1] | {"citation_marker_offsets": [first]}])


def test_technical_failure_is_neither_an_abstention_nor_a_semantic_review():
    label = case(("expected", [[anchor()]]))
    failure = {"id": label.id, "oracle": False, "answer": None, "error": {"stage": "generation", "code": "fixture"}}
    record = response_record(label, {}, failure, [], {}, {})
    assert record["technical_failure"] == failure["error"]
    assert record["record_outcome"] == "generation_failure"
    assert record["applicable_dimensions"] == [] and record["judgment_template"] is None
    counts = review_counts([failure], {label.id: label}, [record])
    assert counts["technical_failures"] == {"generation": 1} and counts["response_statuses"] == {}
    assert counts["attempted_cases"] == 1 and counts["successful_responses"] == counts["human_submitted"] == 0
    assert counts["review_denominators"]["dimensions"]["abstention_appropriate"]["applicable_cases"] == 0


def test_development_reader_only_hashes_the_holdout(tmp_path):
    manifest = json.loads((DATASET / "manifest.json").read_bytes())
    opaque = b"This fixture is intentionally not a parseable case.\n"
    manifest["holdout_sha256"] = sha256(opaque).hexdigest()
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (tmp_path / "development.jsonl").write_bytes((DATASET / "development.jsonl").read_bytes())
    (tmp_path / "holdout.jsonl").write_bytes(opaque)
    _, cases = read_development(tmp_path)
    assert len(cases) == 30 and all(item.split == "development" for item in cases)
