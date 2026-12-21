"""Phase 5 contracts and failure handling with isolated fixtures."""

from fractions import Fraction
import json
from unittest.mock import Mock

import psycopg
import pytest
from pydantic import ValidationError

from apps.api.app.answering.contracts import AnswerRequest
from apps.api.app.answering.service import AnswerService
from apps.api.app.retrieval.database import DatabaseUnavailable
from apps.api.app.retrieval.embeddings import InferenceError
from apps.api.app.retrieval.fusion import HybridConfig, fuse, unique_ranks
from apps.api.app.retrieval.service import LEXICAL_SQL, RetrievalRequest, RetrievalResult, RetrievalService
from apps.api.tests.test_answering import Provider, Retriever, evidence
from apps.api.tests.test_evaluation import anchor, case
from apps.api.tests.test_retrieval import mocked_retrieval, request, vector
from scripts import evaluate_hybrid, retrieval
from scripts.evaluation.dataset import DATASET, Case, read_development
from scripts.evaluation.metrics import score_case


def arm(*keys):
    return unique_ranks([{"chunk_id": key} for key in keys])


def test_rrf_hand_calculation_missing_arms_and_unequal_pools():
    rows = fuse(arm("a", "b", "c"), arm("b", "d"), HybridConfig(rrf_constant=10))
    assert [row.row["chunk_id"] for row in rows] == ["b", "a", "d", "c"]
    assert [row.score for row in rows] == [Fraction(1, 12) + Fraction(1, 11), Fraction(1, 11),
                                          Fraction(1, 12), Fraction(1, 13)]
    assert rows[0].dense.rank == 2 and rows[0].lexical.rank == 1
    assert rows[1].lexical is None and rows[1].lexical_contribution == 0
    assert rows[2].dense is None and rows[2].dense_contribution == 0
    assert fuse(arm(), arm(), HybridConfig()) == []
    assert [row.row["chunk_id"] for row in fuse(arm(), arm("c", "b"), HybridConfig())] == ["c", "b"]


def test_rrf_deduplicates_first_occurrence_and_breaks_exact_ties_by_id():
    rows = fuse(arm("b", "a", "b"), arm("a", "b", "a"), HybridConfig())
    assert [row.row["chunk_id"] for row in rows] == ["a", "b"]
    assert all(row.score == Fraction(1, 61) + Fraction(1, 62) for row in rows)
    assert arm("a", "a", "b")["b"].rank == 3


@pytest.mark.parametrize("kwargs", [{"dense_pool": 0}, {"lexical_pool": 51}, {"rrf_constant": -1},
                                    {"dense_pool": "20"}, {"rrf_constant": True}, {"weight": 2}])
def test_invalid_hybrid_config(kwargs):
    with pytest.raises(ValidationError):
        HybridConfig(**kwargs)


def test_lexical_query_is_bound_and_model_is_unused():
    model = Mock(configuration_id="a" * 64)
    model.embed_query.side_effect = AssertionError("Lexical retrieval must avoid model inference")
    connection = Mock()
    connection.__enter__ = Mock(return_value=connection)
    connection.__exit__ = Mock(return_value=False)
    connection.execute.return_value.fetchone.return_value = {
        "snapshot_id": "b" * 64, "limitations": {"limitations": []},
    }
    connection.execute.return_value.fetchall.return_value = []
    query = """25CS3001:* !word | '" \\ ?"""
    service = RetrievalService(model, lambda: connection)
    result = service.retrieve(RetrievalRequest(query=query, strategy="fixed", mode="lexical"))
    sql, params = connection.execute.call_args.args
    assert sql == LEXICAL_SQL and query not in sql
    assert params["query"] == query and params["snapshot_id"] == "b" * 64
    assert result.results == [] and result.timings.query_embedding_ms == 0
    model.embed_query.assert_not_called()


def test_hybrid_cannot_return_dense_results_if_lexical_fails(monkeypatch):
    from apps.api.app.retrieval import service
    from contextlib import nullcontext

    connection = Mock()
    connection.transaction.return_value = nullcontext()
    connection.execute.return_value.fetchone.return_value = {
        "snapshot_id": "b" * 64, "limitations": {"limitations": []},
    }
    connection.execute.return_value.fetchall.return_value = [{"chunk_id": "c" * 64}]
    cursor = connection.execute.return_value
    connection.execute.side_effect = lambda sql, *args: failure(sql, cursor)

    def failure(sql, cursor):
        if sql == LEXICAL_SQL:
            raise psycopg.errors.UndefinedColumn("missing search vector")
        return cursor

    monkeypatch.setattr("pgvector.psycopg.register_vector", lambda _: None)
    model = Mock(configuration_id="a" * 64)
    model.embed_query.return_value = vector()
    retriever = service.RetrievalService(model, lambda: nullcontext(connection))
    request = RetrievalRequest(query="sample", strategy="fixed", mode="hybrid")
    with pytest.raises(DatabaseUnavailable):
        retriever.retrieve(request)
    assert any(call.args[0] == service.SEARCH_SQL for call in connection.execute.call_args_list)
    connection.execute.reset_mock()
    model.embed_query.side_effect = InferenceError("fixture")
    with pytest.raises(InferenceError):
        retriever.retrieve(request)
    connection.execute.assert_not_called()


