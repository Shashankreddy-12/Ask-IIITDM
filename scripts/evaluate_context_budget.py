"""Compare two context estimators on the sealed Phase 6A.1 development rankings."""

from argparse import ArgumentParser
from collections import Counter
from dataclasses import asdict
from functools import partial
from hashlib import sha256
from pathlib import Path
from statistics import mean, median

from apps.api.app.answering import context
from apps.api.app.answering.coverage import assess_coverage
from apps.api.app.retrieval.service import RetrievalResult, matches_filters
from scripts.compare_cross_encoders import (
    BGE_SETTINGS, PHASE6A_BASELINE_SHA256, PHASE6A_MINILM_SHA256, model_config,
    source_sha256, verify_phase6a, verify_ranked_pairs,
)
from scripts.documents import ROOT, sha256 as file_sha256
from scripts.evaluate import LOCAL_OUTPUT, output_path, save
from scripts.evaluate_hybrid import MATCHES, compare_modes
from scripts.evaluate_reranking import POOLS, SETTINGS, prepare_baseline, verified_trace
from scripts.evaluation.context_budget import (
    TOKENIZER_MODEL, TOKENIZER_NAME, TOKENIZER_VERSION, VOCAB_SHA256, load_tokenizer,
    model_input_estimate, replay_context,
)
from scripts.evaluation.metrics import covered_units, score_case, summarize_evidence
from scripts.evaluation.run import chunk_record, request_for

PRIOR_RECEIPTS = "phase5-checkpoint-prior-receipts.json"
PRIOR_RECEIPTS_SHA256 = "fff43c3d6ef83bd138c66c3598dfe8e1c690db2c492fa5fbda04b0e87785186e"
CAPTURES = {
    "phase6a1-bge.json": "8c7e7aff61b093d7d20ad9cfd0eb1d38eadea0a3f06d9a016d00bb02b43b768a",
    "phase6a1-minilm-gpu.json": "a4c8e91286b75158e02054f1e41da82e4e024f148cb5b01990bc4c118aa9204c",
    "phase6a1-named-audit.json": "30650414d43e797738f6db6cdffe8ae8be09edc9a58c1314cb7af98cc2757bf3",
    "phase6a1-inventory.json": "e4d1c9ed32416de681581bd6c41a19df01fab1b96b8661d94baab018012ee4ec",
    "phase6a-baseline-replay.json": PHASE6A_BASELINE_SHA256,
    "phase6a-reranking.json": PHASE6A_MINILM_SHA256,
    "phase6a-baseline.json": "da170d4ece38a7564f7d00659c3cf4c33b3701ee8be66f2cfd82b540b607d2ad",
    "phase6a-environment.json": "7bee6d49b6779b363f270a4035666d999d764ed8b57800c6644d186dffc722cd",
    "phase6a-frozen-verification.json": "95e413840c37d734614c6b1bbf5054c025a3ce4ee4ef139613e8df19f7578fc3",
    "phase6a-inventory.json": "1c36e5ad78b2af029533be47606f42fc56e38e372961e23ec1d10703e5ab7c82",
    "phase6a-named-audit.json": "3e524b09220413fc73a0fb3675e96c887750149214bc58fc65ac7e4060b9fd05",
    "phase6a-shared-memory.json": "d5d9f9ec6c549c4ecba729267391326b01cc4b81c250c5ecf28afc5b47c46a1f",
    "phase3-budget-review/replay.py": "d1f820b801d880580a060d7c28abb669739a8ffa763ebbd9100c1186550d2ec2",
    "phase3-budget-review/results.json": "f6d92c460dcdd286f067d4beaf3e10c1b92230be6c015459540a6f76b2a08a32",
    "phase3_diagnostics.json": "0f9be5e033d13f8c8bd85e745780dba2085499d041ffeb52727b50bfd452d8fc",
}
RANK_FIELDS = ("at_k", "first_rank", "reciprocal_rank_at_10", "retrieved", "retrieval_miss")


