"""Phase 5.1 arithmetic, experiment boundaries and optional PostgreSQL fixtures."""

from dataclasses import replace
from math import log

import pytest
from pydantic import ValidationError

from apps.api.app.retrieval.database import NoActiveSnapshot
from apps.api.app.retrieval.ingestion import ingest
from apps.api.app.retrieval.service import MetadataFilters, RetrievalRequest
from apps.api.tests.test_evaluation import anchor, case, hit
from apps.api.tests.test_retrieval_live import FixtureEmbedder, chunk, document, fixture_corpus, live_database
from scripts import evaluate_bm25
from scripts.evaluation.bm25 import BM25Index, BM25Settings, SnapshotBM25
from scripts.evaluation.metrics import score_case


def test_bm25_arithmetic_uses_occurrences_and_global_statistics():
    index = BM25Index({"a": {"alpha": 2, "beta": 1}, "b": {"alpha": 1, "gamma": 1}, "c": {"delta": 1}},
                      BM25Settings())
    assert index.lengths == {"a": 3, "b": 2, "c": 1}
    assert index.n == 3 and index.avgdl == 2
    assert index.term_statistics("alpha") == {"df": 2, "idf": pytest.approx(log(1.6))}
    assert index.term_statistics("beta") == {"df": 1, "idf": pytest.approx(log(8 / 3))}
    rank = index.rank(["alpha", "alpha", "beta"], ["b", "a", "c"])
    alpha = log(1.6) * (4.4 / 3.65)
    beta = log(8 / 3) * (2.2 / 2.65)
    assert [key for key, _ in rank] == ["a", "b"]
    assert [score for _, score in rank] == pytest.approx([alpha + beta, log(1.6)])
    assert index.rank(["alpha", "beta"], ["a"]) == rank[:1]
    assert index.explain("a", ["alpha", "beta"]) == {
        "length": 3, "terms": {
            "alpha": {"tf": 2, "df": 2, "idf": pytest.approx(log(1.6)), "contribution": pytest.approx(alpha)},
            "beta": {"tf": 1, "df": 1, "idf": pytest.approx(log(8 / 3)), "contribution": pytest.approx(beta)},
        }, "score": pytest.approx(alpha + beta),
    }


def test_bm25_ties_empty_scope_stopwords_and_zero_length_chunks():
    index = BM25Index({"z": {"alpha": 1}, "a": {"alpha": 1}, "empty": {}}, BM25Settings())
    assert index.n == 3 and index.avgdl == pytest.approx(2 / 3)
    assert [key for key, _ in index.rank(["alpha"], ["z", "empty", "a"])] == ["a", "z"]
    assert index.rank([], index.lengths) == index.rank(["absent"], index.lengths) == []
    assert index.rank(["alpha"], []) == BM25Index({"a": {}}, BM25Settings()).rank(["alpha"], ["a"]) == []


@pytest.mark.parametrize("settings", [{"k1": 0}, {"k1": float("inf")}, {"b": -0.1}, {"b": 1.1}])
def test_bm25_invalid_settings(settings):
    with pytest.raises(ValidationError):
        BM25Settings(**settings)


def test_production_request_preserves_default_and_rejects_experimental_mode(tmp_path):
    assert RetrievalRequest(query="course", strategy="fixed").mode == "dense"
    with pytest.raises(ValidationError):
        RetrievalRequest(query="course", strategy="fixed", mode="bm25")
    with pytest.raises(SystemExit) as rejected:
        evaluate_bm25.main(["--split", "holdout", "--output", str(tmp_path / "result.json"),
                            "--diagnostics", str(tmp_path / "diag.json")])
    assert rejected.value.code == 2
    assert not list(tmp_path.iterdir())


