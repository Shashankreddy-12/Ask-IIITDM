"""Isolated reranking contracts and an opt-in local checkpoint smoke test."""

from math import isfinite
import os
from unittest.mock import Mock

import pytest
from pydantic import ValidationError
from tokenizers import Tokenizer, models, pre_tokenizers, processors
from transformers import PreTrainedTokenizerFast

from apps.api.tests.test_answering import evidence
from apps.api.tests.test_evaluation import anchor, case
from scripts import evaluate_reranking as evaluation
from scripts.evaluation.reranking import CrossEncoderReranker, QueryTooLong, RerankError, RerankerConfig, load_cross_encoder
from scripts.evaluation.run import BASELINE, load_config


@pytest.fixture
def config():
    return RerankerConfig.model_validate_json(evaluation.SETTINGS.read_bytes())


@pytest.fixture
def tokenizer():
    vocab = {term: i for i, term in enumerate(("[UNK]", "[PAD]", "[CLS]", "[SEP]", "Q", "a", "b", "c"))}
    backend = Tokenizer(models.WordLevel(vocab, unk_token="[UNK]"))
    backend.pre_tokenizer = pre_tokenizers.WhitespaceSplit()
    backend.post_processor = processors.TemplateProcessing(
        single="[CLS] $A [SEP]", pair="[CLS] $A [SEP] $B:1 [SEP]:1",
        special_tokens=[("[CLS]", 2), ("[SEP]", 3)],
    )
    return PreTrainedTokenizerFast(tokenizer_object=backend, pad_token="[PAD]", truncation_side="right")


def test_pairing_eight_and_partial_batch_ties_and_metadata(config, tokenizer):
    scorer = Mock(side_effect=[[0.75] * 8, [1.0]])
    ranker = CrossEncoderReranker(tokenizer, scorer, config)
    chunks = [evidence(i, text="a" if i % 2 else "b", pages=(i,)) for i in range(9, 0, -1)]
    result = ranker.rerank("Q c", chunks + [chunks[0]])
    batches = [call.args[0]["input_ids"] for call in scorer.call_args_list]
    assert [len(batch) for batch in batches] == [8, 1]
    assert batches[0][:2] == [[2, 4, 7, 3, 5, 3], [2, 4, 7, 3, 6, 3]]
    assert [hit.chunk.chunk_id for hit in result.results] == sorted(chunk.chunk_id for chunk in chunks)
    assert result.results[0].score == 1.0
    assert result.results[0].original_rank == 9
    assert [hit.rank for hit in result.results] == list(range(1, 10))
    assert all(hit.chunk is chunks[hit.original_rank - 1] for hit in result.results)


def test_document_only_truncation_query_limit_empty_and_duplicate_conflict(config, tokenizer):
    scorer = Mock(return_value=[0.3])
    ranker = CrossEncoderReranker(tokenizer, scorer, config.model_copy(update={"max_length": 8}))
    assert ranker.rerank("Q", []).results == []
    scorer.assert_not_called()
    chunk = evidence(1, text="a b c a b c a")
    result = ranker.rerank("Q c", [chunk]).results[0]
    assert scorer.call_args.args[0]["input_ids"] == [[2, 4, 7, 3, 5, 6, 7, 3]]
    assert (result.tokens.untruncated, result.tokens.retained, result.tokens.query_tokens,
            result.tokens.retained_document_end) == (12, 8, 2, 5)
    assert result.chunk.embedding_text == "a b c a b c a"
    with pytest.raises(QueryTooLong):
        ranker.rerank("Q c Q c Q", [chunk])
    with pytest.raises(RerankError, match="Duplicate"):
        ranker.rerank("Q", [chunk, evidence(1, text="b")])
    assert scorer.call_count == 1


@pytest.mark.parametrize("result", [[float("nan")], [float("inf")], [], [1.0, 2.0], RuntimeError("fixture")])
def test_invalid_inference_fails_complete_ranking(config, tokenizer, result):
    scorer = Mock(side_effect=result) if isinstance(result, Exception) else Mock(return_value=result)
    with pytest.raises(RerankError, match="inference failed|finite score"):
        CrossEncoderReranker(tokenizer, scorer, config).rerank("Q", [evidence(1, text="b")])


@pytest.mark.parametrize("change", [{"device": "cuda"}, {"dtype": "float16"}, {"batch_size": 0},
                                    {"max_length": 513}, {"revision": "main"}])
