"""Reproduce Phase 5 candidate rankings and evaluate a sealed Phase 6A reranking run."""

from argparse import ArgumentParser
from dataclasses import asdict, replace
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import platform
from statistics import mean
import subprocess
from time import perf_counter

from apps.api.app.retrieval.corpus import load_frozen_corpus
from apps.api.app.retrieval.fusion import HybridConfig, fuse, unique_ranks
from apps.api.app.retrieval.ingestion import _chunk_payload
from apps.api.app.retrieval.service import RetrievalResult, _evidence
from scripts.documents import ROOT
from scripts.evaluate import LOCAL_OUTPUT, output_path, save
from scripts.evaluate_bm25 import load_inputs
from scripts.evaluate_exact_identifiers import PHASE51_SHA256
from scripts.evaluate_hybrid import MATCHES, compare_modes, historical_differences, latency, measure, summarize
from scripts.evaluation.artifacts import load_saved_run
from scripts.evaluation.dataset import read_development, validate_sources
from scripts.evaluation.metrics import covered_units
from scripts.evaluation.reranking import RerankError, RerankerConfig, Reranking, load_cross_encoder
from scripts.evaluation.run import BASELINE, RecordedRetriever, load_config

CHECKPOINT = "6e6696163cfe9b4927fd0299a6dc5d2dde5a86d9"
SETTINGS = ROOT / "eval/configs/phase6a-reranking.json"
EXACT_SHA256 = "c7211b1a4414e036ea54b49fadd6ec1731f13c04df0d091b0435bde49af62938"
POOLS = ("A", "B", "C", "D")
EXPECTED_COVERAGE = dict(zip(POOLS, (27, 28, 29, 30)))


def verified_trace(path, expected):
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != expected:
        raise ValueError(f"Archived receipt mismatch for {path.name}.")
    return json.loads(raw)


def archive_ranked(row, chunks):
    if row["error"]:
        raise ValueError("Archived ranking contains a failed arm.")
    hits = row["ranked"]
    if len(hits) > 20 or len({hit["chunk_id"] for hit in hits}) != len(hits):
        raise ValueError("Archived ranking violates candidate depth or uniqueness.")
    for hit in hits:
        frozen = chunks[hit["chunk_id"]].model_dump(mode="json", exclude={"embedding_text"})
        if any(hit[field] != value for field, value in frozen.items()):
            raise ValueError("Archived candidate provenance differs from the freeze.")
    return hits


def original_membership(dense, lexical, bm25, added):
    """Build full historical orders from unlabeled candidate identities only."""
    d = unique_ranks(dense)
    lists = {"A": dense}
    for name, arm in (("B", lexical), ("C", bm25)):
        hits = fuse(d, unique_ranks(arm), HybridConfig())
        lists[name] = [
            {"chunk_id": hit.row["chunk_id"], "cosine_distance": hit.dense.row["cosine_distance"] if hit.dense else None,
             "lexical_score": hit.lexical.row.get("lexical_score") if hit.lexical else None,
             "rrf": {"dense_rank": hit.dense.rank if hit.dense else None,
                     "lexical_rank": hit.lexical.rank if hit.lexical else None,
                     "dense_contribution": float(hit.dense_contribution),
                     "lexical_contribution": float(hit.lexical_contribution), "score": float(hit.score)}}
            for hit in hits
        ]
    if len(added) > 4 or len(set(added)) != len(added) or set(added) & set(ids(lists["C"])):
        raise ValueError("Exact augmentation violates the archived addition constraints.")
    lists["D"] = lists["C"] + [{"chunk_id": key} for key in added]
    return lists


def ids(rows):
    return [row["chunk_id"] for row in rows]


