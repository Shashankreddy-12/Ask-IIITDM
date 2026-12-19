"""Contracts for the Phase 6A.1 comparison and its opt-in CUDA checkpoint."""

from math import isfinite
import os
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from apps.api.tests.test_answering import evidence
from scripts import compare_cross_encoders as comparison
from scripts.evaluation.reranking import RerankError
from scripts.evaluation.reranking_cuda import CudaRerankerConfig, load_cuda_reranker, rerank_with_batch_backoff


def test_only_checkpoint_changes_in_matched_runtime():
    bge = comparison.model_config("bge")
    minilm = comparison.model_config("minilm")
    assert bge.model == "BAAI/bge-reranker-base"
    assert minilm.model == "cross-encoder/ms-marco-MiniLM-L6-v2"
    excluded = {"model", "revision", "artifacts"}
    assert bge.model_dump(exclude=excluded) == minilm.model_dump(exclude=excluded)
    assert bge.batch_size == 4 and bge.max_length == 512 and bge.allow_tf32 is False
    for change in ({"allow_tf32": True}, {"dtype": "float16"}, {"max_length": 128}, {"batch_size": 5}):
        with pytest.raises(ValidationError):
            CudaRerankerConfig.model_validate(bge.model_dump() | change)


def test_cuda_oom_retries_all_candidates_at_smaller_batch(monkeypatch):
    import torch

    monkeypatch.setattr(torch.cuda, "empty_cache", Mock())
    candidates = [evidence(i) for i in range(1, 6)]
    ranker = Mock(config=comparison.model_config("bge"))
    calls = []

    def attempt(query, chunks):
        assert query == "Original query"
        assert chunks is candidates
        calls.append(ranker.config.batch_size)
        if len(calls) == 1:
            try:
                raise torch.cuda.OutOfMemoryError("simulated device allocation failure")
            except torch.cuda.OutOfMemoryError as exc:
                raise RerankError("simulated inference failure") from exc
        return "complete ranking"

    ranker.rerank.side_effect = attempt
    changes = []
    assert rerank_with_batch_backoff(ranker, "Original query", candidates, "fixture", changes) == "complete ranking"
    assert calls == [4, 2]
    assert [(change["case_id"], change["from"], change["to"]) for change in changes] == [("fixture", 4, 2)]
    ranker.rerank.side_effect = RerankError("non-memory failure")
    with pytest.raises(RerankError, match="non-memory"):
        rerank_with_batch_backoff(ranker, "Original query", candidates, "fixture", changes)
    assert len(changes) == 1
    torch.cuda.empty_cache.assert_called_once()


def test_archive_verification_rejects_provenance_and_unstable_ties():
    original = {
        "ranked": [{"chunk_id": "b", "rank": 1, "page": 2}, {"chunk_id": "a", "rank": 2, "page": 1}],
        "filters": {"term": 1}, "candidate_evidence": {"strict": ["item"]},
    }
    reranked = original | {
        "ranked": [original["ranked"][1] | {"rank": 1}, original["ranked"][0] | {"rank": 2}],
        "reranking": {"a": {"rank": 1, "original_rank": 2, "score": 0.5},
                      "b": {"rank": 2, "original_rank": 1, "score": 0.5}},
    }
    comparison.verify_ranked_pairs(original, reranked)
    with pytest.raises(ValueError, match="provenance"):
        comparison.verify_ranked_pairs(original, reranked | {
            "ranked": [reranked["ranked"][0] | {"page": 9}, reranked["ranked"][1]],
        })
    with pytest.raises(ValueError, match="score order"):
        comparison.verify_ranked_pairs(original, original | {
            "reranking": {key: values | {"rank": values["original_rank"]}
                          for key, values in reranked["reranking"].items()},
        })


def test_comparison_does_not_offer_holdout(monkeypatch):
    monkeypatch.setattr(comparison, "prepare_baseline", lambda: pytest.fail("Unexpected evaluation input read."))
    with pytest.raises(SystemExit, match="2"):
        comparison.main(["--model", "bge", "--output", "unused.json", "--split", "holdout"])


@pytest.mark.parametrize("name", ["bge", "minilm"])
def test_cached_cuda_checkpoint(name):
    if os.getenv("ASK_IIITDM_LIVE_CUDA_RERANKER") != "1":
        pytest.skip("Set ASK_IIITDM_LIVE_CUDA_RERANKER=1 with CUDA and the pinned cache available.")
    reranker, runtime = load_cuda_reranker(comparison.model_config(name))
    short = evidence(1, text="Compiler design includes parsing.")
    long = evidence(2, text="student " * 520)
    result = reranker.rerank("What is compiler design?", [short, long])
    assert runtime["device"] == "cuda:0" and runtime["dtype"] == "torch.float32"
    assert not runtime["matmul_allow_tf32"] and not runtime["cudnn_allow_tf32"]
    assert {hit.chunk.chunk_id for hit in result.results} == {short.chunk_id, long.chunk_id}
    assert all(isfinite(hit.score) for hit in result.results)
    clipped = next(hit for hit in result.results if hit.chunk is long)
    assert clipped.tokens.untruncated > clipped.tokens.retained == 512