def test_invalid_configuration(config, change):
    with pytest.raises(ValidationError):
        RerankerConfig.model_validate(config.model_dump() | change)


def test_full_rrf_union_and_exact_append_preserve_original_membership():
    dense = [{"chunk_id": f"{i:02}", "cosine_distance": 0.3} for i in range(20)]
    lex = [{"chunk_id": f"{i:02}", "lexical_score": 0.1} for i in range(20, 40)]
    bm = [{"chunk_id": f"{i:02}"} for i in range(10, 30)]
    pools = evaluation.original_membership(dense, lex, bm, ["40"])
    assert pools["A"] == dense
    assert evaluation.ids(pools["B"])[:4] == ["00", "20", "01", "21"]
    assert len(pools["B"]) == 40 and len(pools["C"]) == 30
    assert pools["D"][:-1] == pools["C"] and pools["D"][-1] == {"chunk_id": "40"}
    with pytest.raises(ValueError, match="augmentation"):
        evaluation.original_membership(dense, lex, bm, ["00"])


def test_score_replay_uses_pool_ranks_and_pool_provenance(config, tokenizer):
    a, b, c = (evidence(i, text="a") for i in range(1, 4))
    scorer = Mock(return_value=[0.8, 0.9, 0.1])
    scored = CrossEncoderReranker(tokenizer, scorer, config).rerank("Q", [a, b, c])
    replayed = evaluation.replay_scores([c, a], scored)
    assert [(hit.chunk.chunk_id, hit.original_rank, hit.rank, hit.score) for hit in replayed.results] == [
        (a.chunk_id, 2, 1, 0.8), (c.chunk_id, 1, 2, 0.1),
    ]
    assert replayed.results[0].chunk is a and replayed.inference_ms == 0
    scorer.assert_called_once()
    with pytest.raises(ValueError, match="do not cover"):
        evaluation.replay_scores([evidence(4)], scored)


def test_failure_keeps_denominator_and_context_admits_full_evidence(config, tokenizer):
    settings, _ = load_config(BASELINE)
    label = case(("expected", [[anchor(0, 5)]]))
    chunk = evidence(1, text="a b c a b c a")
    registry = {"limitations": []}
    baseline = evaluation.measure_ranking(label, settings, [chunk], registry)
    failed = {"id": label.id, "evidence": None, "error": {"stage": "retrieval", "code": "RerankError"},
              "failed_retrieval_ms": 3}
    summary = evaluation.summarize_pool({label.id: failed}, {label.id: label}, {label.id: baseline})
    assert summary["measured"]["retrieval_failures"] == 1
    assert summary["measured"]["cases_with_retrieval"] == 0
    assert summary["full_cohort_failures_as_zero"]["strict"]["hit_at_k"]["5"] == {"n": 1, "mean": 0}
    assert summary["candidate_evidence"]["strict"] == 1
    ranker = CrossEncoderReranker(tokenizer, lambda _: [0.3], config.model_copy(update={"max_length": 5}))
    ranked = ranker.rerank("Q", [chunk])
    row = evaluation.score_reranked(label, settings, [chunk], registry, ranked, baseline)
    assert row["reranking"][chunk.chunk_id]["hidden_strict_units"] == ["expected"]
    assert row["evidence"]["strict"]["admitted"] == ["expected"]
    assert row["admitted"]["S1"]["embedding_text"] == chunk.embedding_text


def test_cli_exposes_development_only(monkeypatch):
    monkeypatch.setattr(evaluation, "prepare_baseline", lambda: pytest.fail("Unexpected evaluation input read."))
    with pytest.raises(SystemExit, match="2"):
        evaluation.main(["baseline", "--output", "unused.json", "--split", "holdout"])


def test_cached_cross_encoder(config):
    if os.getenv("ASK_IIITDM_LIVE_RERANKER") != "1":
        pytest.skip("Set ASK_IIITDM_LIVE_RERANKER=1 with the pinned cache available.")
    ranker, runtime = load_cross_encoder(config)
    chunks = [evidence(1, text="Compiler design includes parsing."), evidence(2, text="student " * 520)]
    result = ranker.rerank("What is compiler design?", chunks)
    assert runtime["device"] == "cpu" and runtime["dtype"] == "torch.float32"
    assert {hit.chunk.chunk_id for hit in result.results} == {chunk.chunk_id for chunk in chunks}
    assert all(isfinite(hit.score) for hit in result.results)
    assert next(hit for hit in result.results if hit.chunk is chunks[1]).tokens.retained == 512