def reconstruct(case_id, filters, primary, bm25, exact, chunks, registry):
    dense = archive_ranked(primary["rows"]["dense"][case_id], chunks)
    lexical = archive_ranked(primary["rows"]["lexical"][case_id], chunks)
    bm = archive_ranked(bm25["rows"]["bm25"][case_id], chunks)
    augmented = exact[case_id]
    if (primary["rows"]["hybrid"][case_id]["candidate_ids"] != {"dense": ids(dense), "lexical": ids(lexical)}
            or bm25["rows"]["hybrid_bm25"][case_id]["candidate_ids"] != {"dense": ids(dense), "bm25": ids(bm)}
            or augmented["filters"] != filters.model_dump(exclude_none=True)
            or augmented["baseline_ids"] != list(dict.fromkeys(ids(dense) + ids(bm)))
            or augmented["augmented_ids"] != augmented["baseline_ids"] + augmented["added_ids"]):
        raise ValueError(f"Archived fusion inputs disagree for {case_id}.")
    pools = original_membership(dense, lexical, bm, augmented["added_ids"])
    output = {}
    for key, rows in pools.items():
        evidence = []
        for row in rows:
            chunk = chunks[row["chunk_id"]]
            evidence.append(row | {
                "embedding_text": chunk.embedding_text, "sha256": chunk.sha256, "strategy": chunk.strategy,
                "token_count": chunk.token_count, "provenance": _chunk_payload(chunk),
                "metadata": chunk.document.model_dump(), "distance": row.get("cosine_distance"),
            })
        output[key] = _evidence(evidence, registry)
    return output


def measure_ranking(case, config, candidates, registry, timing_ms=0.0):
    depth = max(10, len(candidates))
    replay = RetrievalResult(
        snapshot_id=config.snapshot_id, configuration_id=config.embedding_configuration_id,
        strategy=config.strategy, filters=case.filters, limitations=registry, mode="dense", top_k=depth,
        results=candidates, timings={"query_embedding_ms": 0.0, "database_search_ms": 0.0,
                                     "end_to_end_ms": timing_ms},
    )
    row = measure(case, "dense", replay.top_k, config, RecordedRetriever(replay))
    row["candidate_evidence"] = {mode: sorted(covered_units(candidates, case.evidence, mode)) for mode in MATCHES}
    return row


def verify_baselines(rows, primary, bm25, phase4, case_ids):
    if historical_differences(rows["A"], phase4, 10):
        raise ValueError("Reconstructed dense rankings or context differ from the Phase 4 capture.")
    for name, saved in (("A", primary["rows"]["dense"]), ("B", primary["rows"]["hybrid"]),
                        ("C", bm25["rows"]["hybrid_bm25"]), ("D", bm25["rows"]["hybrid_bm25"])):
        for key in case_ids:
            current, original = rows[name][key], saved[key]
            if (current["ranked"][:len(original["ranked"])] != original["ranked"]
                    or any(current[field] != original[field] for field in
                           ("evidence", "admitted", "excluded", "estimated_input_units", "production_ids"))):
                raise ValueError(f"Archived baseline ranking or context differs for {name}/{key}.")
        for mode in MATCHES:
            if sum(len(row["candidate_evidence"][mode]) for row in rows[name].values()) != EXPECTED_COVERAGE[name]:
                raise ValueError(f"Historical candidate coverage differs for {name}/{mode}.")


def summarize_pool(rows, cases, candidate_rows):
    report = summarize(rows.values(), cases, 10)
    counts = [len(row["ranked"]) for row in candidate_rows.values()]
    report["candidate_count"] = {"min": min(counts), "max": max(counts), "mean": mean(counts),
                                 "total": sum(counts), "empty": counts.count(0)}
    report["candidate_evidence"] = {
        mode: sum(len(row["candidate_evidence"][mode]) for row in candidate_rows.values()) for mode in MATCHES
    }
    return report


def retained_evidence(chunk, end):
    """Clip only diagnostic source intervals to the retained document-token boundary."""
    spans = chunk.sources
    pos = len(chunk.embedding_text) - sum(span.end - span.start for span in spans) - 2 * (len(spans) - 1)
    visible = []
    for span in spans:
        length = min(span.end - span.start, max(0, end - pos))
        if length:
            visible.append(span.model_copy(update={"end": span.start + length}))
        pos += span.end - span.start + 2
    return chunk.model_copy(update={"sources": visible})


