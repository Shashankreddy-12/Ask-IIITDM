"""Focused tests of the exact identifier candidate diagnostic."""

from dataclasses import replace
from unittest.mock import Mock

from apps.api.app.retrieval.ingestion import ingest
from apps.api.app.retrieval.service import MetadataFilters
from apps.api.tests.test_evaluation import anchor, case, hit
from apps.api.tests.test_retrieval_live import FixtureEmbedder, chunk, document, fixture_corpus, live_database
from scripts.evaluate_exact_identifiers import compare_case, course_codes, exact_matches, select_additions
from scripts.evaluation.bm25 import NORMALIZE_SQL, require_active


def test_course_code_shape_uses_complete_normalized_tokens():
    assert course_codes(["2025", "r.26.5", "cs", "cse", "form7", "ipv6", "cs10",
                         "25cs3001:*", "www.example2.com", "cs12345", "cs101",
                         "25cs3001", "25cs3001", "2026me4021", "ee201"]) == [
        "2026me4021", "25cs3001", "cs101", "ee201",
    ]


def test_no_identifiers_skips_candidate_sql():
    db = Mock()
    db.execute.return_value.fetchone.return_value = {"terms": ["cours", "r.26.5", "2025"]}
    assert exact_matches(db, "Courses and R.26.5 in 2025", MetadataFilters(), "s", "fixed", {}) == ([], {}, None)
    db.execute.assert_called_once_with(NORMALIZE_SQL, ("pg_catalog.english", "Courses and R.26.5 in 2025"))


def test_multi_identifier_selection_deduplicates_and_limits_additions():
    matches = {
        "01": ["cs101", "ee201"], "02": ["cs101"], "03": ["cs101"], "04": ["ee201"],
        "05": ["ee201"], "06": ["ee201"], "07": ["ee201"],
    }
    assert select_additions(["02", "02"], matches) == ["01", "03", "04", "05"]
    assert select_additions([], {}) == []


def test_coverage_augments_the_union_without_changing_baseline_arms():
    label = case(("source", [[anchor()]]))
    distractor, target = hit(1, 0, 5), hit(2, 0, 10)
    item = {"error": None, "ranked": [{"chunk_id": distractor.chunk_id}]}
    baseline = {
        "identity": {"candidate_depth": 20},
        "rows": {
            "dense": {label.id: item}, "bm25": {label.id: item},
            "hybrid_bm25": {label.id: {
                "error": None, "candidate_ids": dict.fromkeys(("dense", "bm25"), [distractor.chunk_id]),
            }},
        },
        "coverage": {label.id: {mode: {"source": {"bm25_union": False}} for mode in ("strict", "collective")}},
    }
    result = compare_case(label, baseline, {item.chunk_id: item for item in (distractor, target)}, ["cs101"],
                          {distractor.chunk_id: ["cs101"], target.chunk_id: ["cs101"]})
    assert result["baseline_ids"] == [distractor.chunk_id]
    assert result["added_ids"] == [target.chunk_id]
    assert result["augmented_ids"] == [distractor.chunk_id, target.chunk_id]
    assert result["coverage"]["strict"]["gained"] == ["source"]


def test_live_exact_tokens_with_scope_and_snapshot_membership(live_database):
    alpha = document("alpha", "B.Tech", ["2025"]).model_copy(update={"academic_term": "Aug–Dec 2026"})
    beta = document("beta", "Dual Degree")
    expected = chunk(alpha, "CS101, EE201.", "fixed")
    split_codes = chunk(alpha, "CS101 elective", "fixed")
    substring = chunk(alpha, "XCS101 CS1019 CS101A EE2010", "fixed")
    other_scope = chunk(beta, "CS101 EE201 outside programme", "fixed")
    other_strategy = chunk(alpha, "CS101 EE201 structured", "structured")
    historical = chunk(alpha, "CS101 EE201 retired", "fixed")
    corpus = replace(fixture_corpus(), chunks=(expected, split_codes, substring, other_scope, other_strategy, historical),
                     documents={"alpha": (alpha, expected.sha256), "beta": (beta, other_scope.sha256)})
    model = FixtureEmbedder()
    ingest(model, corpus_loader=lambda: corpus, connection_factory=live_database)
    active = replace(corpus, specification=corpus.specification | {"name": "new"}, chunks=corpus.chunks[:-1])
    ingest(model, corpus_loader=lambda: active, connection_factory=live_database)
    with live_database() as db:
        require_active(db, model.configuration_id, active.snapshot_id)
        chunks = {item.chunk_id: item for item in active.chunks if item.strategy == "fixed"}
        terms, matches, _ = exact_matches(db, "Compare (CS101), EE201? CS101", MetadataFilters(),
                                         active.snapshot_id, "fixed", chunks)
        assert terms == ["cs101", "ee201"]
        assert matches == {expected.chunk_id: terms, split_codes.chunk_id: ["cs101"], other_scope.chunk_id: terms}

        scope = MetadataFilters(document_id="alpha", document_type="ordinance", programme="B.Tech", cohort="2025",
                                version_label="Test", academic_term="Aug–Dec 2026")
        _, matches, _ = exact_matches(db, "CS101 and EE201", scope, active.snapshot_id, "fixed", chunks)
        assert matches == {expected.chunk_id: terms, split_codes.chunk_id: ["cs101"]}
        _, missing, _ = exact_matches(db, "CS101 and EE201", scope.model_copy(update={"cohort": "missing"}),
                                      active.snapshot_id, "fixed", chunks)
        assert missing == {}