def empty_result(payload):
    return RetrievalResult(
        snapshot_id="a" * 64, configuration_id="b" * 64, strategy=payload.strategy, filters=payload.filters,
        limitations={"limitations": []}, mode=payload.mode, top_k=payload.top_k, results=[],
        timings={"query_embedding_ms": 0, "database_search_ms": 0, "end_to_end_ms": 0},
    )


def test_retrieve_api_default_valid_modes_and_invalid_mode(mocked_retrieval):
    mocked_retrieval.retrieve.side_effect = empty_result
    base = {"query": "sample", "strategy": "fixed"}
    for args, mode in (({}, "dense"), ({"mode": "lexical"}, "lexical"), ({"mode": "hybrid"}, "hybrid")):
        reply = request("POST", "/retrieve", base | args)
        assert reply.status_code == 200 and reply.json()["mode"] == mode and reply.json()["top_k"] == 5
    assert request("POST", "/retrieve", base | {"mode": "invalid"}).status_code == 422


def test_search_cli_default_and_lexical(monkeypatch, capsys):
    service = Mock()
    service.retrieve.side_effect = empty_result
    monkeypatch.setattr(retrieval, "RetrievalService", lambda _: service)
    args = ["search", "sample", "--strategy", "fixed", "--json"]
    assert retrieval.main(args) == 0
    assert json.loads(capsys.readouterr().out)["mode"] == "dense"
    assert retrieval.main(args + ["--mode", "lexical", "--academic-term", "Aug–Dec"]) == 0
    response = json.loads(capsys.readouterr().out)
    assert response["mode"] == "lexical" and response["filters"]["academic_term"] == "Aug–Dec"


def test_answer_service_passes_selected_mode_through_production_context():
    hit = evidence(1).model_copy(update={"cosine_distance": None, "cosine_similarity": None, "lexical_score": 0.1})
    repo, provider = Retriever(hit), Provider()
    answer = AnswerService(repo, provider).answer(AnswerRequest(query="What is the rule?", mode="lexical"))
    assert repo.request.mode == "lexical"
    assert answer.status == "answered" and answer.citations[0].document_id == hit.document.document_id


def test_experiment_hashes_holdout_without_parsing_and_rejects_tampering(monkeypatch, tmp_path):
    parse = Case.model_validate_json
    processed_splits = []

    def checked(line):
        value = parse(line)
        processed_splits.append(value.split)
        return value

    monkeypatch.setattr(Case, "model_validate_json", checked)
    _, cases = read_development()
    assert len(cases) == 30 and processed_splits == ["development"] * 30
    (tmp_path / "manifest.json").write_bytes((DATASET / "manifest.json").read_bytes())
    (tmp_path / "development.jsonl").write_bytes((DATASET / "development.jsonl").read_bytes())
    (tmp_path / "holdout.jsonl").write_bytes(b"synthetic bytes with a deliberately incorrect hash\n")
    with pytest.raises(ValueError, match="holdout checksum"):
        read_development(tmp_path)
    with pytest.raises(SystemExit):
        evaluate_hybrid.main(["primary", "--split", "holdout", "--output", str(tmp_path / "run.json")])


def test_failures_count_in_full_cohort_and_empty_is_measured():
    successful = case(("one", [[anchor()]]), id="P4-DOK")
    failed = case(("two", [[anchor()]]), id="P4-DFAIL")
    rows = [
        {"id": successful.id, "error": None, "ranked": [], "timings": {"end_to_end_ms": 2},
         "evidence": score_case(successful, [], [])},
        {"id": failed.id, "error": {"stage": "retrieval", "code": "DatabaseUnavailable"},
         "evidence": None, "failed_retrieval_ms": 3},
    ]
    result = evaluate_hybrid.summarize(rows, {q.id: q for q in (successful, failed)}, 10)
    assert result["measured"]["retrieval_failures"] == result["empty_results"] == 1
    strict = result["full_cohort_failures_as_zero"]["strict"]
    assert strict["hit_at_k"]["5"] == strict["mrr_at_5"] == {"mean": 0, "n": 2}
    assert strict["expected_units"] == 2 and result["measured"]["strict"]["expected_units"] == 1