def score_reranked(case, config, candidates, registry, ranked, baseline):
    original = {chunk.chunk_id: chunk for chunk in candidates}
    if (len(ranked.results) != len(original) or {hit.chunk.chunk_id for hit in ranked.results} != original.keys()
            or any(hit.chunk is not original[hit.chunk.chunk_id] for hit in ranked.results)):
        raise ValueError("Reranking changed candidate membership or provenance.")
    reordered = [hit.chunk.model_copy(update={"rank": hit.rank}) for hit in ranked.results]
    row = measure_ranking(case, config, reordered, registry, ranked.total_ms)
    if row["candidate_evidence"] != baseline["candidate_evidence"] or row["filters"] != baseline["filters"]:
        raise ValueError("Reranking changed candidate evidence coverage or filters.")
    diagnostics = {}
    for hit in ranked.results:
        tokens = hit.tokens
        truncated = tokens.untruncated > tokens.retained
        hidden = (
            covered_units([hit.chunk], case.evidence, "strict")
            - covered_units([retained_evidence(hit.chunk, tokens.retained_document_end)], case.evidence, "strict")
        ) if truncated else set()
        diagnostics[hit.chunk.chunk_id] = asdict(tokens) | {
            "original_rank": hit.original_rank, "rank": hit.rank, "score": hit.score,
            "hidden_strict_units": sorted(hidden),
        }
    return row | {"reranking": diagnostics, "timings": {
        "tokenization_ms": ranked.tokenization_ms, "inference_ms": ranked.inference_ms,
        "ordering_ms": ranked.ordering_ms, "end_to_end_ms": ranked.total_ms,
    }}


def replay_scores(candidates, scored):
    """Filter the shared score order and retain ranks from this pool's original order."""
    start = perf_counter()
    original = {chunk.chunk_id: (rank, chunk) for rank, chunk in enumerate(candidates, 1)}
    members = [hit for hit in scored.results if hit.chunk.chunk_id in original]
    if len(members) != len(original):
        raise ValueError("The shared inference scores do not cover this pool.")
    replayed = [
        replace(hit, rank=rank, original_rank=original[hit.chunk.chunk_id][0], chunk=original[hit.chunk.chunk_id][1])
        for rank, hit in enumerate(members, 1)
    ]
    elapsed = (perf_counter() - start) * 1000
    return Reranking(replayed, 0.0, 0.0, elapsed, elapsed)


def shared_pool(pools):
    """Deduplicate the four inputs for inference, independently of evidence labels."""
    unique = {}
    for pool in POOLS:
        for chunk in pools[pool]:
            unique.setdefault(chunk.chunk_id, chunk)
    return list(unique.values())


def worktree_identity():
    subprocess.run(["git", "merge-base", "--is-ancestor", CHECKPOINT, "HEAD"], cwd=ROOT, check=True)
    return {
        "phase5_checkpoint": CHECKPOINT,
        "head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "status": subprocess.check_output(["git", "status", "--short", "--branch"], cwd=ROOT, text=True).splitlines(),
    }


