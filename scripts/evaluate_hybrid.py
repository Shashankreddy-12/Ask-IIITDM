"""Run Phase 5 development-only retrieval and context experiments."""

from argparse import ArgumentParser
from collections import Counter
from dataclasses import asdict
from datetime import datetime, timezone
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
from statistics import median
from time import perf_counter
from typing import Literal

from pydantic import ValidationError

from apps.api.app.answering.context import build_context
from apps.api.app.retrieval.corpus import CorpusError, load_frozen_corpus
from apps.api.app.retrieval.database import connect
from apps.api.app.retrieval.embeddings import EmbeddingService
from apps.api.app.retrieval.fusion import HybridConfig
from apps.api.app.retrieval.service import (
    Digest, LEXICAL_CONFIG, RetrievalMode, RetrievalRequest, RetrievalService, matches_filters,
)
from scripts.documents import ROOT
from scripts.evaluate import LOCAL_OUTPUT, output_path, save
from scripts.evaluation.artifacts import is_reference_cohort, load_saved_run
from scripts.evaluation.dataset import LabelModel, read_development, validate_sources
from scripts.evaluation.metrics import average, covered_units, paired_evidence, score_case, summarize_evidence
from scripts.evaluation.run import (
    BASELINE, RETRIEVAL_ERRORS, chunk_record, load_config, pinned_retriever, production_source_differences,
    request_for,
)

PLAN = ROOT / "eval/configs/phase5-retrieval.json"
STARTING_COMMIT = "2a88410701715bce5723f3860d289c61fb85e97c"
MODES = ("dense", "lexical", "hybrid")
MATCHES = ("strict", "collective")


class Experiment(LabelModel):
    modes: tuple[RetrievalMode, ...]
    fusion: HybridConfig


class Plan(LabelModel):
    schema_version: Literal[1]
    name: Literal["phase5-retrieval-development"]
    starting_commit: Literal[STARTING_COMMIT]
    baseline_config_sha256: Digest
    candidate_depth: Literal[20]
    warmup_case_indices: tuple[int, ...]
    experiments: dict[str, Experiment]
    changed_production_sources: dict[str, Digest]
    experiment_sources: dict[str, Digest]


def read_plan() -> tuple[Plan, str]:
    raw = PLAN.read_bytes().replace(b"\r\n", b"\n")
    plan = Plan.model_validate_json(raw)
    baseline, digest = load_config(BASELINE)
    if plan.baseline_config_sha256 != digest:
        raise ValueError("The experiment requires the approved Phase 3 settings.")
    primary = plan.experiments.get("primary")
    if primary != Experiment(modes=MODES, fusion=HybridConfig()):
        raise ValueError("The primary run requires dense, lexical and hybrid with the initial RRF settings.")
    for variant in plan.experiments.values():
        if variant == primary:
            continue
        cfg = variant.fusion
        if variant.modes != ("hybrid",) or cfg.dense_pool != cfg.lexical_pool or (
            (cfg.dense_pool != 20) == (cfg.rrf_constant != 60)
        ):
            raise ValueError("Each sensitivity run must change exactly one factor.")
    if production_source_differences(baseline.production_commit) != plan.changed_production_sources.keys():
        raise ValueError("The working production source changes differ from the Phase 5 plan.")
    for name, expected in (plan.changed_production_sources | plan.experiment_sources).items():
        path = ROOT / name
        if path.is_symlink() or sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest() != expected:
            raise ValueError(f"Source checksum mismatch: {name}")
    return plan, sha256(raw).hexdigest()


