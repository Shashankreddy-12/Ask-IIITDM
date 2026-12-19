"""Compare cross-encoders using the receipt-verified Phase 6A development pools."""

from argparse import ArgumentParser
from datetime import datetime, timezone
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
from time import perf_counter

from scripts.documents import ROOT
from scripts.evaluate import LOCAL_OUTPUT, output_path, save
from scripts.evaluate_hybrid import compare_modes, latency
from scripts.evaluate_reranking import (
    POOLS, SETTINGS, measure_ranking, prepare_baseline, replay_scores, score_reranked,
    shared_pool, summarize_pool, verified_trace,
)
from scripts.evaluation.reranking import RerankError
from scripts.evaluation.reranking_cuda import CudaRerankerConfig, load_cuda_reranker, rerank_with_batch_backoff

BGE_SETTINGS = ROOT / "eval/configs/phase6a1-bge-reranker.json"
PHASE6A_BASELINE_SHA256 = "033f9c09cd0c5fa0d996c81fa7a8412ca1e31a4243e2d5edcec2c02fb509b7ac"
PHASE6A_MINILM_SHA256 = "444246320d0901e9102e2cd80e55aa0acaf44bf234996b1e37b7532c00b73de2"
STAGES = ("tokenization_ms", "inference_ms", "ordering_ms", "end_to_end_ms")


def source_sha256(path):
    return sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def model_config(name):
    bge = CudaRerankerConfig.model_validate_json(BGE_SETTINGS.read_bytes())
    if name == "bge":
        return bge
    if name != "minilm":
        raise ValueError("Unknown cross-encoder comparison model.")
    minilm = json.loads(SETTINGS.read_bytes())
    minilm.update(device=bge.device, dtype=bge.dtype, batch_size=bge.batch_size,
                  allow_tf32=bge.allow_tf32, max_length=bge.max_length, threads=bge.threads)
    minilm["dependencies"]["torch"] = bge.dependencies["torch"]
    return CudaRerankerConfig.model_validate(minilm)


def verify_ranked_pairs(original, reranked):
    """Check identity, provenance, rank continuity and stable raw-score order."""
    before = {hit["chunk_id"]: hit for hit in original["ranked"]}
    after = reranked["ranked"]
    scores = reranked["reranking"]
    if (len(after) != len(before) or {hit["chunk_id"] for hit in after} != before.keys()
            or scores.keys() != before.keys() or reranked["filters"] != original["filters"]
            or reranked["candidate_evidence"] != original["candidate_evidence"]):
        raise ValueError("Phase 6A membership, scope or evidence coverage differs.")
    for rank, hit in enumerate(after, 1):
        key = hit["chunk_id"]
        if (hit != (before[key] | {"rank": rank}) or scores[key]["rank"] != rank
                or scores[key]["original_rank"] != before[key]["rank"] or not isfinite(scores[key]["score"])):
            raise ValueError("Phase 6A provenance, ranks or scores differ.")
    order = sorted(scores, key=lambda key: (-scores[key]["score"], key))
    if [hit["chunk_id"] for hit in after] != order:
        raise ValueError("Phase 6A score order differs.")


def verify_phase6a(baseline, candidates, cases, config, registry):
    prior = verified_trace(LOCAL_OUTPUT / "phase6a-baseline-replay.json", PHASE6A_BASELINE_SHA256)
    minilm = verified_trace(LOCAL_OUTPUT / "phase6a-reranking.json", PHASE6A_MINILM_SHA256)
    identity = minilm["identity"]
    pinned_sources = ("scripts/evaluate_reranking.py", "scripts/evaluation/reranking.py")
    if (not prior["verified"] or baseline["rows"] != prior["rows"] or baseline["summary"] != prior["summary"]
            or any(value != prior["identity"][key] or value != identity[key]
                   for key, value in baseline["identity"].items() if key != "worktree")
            or identity["baseline_sha256"] != PHASE6A_BASELINE_SHA256
            or identity["reranker_config_sha256"] != source_sha256(SETTINGS)
            or identity["sources"] != {name: source_sha256(ROOT / name) for name in pinned_sources}):
        raise ValueError("Phase 6A baseline, sealed runtime source or configuration differs.")
    for pool in POOLS:
        historical = minilm["rows"][pool]
        if historical.keys() != cases.keys():
            raise ValueError("Phase 6A cohort differs.")
        for key, case in cases.items():
            row = historical[key]
            verify_ranked_pairs(baseline["rows"][pool][key], row)
            indexed = {chunk.chunk_id: chunk for chunk in candidates[key][pool]}
            ordered = [indexed[hit["chunk_id"]].model_copy(update={"rank": hit["rank"]}) for hit in row["ranked"]]
            rebuilt = measure_ranking(case, config, ordered, registry)
            if any(value != row[field] for field, value in rebuilt.items() if field != "timings"):
                raise ValueError(f"Phase 6A MiniLM evidence or context replay differs for {pool}/{key}.")
    return minilm