def verify_captures(baseline, cases):
    historical = verified_trace(LOCAL_OUTPUT / PRIOR_RECEIPTS, PRIOR_RECEIPTS_SHA256)
    receipts = historical | CAPTURES
    for name, expected in receipts.items():
        if file_sha256(LOCAL_OUTPUT / name) != expected:
            raise ValueError(f"Archived receipt mismatch for {name}.")

    sources = {name: source_sha256(ROOT / name) for name in (
        "scripts/compare_cross_encoders.py", "scripts/evaluation/reranking_cuda.py",
        "scripts/evaluate_reranking.py", "scripts/evaluation/reranking.py",
    )}
    settings = {path.name: source_sha256(path) for path in (SETTINGS, BGE_SETTINGS)}
    bge = None
    for model, name in (("bge", "phase6a1-bge.json"), ("minilm", "phase6a1-minilm-gpu.json")):
        capture = verified_trace(LOCAL_OUTPUT / name, receipts[name])
        identity = capture["identity"]
        if (any(identity[key] != value for key, value in baseline["identity"].items() if key != "worktree")
                or identity["phase6a_baseline_sha256"] != PHASE6A_BASELINE_SHA256
                or identity["phase6a_minilm_sha256"] != PHASE6A_MINILM_SHA256
                or identity["sources"] != sources or identity["settings_sha256"] != settings
                or capture["reranker"] != model_config(model).model_dump()
                or capture["actual_inference"].keys() != cases.keys()):
            raise ValueError(f"Phase 6A.1 identity mismatch for {model}.")
        for pool in POOLS:
            if capture["rows"][pool].keys() != cases.keys():
                raise ValueError(f"Phase 6A.1 cohort mismatch for {model}/{pool}.")
            for key, archived in capture["rows"][pool].items():
                verify_ranked_pairs(baseline["rows"][pool][key], archived)
        if model == "bge":
            bge = capture
    return bge, receipts | {PRIOR_RECEIPTS: PRIOR_RECEIPTS_SHA256}


def reconstruct_input(case, config, registry, candidates, archived):
    request = request_for(case, config)
    frozen = {item.chunk_id: item for item in candidates}
    ranked = [frozen[hit["chunk_id"]].model_copy(update={"rank": hit["rank"]}) for hit in archived["ranked"]]
    if (len(ranked) != len(frozen) or {item.chunk_id for item in ranked} != frozen.keys()
            or [chunk_record(item) for item in ranked] != archived["ranked"]
            or archived["filters"] != request.filters.model_dump(exclude_none=True)
            or any(not matches_filters(item.document, request.filters) for item in ranked)):
        raise ValueError(f"Ranking or scope drift for {case.id}.")
    prefix = ranked[:request.top_k]
    if [item.chunk_id for item in prefix] != archived["production_ids"]:
        raise ValueError(f"Top-five input drift for {case.id}.")
    retrieval = RetrievalResult(
        snapshot_id=config.snapshot_id, configuration_id=config.embedding_configuration_id,
        strategy=request.strategy, filters=request.filters, top_k=request.top_k, limitations=registry,
        results=prefix, timings={"query_embedding_ms": 0, "database_search_ms": 0, "end_to_end_ms": 0},
    )
    return request, retrieval, ranked


def score_admission(case, ranked, replay, config):
    return score_case(case, ranked[:config.rank_pool_k], list(replay.context.admitted.values()),
                      production_k=config.production_top_k)


def verify_heuristic(archived, replay, score):
    expected = (archived["estimated_input_units"], archived["admitted"], archived["excluded"], archived["evidence"])
    observed = (
        replay.context.estimated_input_tokens,
        {key: chunk_record(item, include_text=True) for key, item in replay.context.admitted.items()},
        [asdict(item) for item in replay.context.excluded],
        score,
    )
    if observed != expected:
        raise ValueError(f"Production heuristic replay differs for {archived['id']}.")


def context_row(case_id, request, retrieval, replay, score, common_estimator, reserve):
    ctx = replay.context
    guard = assess_coverage(request, retrieval, ctx.admitted)
    return {
        "id": case_id, "error": None, "evidence": score,
        "estimated_input_units": ctx.estimated_input_tokens,
        "estimated_input_with_completion": ctx.estimated_input_tokens + reserve,
        "empty_input_units": replay.empty_input_units,
        "common_gpt_oss_prompt_units": common_estimator(ctx.messages, request.query),
        "admitted": {key: chunk_record(item, include_text=True) for key, item in ctx.admitted.items()},
        "excluded": [asdict(item) for item in ctx.excluded], "trials": replay.trials,
        "prompt_sha256": sha256(context._json(ctx.messages).encode("utf-8")).hexdigest(),
        "coverage": {
            "decision": asdict(guard.decision) if guard.decision else None,
            "qualifications": [item.model_dump(mode="json") for item in guard.qualifications],
            "historical_documents": sorted(guard.historical_documents),
            "current_applicability_requested": guard.current_applicability_requested,
        },
    }


def summarize_mode(rows, cases, depth, candidate_coverage):
    report = summarize_evidence([row | {"has_expected_units": bool(cases[key].evidence)}
                                 for key, row in rows.items()], depth)
    costs = {}
    for field in ("estimated_input_units", "estimated_input_with_completion", "common_gpt_oss_prompt_units"):
        values = [row[field] for row in rows.values()]
        costs[field] = {"total": sum(values), "mean": mean(values), "median": median(values),
                        "min": min(values), "max": max(values)}
    return report | {
        "candidate_coverage": candidate_coverage, "prompt_sizes": costs,
        "admitted_chunks": sum(len(row["admitted"]) for row in rows.values()),
        "exclusions": dict(Counter(item["reason"] for row in rows.values() for item in row["excluded"])),
        "evidence_per_1000_common_prompt_units": {
            match: 1000 * report[match]["admitted_units"] / costs["common_gpt_oss_prompt_units"]["total"]
            for match in MATCHES
        },
        "semantic_answer_quality": None,
    }