def measure(case, mode, depth, config, retriever) -> dict:
    request = request_for(case, config).model_copy(update={"mode": mode})
    probe = RetrievalRequest.model_validate(request.model_dump() | {"top_k": depth})
    row = {"id": case.id, "filters": case.filters.model_dump(exclude_none=True), "evidence": None, "error": None}
    started = perf_counter()
    try:
        ranked = retriever.retrieve(probe)
    except RETRIEVAL_ERRORS as exc:
        return row | {"error": {"stage": "retrieval", "code": type(exc).__name__},
                      "failed_retrieval_ms": (perf_counter() - started) * 1000}
    if (ranked.mode, ranked.strategy, ranked.filters, ranked.top_k) != (mode, probe.strategy, probe.filters, depth):
        raise ValueError(f"Retrieval metadata drift for {case.id}, {mode}.")
    if any(not matches_filters(hit.document, probe.filters) for hit in ranked.results):
        raise ValueError(f"Result outside the requested metadata scope for {case.id}, {mode}.")
    output = ranked.results[:config.production_top_k]
    production = ranked.model_copy(update={"results": output, "top_k": config.production_top_k})
    ctx = build_context(request, production, config.context_budget, config.generation_settings.max_completion_tokens)
    admitted = list(ctx.admitted.values())
    return row | {
        "evidence": score_case(case, ranked.results[:config.rank_pool_k], admitted,
                               production_k=config.production_top_k),
        "ranked": [chunk_record(hit) for hit in ranked.results],
        "candidate_ids": ranked.hybrid_candidates.model_dump() if ranked.hybrid_candidates else None,
        "unit_first_ranks": {
            match: {unit.id: next((k for k in range(1, len(ranked.results) + 1)
                                   if covered_units(ranked.results[:k], [unit], match)), None)
                    for unit in case.evidence}
            for match in MATCHES
        },
        "production_ids": [hit.chunk_id for hit in output],
        "admitted": {key: chunk_record(hit, include_text=True) for key, hit in ctx.admitted.items()},
        "excluded": [asdict(item) for item in ctx.excluded],
        "estimated_input_units": ctx.estimated_input_tokens,
        "timings": ranked.timings.model_dump(),
    }


def latency(values) -> dict:
    samples = sorted(values)
    n = len(samples)
    return {"n": n, "median_ms": median(samples) if n else None,
            "p95_ms": samples[ceil(0.95 * n) - 1] if n else None}


def summarize(rows, cases, k) -> dict:
    labeled = [row | {"has_expected_units": bool(cases[row["id"]].evidence)} for row in rows]
    measured = summarize_evidence(labeled, k)
    cohort = [row | {"evidence": score_case(cases[row["id"]], [], [])} if row["error"] else row for row in labeled]
    operational = summarize_evidence(cohort, k)
    return {
        "measured": measured,
        "full_cohort_failures_as_zero": {match: operational[match] | {
            "mrr_at_5": average(
                row["evidence"][match]["reciprocal_rank_at_10"]
                if (row["evidence"][match]["first_rank"] or 0) <= 5 else 0.0 for row in cohort
            ),
            "evidence_unit_context_recall": (
                operational[match]["admitted_units"] / operational[match]["expected_units"]
                if operational[match]["expected_units"] else None
            ),
        } for match in MATCHES},
        "latency": latency(row["timings"]["end_to_end_ms"] for row in rows if not row["error"]),
        "failed_latency": latency(row["failed_retrieval_ms"] for row in rows if row["error"]),
        "retrieval_failure_types": dict(Counter(row["error"]["code"] for row in rows if row["error"])),
        "empty_results": sum(not row.get("ranked") for row in rows if not row["error"]),
        "chunks": {key: sum(len(row.get(key, ())) for row in rows) for key in ("production_ids", "admitted", "excluded")},
        "exclusions": dict(Counter(item["reason"] for row in rows for item in row.get("excluded", ()))),
        "semantic_answer_quality": None,
    }