def prepare_baseline():
    worktree = worktree_identity()
    phase51_plan, phase51_plan_hash, phase5_plan, primary = load_inputs(LOCAL_OUTPUT / "phase5-primary.json")
    bm25 = verified_trace(LOCAL_OUTPUT / "phase51-bm25-comparison.json", PHASE51_SHA256)
    augmentation = verified_trace(LOCAL_OUTPUT / "phase5-exact-identifiers-indexed.json", EXACT_SHA256)
    config, config_hash = load_config(BASELINE)
    manifest, cases = read_development()
    corpus = load_frozen_corpus()
    config.verify_runtime(corpus.snapshot_id, primary["identity"]["embedding_configuration_id"])
    validate_sources(manifest, cases, corpus, (LOCAL_OUTPUT / "cleaned_pages.jsonl").read_bytes())
    reference, phase4, _, phase4_identity = load_saved_run(
        LOCAL_OUTPUT / "phase4-v1-development-offline.json", BASELINE, manifest, cases,
    )
    case_map = {case.id: case for case in cases}
    exact = {row["id"]: row for row in augmentation["rows"]}
    if (len(cases), sum(bool(case.evidence) for case in cases), sum(len(case.evidence) for case in cases)) != (30, 25, 30):
        raise ValueError("Development denominators drifted.")
    if (reference["mode"] != "offline" or phase4_identity["capture_provenance"] != "original_phase4_reference"
            or any(run["identity"]["dataset"] != manifest.model_dump() or run["identity"]["split"] != "development"
                   for run in (primary, bm25, augmentation))
            or bm25["identity"]["plan_sha256"] != phase51_plan_hash or augmentation["identity"]["phase51_sha256"] != PHASE51_SHA256
            or exact.keys() != case_map.keys() or phase5_plan.candidate_depth != 20):
        raise ValueError("Archived experiment identity or cohort drifted.")
    chunks = {chunk.chunk_id: chunk for chunk in corpus.chunks if chunk.strategy == config.strategy}
    for key, provenance in augmentation["exact_chunk_provenance"].items():
        if chunks[key].model_dump(mode="json", exclude={"embedding_text"}) != provenance:
            raise ValueError("Exact-match provenance differs from the frozen corpus.")
    candidates = {case.id: reconstruct(case.id, case.filters, primary, bm25, exact, chunks, corpus.limitations)
                  for case in cases}
    rows = {pool: {key: measure_ranking(case, config, candidates[key][pool], corpus.limitations)
                   for key, case in case_map.items()} for pool in POOLS}
    verify_baselines(rows, primary, bm25, phase4, case_map)
    summary = {key: summarize_pool(rows[key], case_map, rows[key]) for key in POOLS}
    for stats in summary.values():
        stats["latency"] = None  # Archived order reconstruction does not measure retrieval latency.
    identity = {
        "split": "development", "dataset": manifest.model_dump(), "worktree": worktree,
        "snapshot_id": config.snapshot_id, "embedding_configuration_id": config.embedding_configuration_id,
        "config_sha256": config_hash, "strategy": config.strategy, "phase4": phase4_identity,
        "phase5_primary_sha256": phase51_plan.phase5_primary_sha256, "phase51_bm25_sha256": PHASE51_SHA256,
        "exact_augmentation_sha256": EXACT_SHA256, "candidate_depth_per_arm": 20, "rrf_constant": 60,
        "context_budget": config.context_budget, "completion_reserve": config.generation_settings.max_completion_tokens,
        "context_top_k": config.production_top_k, "rank_depth": config.rank_pool_k,
    }
    return {"identity": identity, "rows": rows, "summary": summary, "verified": True}, candidates, case_map, config, corpus.limitations