def compare_admission(reference, alternative, cases, depth):
    result = compare_modes(reference, alternative, cases, depth)
    for key, pair in result["per_case"].items():
        before, after = reference[key], alternative[key]
        left, right = ({item["chunk_id"] for item in row["admitted"].values()} for row in (before, after))
        pair["admitted_chunks"] = {"gained": sorted(right - left), "lost": sorted(left - right)}
        pair["common_prompt_units_delta"] = after["common_gpt_oss_prompt_units"] - before["common_gpt_oss_prompt_units"]
        pair["coverage_changed"] = before["coverage"] != after["coverage"]
    return result


def run(target, cache):
    baseline, candidates, cases, config, registry = prepare_baseline()
    verify_phase6a(baseline, candidates, cases, config, registry)
    bge, receipts = verify_captures(baseline, cases)
    reserve = config.generation_settings.max_completion_tokens
    if (config.context_budget, reserve, context.FRAMING_RESERVE,
            config.production_top_k, config.rank_pool_k) != (6500, 1024, 512, 5, 10):
        raise ValueError("Phase 6B.1 requires the sealed production budget, allowances and depths.")

    inputs = {}
    for name, capture in (("original", baseline), ("bge", bge)):
        for pool in POOLS:
            group = inputs[f"{name}_{pool}"] = {}
            for key, case in cases.items():
                archived = capture["rows"][pool][key]
                request, retrieval, ranked = reconstruct_input(case, config, registry, candidates[key][pool], archived)
                replay = replay_context(request, retrieval, config.context_budget, reserve, context.estimate_input)
                score = score_admission(case, ranked, replay, config)
                verify_heuristic(archived, replay, score)
                coverage = {match: sorted(covered_units(ranked, case.evidence, match)) for match in MATCHES}
                if coverage != archived["candidate_evidence"]:
                    raise ValueError(f"Candidate evidence drift for {name}/{pool}/{key}.")
                group[key] = request, retrieval, ranked, replay, score, coverage
    print(f"Verified {sum(map(len, inputs.values()))} production admissions against their captures.", flush=True)

    estimate = partial(model_input_estimate, encoding=load_tokenizer(cache))
    conditions = {}
    for name, group in inputs.items():
        modes = {"heuristic": {}, "tokenizer": {}}
        rankings = {}
        for key, (request, retrieval, ranked, before, baseline_score, coverage) in group.items():
            alternative = replay_context(request, retrieval, config.context_budget, reserve, estimate)
            new_score = score_admission(cases[key], ranked, alternative, config)
            if any(baseline_score[match][field] != new_score[match][field] for match in MATCHES for field in RANK_FIELDS):
                raise ValueError(f"Retrieval metric drift for {name}/{key}.")
            for mode, replay, score in (("heuristic", before, baseline_score), ("tokenizer", alternative, new_score)):
                modes[mode][key] = context_row(key, request, retrieval, replay, score, estimate, reserve)
            rankings[key] = {
                "filters": request.filters.model_dump(exclude_none=True), "candidate_evidence": coverage,
                "ranked_ids": [hit.chunk_id for hit in ranked],
                "context_input": [chunk_record(hit) for hit in retrieval.results],
            }
        coverage = {match: sum(len(row["candidate_evidence"][match]) for row in rankings.values()) for match in MATCHES}
        conditions[name] = {
            "rankings": rankings, "modes": modes,
            "summary": {mode: summarize_mode(rows, cases, config.rank_pool_k, coverage) for mode, rows in modes.items()},
            "paired": compare_admission(modes["heuristic"], modes["tokenizer"], cases, config.rank_pool_k),
        }
        print(f"Completed {name}: {len(group)} paired contexts.", flush=True)
    identity = {key: value for key, value in baseline["identity"].items() if key != "worktree"}
    save(target, {"identity": identity | {
        "head": baseline["identity"]["worktree"]["head"], "source_receipts": receipts,
        "framing_reserve": context.FRAMING_RESERVE,
        "tokenizer": {"name": TOKENIZER_NAME, "model": TOKENIZER_MODEL,
                      "version": TOKENIZER_VERSION, "vocabulary_sha256": VOCAB_SHA256},
        "sources": {name: source_sha256(ROOT / name) for name in (
            "scripts/evaluate_context_budget.py", "scripts/evaluation/context_budget.py",
            "apps/api/app/answering/context.py", "apps/api/app/answering/coverage.py",
        )},
    }, "conditions": conditions})
    print(f"Saved {target}", flush=True)


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--tokenizer-cache", type=Path,
                        default=LOCAL_OUTPUT / "phase3-budget-review/tokenizer-cache")
    args = parser.parse_args(argv)
    try:
        run(output_path(args.output), args.tokenizer_cache)
    except (ValueError, OSError) as exc:
        parser.exit(1, f"{exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