def compare_modes(reference, candidate, cases, depth):
    comparison = paired_evidence(reference, candidate, cases, depth, depth)
    comparison["per_case"] = {}
    for case_id in cases:
        left, right = reference[case_id]["evidence"], candidate[case_id]["evidence"]
        if left is None or right is None:
            continue
        comparison["per_case"][case_id] = {}
        for match in MATCHES:
            l, r = left[match], right[match]
            pairs = {"at_5": (l["at_k"]["5"]["units"], r["at_k"]["5"]["units"]),
                     "at_10": (l["at_k"]["10"]["units"], r["at_k"]["10"]["units"]),
                     "admitted": (l["admitted"], r["admitted"])}
            comparison["per_case"][case_id][match] = {
                "first_rank": [l["first_rank"], r["first_rank"]],
                **{key: {"gained": sorted(set(y) - set(x)), "lost": sorted(set(x) - set(y))}
                   for key, (x, y) in pairs.items()},
            }
    return comparison


def historical_differences(dense, reference, rank_depth):
    failures = {}
    for case_id, row in dense.items():
        other = reference[case_id]
        if row["error"]:
            failures[case_id] = ["retrieval"]
            continue
        pairs = {
            "top_10": ([hit["chunk_id"] for hit in row["ranked"][:rank_depth]],
                       [hit["chunk_id"] for hit in other["ranked"]]),
            "admitted": tuple({key: hit["chunk_id"] for key, hit in value["admitted"].items()}
                              for value in (row, other)),
            **{field: (row[field], other[field]) for field in ("excluded", "estimated_input_units", "evidence")},
        }
        if differences := [name for name, (a, b) in pairs.items() if a != b]:
            failures[case_id] = differences
    return failures


def arm_overlap(rows, standalone, fusion, standalone_depth):
    details, prefix_differences = {}, {}
    for case_id, row in rows.items():
        if row["error"]:
            continue
        arms = row["candidate_ids"]
        dense, lexical = set(arms["dense"]), set(arms["lexical"])
        common, total = len(dense & lexical), len(dense | lexical)
        details[case_id] = dict(dense=len(dense), lexical=len(lexical), shared=common,
                                union=total, jaccard=common / total if total else None)
        for mode, limit in (("dense", fusion.dense_pool), ("lexical", fusion.lexical_pool)):
            arm = standalone[mode][case_id]
            if arm["error"]:
                continue
            common_depth = min(limit, standalone_depth)
            expected = [hit["chunk_id"] for hit in arm["ranked"][:common_depth]]
            if arms[mode][:common_depth] != expected:
                prefix_differences.setdefault(case_id, []).append(mode)
    return {"per_case": details, "mean_shared": average(row["shared"] for row in details.values()),
            "mean_jaccard": average(row["jaccard"] for row in details.values()),
            "standalone_prefix_differences": prefix_differences}