def test_coverage_distinguishes_fusion_context_and_candidate_losses():
    label = case(("unit", [[anchor()]]))
    target = hit(1, 0, 10)
    empty = {"error": None, "ranked": [], "evidence": score_case(label, [], [])}
    present = {"error": None, "ranked": [{"chunk_id": target.chunk_id}], "evidence": score_case(label, [target], [])}
    coverage = evaluate_bm25.candidate_coverage(label, {
        "dense": empty, "lexical": empty, "bm25": present, "hybrid": empty, "hybrid_bm25": present,
    }, {target.chunk_id: target})
    row = coverage["strict"]["unit"]
    assert row["ts_rank_first_loss"] == "candidate_generation"
    assert row["bm25_first_loss"] == "context_admission"
    assert row["bm25_union"] and row["hybrid_bm25_at_10"] and not row["hybrid_bm25_context"]
    assert evaluate_bm25.stage_status(True, False, True, False) == "fusion_below_5"
    assert evaluate_bm25.stage_status(True, False, False, False) == "fusion_below_10"
    assert evaluate_bm25.stage_status(None, None, None, None) == "unmeasured"
    paired = evaluate_bm25.summarize_coverage({label.id: coverage})["strict"]["paired"]
    assert paired["bm25_union_vs_ts_rank_union"] == {
        "expected": 1, "jointly_measured": 1, "gained": [[label.id, "unit"]], "lost": [], "net_units": 1,
    }


def test_live_bm25_occurrences_scope_and_snapshot_isolation(live_database):
    alpha = document("alpha", "B.Tech", ["2025"]).model_copy(update={"academic_term": "Aug–Dec 2026"})
    beta = document("beta", "Dual Degree")
    rare = chunk(alpha, "Cats cat and credit-transfer 25CS3001", "fixed")
    competing = chunk(beta, "25CS3001 25CS3001 cat", "fixed")
    structured = chunk(alpha, "cat structured-only", "structured")
    corpus = replace(fixture_corpus(), chunks=(rare, competing, structured),
                     documents={item.document_id: (item, rare.sha256 if item == alpha else competing.sha256)
                                for item in (alpha, beta)})
    model = FixtureEmbedder()
    ingest(model, corpus_loader=lambda: corpus, connection_factory=live_database)
    bm25 = SnapshotBM25.load(corpus, "fixed", model.configuration_id, BM25Settings(), live_database)
    assert bm25.audit()["occurrence_verified_documents"] == 2
    assert bm25.index.frequencies[rare.chunk_id] == {
        "cat": 2, "credit-transf": 1, "credit": 1, "transfer": 1, "25cs3001": 1,
    }
    assert bm25.index.lengths == {rare.chunk_id: 6, competing.chunk_id: 3}
    assert bm25.index.n == 2 and bm25.index.avgdl == 4.5
    assert bm25.index.term_statistics("25cs3001")["df"] == 2
    request = RetrievalRequest(query="25CS3001?", strategy="fixed", mode="lexical")
    both = dict(bm25.search(request).ranking)
    assert set(both) == {rare.chunk_id, competing.chunk_id}
    filters = MetadataFilters(programme="B.Tech", cohort="2025", academic_term="Aug–Dec 2026", version_label="Test")
    scoped = bm25.search(request.model_copy(update={"filters": filters}))
    assert scoped.terms == ["25cs3001"] and scoped.ranking == [(rare.chunk_id, both[rare.chunk_id])]
    assert not bm25.search(request.model_copy(update={"query": "the and?"})).ranking
    assert not bm25.search(request.model_copy(update={"filters": MetadataFilters(cohort="unknown")})).ranking
    revision = replace(corpus, specification=corpus.specification | {"name": "new"}, chunks=(competing, structured))
    ingest(model, corpus_loader=lambda: revision, connection_factory=live_database)
    with pytest.raises(NoActiveSnapshot, match="active pointer"):
        bm25.search(request)
    new = SnapshotBM25.load(revision, "fixed", model.configuration_id, BM25Settings(), live_database)
    assert new.index.n == 1 and new.index.term_statistics("25cs3001")["df"] == 1
    assert [key for key, _ in new.search(request).ranking] == [competing.chunk_id]