def run(args):
    started = datetime.now(timezone.utc).isoformat()
    target = output_path(args.output)
    baseline_target = output_path(args.baseline_output)
    if target == baseline_target:
        raise ValueError("Choose distinct paths for baseline and reranking.")
    baseline, candidates, cases, config, registry = prepare_baseline()
    save(baseline_target, baseline)
    print(f"Verified archived prefix rankings, context, and full candidate coverage. Saved {baseline_target}", flush=True)
    raw = SETTINGS.read_bytes().replace(b"\r\n", b"\n")
    model_config = RerankerConfig.model_validate_json(raw)
    reranker, runtime = load_cross_encoder(model_config)
    warmup = next(iter(cases))
    warm = reranker.rerank(cases[warmup].query, shared_pool(candidates[warmup]))
    print(f"Warm-up {warmup}: {len(warm.results)} unique pairs in {warm.total_ms:.1f} ms", flush=True)
    rows = {key: {} for key in POOLS}
    actual = {}
    for i, (key, case) in enumerate(cases.items(), 1):
        union = shared_pool(candidates[key])
        start = perf_counter()
        try:
            scored = reranker.rerank(case.query, union)
        except (ValueError, RerankError) as exc:
            failure = {"id": key, "evidence": None, "error": {"stage": "retrieval", "code": type(exc).__name__},
                       "failed_retrieval_ms": (perf_counter() - start) * 1000}
            actual[key] = {"pairs": len(union), "error": failure["error"], "elapsed_ms": failure["failed_retrieval_ms"]}
            for pool in POOLS:
                rows[pool][key] = failure
            print(f"Reranking failed for {key} ({i}/{len(cases)}): {type(exc).__name__}", flush=True)
            continue
        actual[key] = {"pairs": len(scored.results), "tokenization_ms": scored.tokenization_ms,
                       "inference_ms": scored.inference_ms, "ordering_ms": scored.ordering_ms,
                       "end_to_end_ms": scored.total_ms}
        for pool in POOLS:
            outcome = replay_scores(candidates[key][pool], scored)
            rows[pool][key] = score_reranked(case, config, candidates[key][pool], registry, outcome, baseline["rows"][pool][key])
        print(f"Reranked {key} ({i}/{len(cases)}), {len(union)} unique pairs in {scored.total_ms:.0f} ms", flush=True)
    summary = {pool: summarize_pool(rows[pool], cases, baseline["rows"][pool]) for pool in POOLS}
    for pool, stats in summary.items():
        scored = [row for row in rows[pool].values() if not row["error"]]
        pairs = [pair for row in scored for pair in row["reranking"].values()]
        stats["truncation"] = {"pairs": len(pairs), "truncated": sum(p["untruncated"] > p["retained"] for p in pairs),
                               "hidden_unit_pairs": sum(bool(p["hidden_strict_units"]) for p in pairs),
                               "max_untruncated": max((p["untruncated"] for p in pairs), default=None)}
        stats["replay_latency"] = stats.pop("latency")
    paired = {pool: compare_modes(baseline["rows"][pool], rows[pool], cases, 10) for pool in POOLS}
    save(target, {
        "identity": baseline["identity"] | {
            "started_utc": started, "baseline_sha256": sha256(baseline_target.read_bytes()).hexdigest(),
            "reranker_config_sha256": sha256(raw).hexdigest(),
            "sources": {name: sha256((ROOT / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
                        for name in ("scripts/evaluate_reranking.py", "scripts/evaluation/reranking.py")},
        },
        "reranker": model_config.model_dump(), "runtime": runtime | {"platform": platform.platform()},
        "warmup": {"id": warmup, "pool": "shared", "candidates": len(warm.results), "ms": warm.total_ms},
        "actual_inference": actual,
        "actual_latency": {stage: latency(row[stage] for row in actual.values() if not row.get("error"))
                           for stage in ("tokenization_ms", "inference_ms", "ordering_ms", "end_to_end_ms")},
        "rows": rows, "summary": summary, "paired": paired,
    })
    print(f"Saved {target}")
    return int(any(row["error"] for group in rows.values() for row in group.values()))


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    baseline = sub.add_parser("baseline")
    baseline.add_argument("--output", type=Path, required=True)
    model = sub.add_parser("check-model")
    model.add_argument("--download", action="store_true")
    experiment = sub.add_parser("run")
    experiment.add_argument("--baseline-output", type=Path, required=True)
    experiment.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "check-model":
            _, runtime = load_cross_encoder(RerankerConfig.model_validate_json(SETTINGS.read_bytes()), download=args.download)
            print(json.dumps(runtime, indent=2))
            return 0
        if args.command == "baseline":
            target = output_path(args.output)
            save(target, prepare_baseline()[0])
            print(f"Verified archived ranking and context. Saved {target}")
            return 0
        return run(args)
    except (ValueError, RerankError, OSError, KeyError, subprocess.SubprocessError) as exc:
        parser.exit(2, f"Phase 6A failed: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