def run(args) -> int:
    plan, plan_hash = read_plan()
    experiment = plan.experiments[args.experiment]
    config, baseline_hash = load_config(BASELINE)
    manifest, cases = read_development()
    case_map = {case.id: case for case in cases}
    if not is_reference_cohort(manifest, "development", set(case_map), set(case_map)):
        raise ValueError("The experiment requires the original Phase 4 development dataset.")
    corpus = load_frozen_corpus()
    validate_sources(manifest, cases, corpus, (LOCAL_OUTPUT / "cleaned_pages.jsonl").read_bytes())
    model = EmbeddingService()
    config.verify_runtime(corpus.snapshot_id, model.configuration_id)
    reference_run, reference, _, ref_identity = load_saved_run(args.reference, BASELINE, manifest, cases)
    if (ref_identity["capture_provenance"] != "original_phase4_reference" or ref_identity["split"] != "development"
            or reference_run["mode"] != "offline"):
        raise ValueError("Supply the receipt-verified original Phase 4 offline trace.")
    target = output_path(args.output)
    identity = {
        "schema_version": 1, "configuration_kind": plan.name, "plan_sha256": plan_hash,
        "baseline_configuration_sha256": baseline_hash, "starting_commit": plan.starting_commit,
        "dataset": manifest.model_dump(), "split": "development", "mode": "offline",
        "reference": ref_identity, "lexical": LEXICAL_CONFIG.model_dump(mode="json"),
        "candidate_depth": plan.candidate_depth, "ranking_depth": config.rank_pool_k,
        "production_top_k": config.production_top_k, "warmup_case_indices": plan.warmup_case_indices,
        "context_budget": config.context_budget, "embedding_configuration_id": model.configuration_id,
    }
    # Sensitivity reports are tied to a completed, consistent primary artifact.
    primary_sha = None
    if args.experiment != "primary":
        if args.primary is None:
            raise ValueError("Sensitivity runs require --primary with the completed primary run.")
        raw = args.primary.read_bytes()
        primary = json.loads(raw)
        if (primary["identity"] != json.loads(json.dumps(identity)) or primary["experiment"] != "primary"
                or not primary["verified"] or any(set(primary["rows"][mode]) != set(case_map) for mode in MODES)):
            raise ValueError("Primary artifact does not match this plan and cohort.")
        primary_sha = sha256(raw).hexdigest()
    with connect() as connection:
        database = connection.execute(
            "SELECT current_setting('server_version') AS postgres, "
            "(SELECT extversion FROM pg_extension WHERE extname = 'vector') AS pgvector"
        ).fetchone()
    payload = {
        "identity": identity, "experiment": args.experiment, "settings": experiment.model_dump(mode="json"),
        "primary_sha256": primary_sha, "started_utc": datetime.now(timezone.utc).isoformat(),
        "model_runtime": model.runtime, "database": database, "verified": False,
        "rows": {mode: {} for mode in experiment.modes}, "summary": {},
    }
    save(target, payload)
    retriever = pinned_retriever(RetrievalService(model, hybrid_config=experiment.fusion), config)
    for index in plan.warmup_case_indices:
        for mode in experiment.modes:
            row = measure(cases[index], mode, plan.candidate_depth, config, retriever)
            if row["error"]:
                # Continue the same cohort so persistent failures remain explicit in the comparison.
                payload.setdefault("warmup_failures", []).append({"id": row["id"], "mode": mode} | row["error"])
    rows = payload["rows"]
    for i, case in enumerate(cases):
        offset = i % len(experiment.modes)
        for mode in experiment.modes[offset:] + experiment.modes[:offset]:
            rows[mode][case.id] = measure(case, mode, plan.candidate_depth, config, retriever)
        save(target, payload)
        print(f"{args.experiment} {case.id} ({i + 1}/{len(cases)})", flush=True)
    payload["summary"] = {mode: summarize(values.values(), case_map, config.rank_pool_k) for mode, values in rows.items()}
    if args.experiment == "primary":
        payload["phase4_differences"] = historical_differences(rows["dense"], reference, config.rank_pool_k)
        payload["paired"] = {mode: compare_modes(rows["dense"], rows[mode], case_map, config.rank_pool_k)
                             for mode in ("lexical", "hybrid")}
        standalone = rows
    else:
        standalone = primary["rows"]
        payload["paired"] = {"hybrid": compare_modes(standalone["hybrid"], rows["hybrid"], case_map, config.rank_pool_k)}
    payload["overlap"] = arm_overlap(rows["hybrid"], standalone, experiment.fusion, plan.candidate_depth)
    payload["verified"] = not (payload.get("phase4_differences") or payload["overlap"]["standalone_prefix_differences"])
    save(target, payload)
    print(f"Saved {target}")
    return 0 if payload["verified"] else 1


def main(argv=None) -> int:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("experiment", choices=("primary", "pool-10", "pool-40", "rrf-10", "rrf-30"))
    parser.add_argument("--reference", type=Path, default=LOCAL_OUTPUT / "phase4-v1-development-offline.json")
    parser.add_argument("--primary", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        return run(args)
    except ValidationError:
        parser.exit(2, "Phase 5 experiment configuration is invalid.\n")
    except RETRIEVAL_ERRORS + (CorpusError, OSError, ValueError, KeyError, IndexError) as exc:
        parser.exit(2, f"Phase 5 experiment failed: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