def run(args):
    import torch

    started = datetime.now(timezone.utc).isoformat()
    target = output_path(args.output)
    source_names = ("scripts/compare_cross_encoders.py", "scripts/evaluation/reranking_cuda.py",
                    "scripts/evaluate_reranking.py", "scripts/evaluation/reranking.py")
    sources = {name: source_sha256(ROOT / name) for name in source_names}
    settings = model_config(args.model)
    baseline, candidates, cases, config, registry = prepare_baseline()
    minilm = verify_phase6a(baseline, candidates, cases, config, registry)
    print("Verified the 120 original and 120 archived MiniLM ranking/context rows.", flush=True)
    reranker, runtime = load_cuda_reranker(settings)
    changes = []
    warmup = next(iter(cases))
    warm_pool = shared_pool(candidates[warmup])
    warm = rerank_with_batch_backoff(reranker, cases[warmup].query, warm_pool, f"warmup/{warmup}", changes)
    print(f"{settings.model} warm-up {warmup}: {len(warm.results)} pairs in {warm.total_ms:.1f} ms", flush=True)

    rows = {key: {} for key in POOLS}
    actual = {}
    for number, (key, case) in enumerate(cases.items(), 1):
        union = shared_pool(candidates[key])
        begin = perf_counter()
        try:
            scored = rerank_with_batch_backoff(reranker, case.query, union, key, changes)
        except (ValueError, RerankError) as exc:
            failure = {"id": key, "evidence": None, "error": {"stage": "retrieval", "code": type(exc).__name__},
                       "failed_retrieval_ms": (perf_counter() - begin) * 1000}
            actual[key] = {"pairs": len(union), "error": failure["error"], "detail": str(exc),
                           "elapsed_ms": failure["failed_retrieval_ms"]}
            for pool in POOLS:
                rows[pool][key] = failure
            print(f"{key} ({number}/{len(cases)}) failed: {exc}", flush=True)
            continue
        elapsed = (perf_counter() - begin) * 1000
        truncated = {hit.chunk.chunk_id: [hit.tokens.untruncated, hit.tokens.retained] for hit in scored.results
                     if hit.tokens.untruncated > hit.tokens.retained}
        actual[key] = {
            "pairs": len(union), "batch_size": reranker.config.batch_size, "truncated": truncated,
            "max_untruncated": max((hit.tokens.untruncated for hit in scored.results), default=0),
            "tokenization_ms": scored.tokenization_ms, "inference_ms": scored.inference_ms,
            "ordering_ms": scored.ordering_ms, "end_to_end_ms": elapsed,
        }
        for pool in POOLS:
            outcome = replay_scores(candidates[key][pool], scored)
            row = score_reranked(case, config, candidates[key][pool], registry, outcome, baseline["rows"][pool][key])
            verify_ranked_pairs(baseline["rows"][pool][key], row)
            rows[pool][key] = row
        print(f"{key} ({number}/{len(cases)}): {len(union)} pairs in {elapsed:.0f} ms", flush=True)

    summary = {pool: summarize_pool(rows[pool], cases, baseline["rows"][pool]) for pool in POOLS}
    for stats in summary.values():
        stats["replay_latency"] = stats.pop("latency")
    paired = {name: {pool: compare_modes(reference[pool], rows[pool], cases, 10) for pool in POOLS}
              for name, reference in (("original", baseline["rows"]), ("minilm_cpu", minilm["rows"]))}
    save(target, {
        "identity": baseline["identity"] | {
            "started_utc": started, "phase6a_baseline_sha256": PHASE6A_BASELINE_SHA256,
            "phase6a_minilm_sha256": PHASE6A_MINILM_SHA256,
            "settings_sha256": {path.name: source_sha256(path) for path in (SETTINGS, BGE_SETTINGS)}, "sources": sources,
        },
        "reranker": settings.model_dump(),
        "runtime": runtime | {
            "initial_batch_size": settings.batch_size, "final_batch_size": reranker.config.batch_size,
            "batch_changes": changes, "peak_cuda_allocated_bytes": torch.cuda.max_memory_allocated(),
            "peak_cuda_reserved_bytes": torch.cuda.max_memory_reserved(),
        },
        "warmup": {"id": warmup, "pairs": len(warm.results), "ms": warm.total_ms},
        "actual_inference": actual,
        "actual_latency": {stage: latency(item[stage] for item in actual.values() if "error" not in item)
                           for stage in STAGES},
        "rows": rows, "summary": summary, "paired": paired,
    })
    print(f"Saved {target}")
    return int(any("error" in item for item in actual.values()))


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True, choices=("bge", "minilm"))
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        return run(args)
    except (RerankError, ValueError, OSError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
