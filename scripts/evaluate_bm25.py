"""Compare five retrieval modes on the sealed development cohort for Phase 5.1."""

from argparse import ArgumentParser
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter
from typing import Literal

from pydantic import ValidationError

from apps.api.app.retrieval.corpus import CorpusError, load_frozen_corpus
from apps.api.app.retrieval.database import retrieval_connection
from apps.api.app.retrieval.embeddings import EmbeddingService
from apps.api.app.retrieval.fusion import HybridConfig, fuse, unique_ranks
from apps.api.app.retrieval.service import Digest, LEXICAL_CONFIG, LEXICAL_SQL, RetrievalRequest, RetrievalService
from scripts.documents import ROOT
from scripts.evaluate import LOCAL_OUTPUT, output_path, save
from scripts.evaluate_hybrid import MATCHES, MODES, compare_modes, latency, measure, read_plan, summarize
from scripts.evaluation.artifacts import is_reference_cohort
from scripts.evaluation.bm25 import BM25Settings, SnapshotBM25, require_active
from scripts.evaluation.dataset import LabelModel, read_development, validate_sources
from scripts.evaluation.metrics import covered_units
from scripts.evaluation.run import BASELINE, RETRIEVAL_ERRORS, RecordedRetriever, load_config, pinned_retriever, request_for

PLAN = ROOT / "eval/configs/phase5.1-bm25.json"
RUN_MODES = (*MODES, "bm25", "hybrid_bm25")
FUSION = HybridConfig()
PAIRS = (("lexical", "bm25"), ("hybrid", "hybrid_bm25"), ("dense", "hybrid_bm25"))


class ExperimentPlan(LabelModel):
    schema_version: Literal[1]
    name: Literal["phase5.1-bm25-development"]
    phase5_plan_sha256: Digest
    phase5_primary_sha256: Digest
    bm25: BM25Settings
    identifier_probes: dict[str, str]


def load_inputs(path: Path):
    raw = PLAN.read_bytes().replace(b"\r\n", b"\n")
    plan = ExperimentPlan.model_validate_json(raw)
    phase5_plan, phase5_hash = read_plan()
    if phase5_hash != plan.phase5_plan_sha256 or plan.bm25 != BM25Settings():
        raise ValueError("Phase 5.1 requires the original Phase 5 plan and initial BM25 settings.")
    receipt = path.read_bytes()
    if sha256(receipt).hexdigest() != plan.phase5_primary_sha256:
        raise ValueError("Phase 5.1 requires the original, receipt-verified Phase 5 primary trace.")
    baseline = json.loads(receipt)
    if not baseline["verified"] or baseline["experiment"] != "primary":
        raise ValueError("Phase 5 primary trace was incomplete or unverified.")
    return plan, sha256(raw).hexdigest(), phase5_plan, baseline


def request_at(case, config, mode, depth):
    return RetrievalRequest.model_validate(request_for(case, config).model_dump() | {"mode": mode, "top_k": depth})


def replay(case, config, request, bm25, rows, start, *, sql_ms=0.0):
    result = bm25.result(request, rows, {
        "query_embedding_ms": 0.0, "database_search_ms": sql_ms, "end_to_end_ms": 0.0,
    })
    result.timings.end_to_end_ms = (perf_counter() - start) * 1000
    return measure(case, request.mode, request.top_k, config, RecordedRetriever(result))


def measure_bm25(case, config, depth, bm25):
    request = request_at(case, config, "lexical", depth)
    start = perf_counter()
    try:
        ranked = bm25.search(request)
    except RETRIEVAL_ERRORS as exc:
        return {"id": case.id, "evidence": None, "error": {"stage": "retrieval", "code": type(exc).__name__},
                "failed_retrieval_ms": (perf_counter() - start) * 1000}
    candidates = dict(ranked.ranking[:depth])
    row = replay(case, config, request, bm25, [bm25.rows[key] for key in candidates], start, sql_ms=ranked.sql_ms)
    return row | {"bm25_scores": candidates, "lexemes": ranked.terms, "eligible_count": ranked.eligible_count,
                  "matching_count": len(ranked.ranking), "offline_scoring_ms": ranked.rank_ms}


def replay_hybrid(case, config, depth, bm25, dense_row, lexical_row):
    start = perf_counter()
    if failures := {arm: row["error"] for arm, row in (("dense", dense_row), ("bm25", lexical_row)) if row["error"]}:
        return {"id": case.id, "evidence": None, "error": {"stage": "retrieval", "code": "arm_unavailable"},
                "failed_retrieval_ms": (perf_counter() - start) * 1000, "failed_arms": failures}
    request = request_at(case, config, "hybrid", depth)
    dense = unique_ranks(dense_row["ranked"])
    lexical = unique_ranks(lexical_row["ranked"])
    ranked = []
    for hit in fuse(dense, lexical, FUSION)[:depth]:
        ranked.append(bm25.rows[hit.row["chunk_id"]] | {
            "distance": hit.dense.row["cosine_distance"] if hit.dense else None,
            "rrf": {
                "dense_rank": hit.dense.rank if hit.dense else None,
                "lexical_rank": hit.lexical.rank if hit.lexical else None,
                "dense_contribution": float(hit.dense_contribution),
                "lexical_contribution": float(hit.lexical_contribution), "score": float(hit.score),
            },
        })
    row = replay(case, config, request, bm25, ranked, start)
    return row | {"candidate_ids": {"dense": list(dense), "bm25": list(lexical)}}


def stage_status(union, top5, top10, admitted):
    if any(value is None for value in (union, top5, top10, admitted)):
        return "unmeasured"
    if admitted:
        return "admitted"
    if top5:
        return "context_admission"
    if not union:
        return "candidate_generation"
    return "fusion_below_5" if top10 else "fusion_below_10"


def candidate_coverage(case, rows, chunks):
    pools = {mode: None if rows[mode]["error"] else [chunks[hit["chunk_id"]] for hit in rows[mode]["ranked"]]
             for mode in ("dense", "lexical", "bm25")}
    candidate_sets = {name: pools[mode] for name, mode in (
        ("dense_20", "dense"), ("ts_rank_20", "lexical"), ("bm25_20", "bm25"),
    )}
    for name, arm in (("ts_rank", "lexical"), ("bm25", "bm25")):
        d, l = pools["dense"], pools[arm]
        candidate_sets[name + "_union"] = None if d is None or l is None else d + l
    result = {}
    for match in MATCHES:
        hits = {name: None if group is None else covered_units(group, case.evidence, match)
                for name, group in candidate_sets.items()}
        for mode in RUN_MODES:
            record = rows[mode]["evidence"]
            hits[mode + "_context"] = None if record is None else set(record[match]["admitted"])
            if mode in ("hybrid", "hybrid_bm25"):
                for k in (5, 10):
                    hits[f"{mode}_at_{k}"] = None if record is None else set(record[match]["at_k"][str(k)]["units"])
        result[match] = {}
        for unit in case.evidence:
            row = {name: None if values is None else unit.id in values for name, values in hits.items()}
            for arm, mode in (("ts_rank", "hybrid"), ("bm25", "hybrid_bm25")):
                row[arm + "_first_loss"] = stage_status(row[arm + "_union"], row[mode + "_at_5"],
                                                        row[mode + "_at_10"], row[mode + "_context"])
            result[match][unit.id] = row
    return result


def summarize_coverage(coverage):
    comparisons = (("ts_rank_20", "bm25_20"), ("ts_rank_union", "bm25_union"),
                   ("hybrid_at_5", "hybrid_bm25_at_5"), ("hybrid_at_10", "hybrid_bm25_at_10"),
                   ("lexical_context", "bm25_context"), ("hybrid_context", "hybrid_bm25_context"))
    summary = {}
    for match in MATCHES:
        units = [(key, unit, row) for key, record in coverage.items() for unit, row in record[match].items()]
        stages = {}
        for field in units[0][2]:
            if field.endswith("_first_loss"):
                continue
            values = [row[field] for _, _, row in units]
            stages[field] = {"present": values.count(True), "expected": len(values), "unknown": values.count(None),
                             "measured": len(values) - values.count(None)}
        paired = {}
        for left, right in comparisons:
            measured = [(key, unit, row[left], row[right]) for key, unit, row in units
                        if row[left] is not None and row[right] is not None]
            gained = [[key, unit] for key, unit, a, b in measured if not a and b]
            lost = [[key, unit] for key, unit, a, b in measured if a and not b]
            paired[f"{right}_vs_{left}"] = {
                "expected": len(units), "jointly_measured": len(measured),
                "gained": gained, "lost": lost, "net_units": len(gained) - len(lost),
            }
        summary[match] = {"stages": stages, "paired": paired}
    return summary


def control_differences(rows, baseline):
    differences = {}
    for mode in MODES:
        for case_id, row in rows[mode].items():
            prior = baseline[mode][case_id]
            if row["error"] or prior["error"]:
                differences.setdefault(mode, {})[case_id] = ["retrieval_error"]
                continue
            pairs = {
                "ranked_ids": tuple([hit["chunk_id"] for hit in item["ranked"]] for item in (row, prior)),
                "admitted_ids": tuple({key: hit["chunk_id"] for key, hit in item["admitted"].items()}
                                      for item in (row, prior)),
                **{key: (row[key], prior[key]) for key in
                   ("candidate_ids", "evidence", "excluded", "estimated_input_units")},
            }
            if changed := [name for name, (left, right) in pairs.items() if left != right]:
                differences.setdefault(mode, {})[case_id] = changed
    return differences


def diagnose(case, config, code, bm25, chunks):
    probes = {}
    for name, query in (("full_query", case.query), ("code_only", code)):
        request = request_at(case, config, "lexical", 20).model_copy(update={"query": query})
        details = bm25.search(request)
        with retrieval_connection(bm25.connection_factory) as db, db.transaction():
            db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            require_active(db, bm25.configuration_id, bm25.snapshot["snapshot_id"])
            ranked = db.execute(LEXICAL_SQL, bm25.scope_params(case.filters) | {
                "query": query, "top_k": bm25.index.n, "weights": list(LEXICAL_CONFIG.weights_d_c_b_a),
                "normalization": LEXICAL_CONFIG.normalization,
            }).fetchall()
        ranks = {
            "ts_rank": {row["chunk_id"]: (i, row["lexical_score"]) for i, row in enumerate(ranked, 1)},
            "bm25": {key: (i, score) for i, (key, score) in enumerate(details.ranking, 1)},
        }
        if ranks["ts_rank"].keys() != ranks["bm25"].keys():
            raise ValueError(f"BM25 and ts_rank OR matching disagree for {case.id}, {name}.")
        probes[name] = query, details.terms, ranks
    candidates = set(probes["code_only"][2]["bm25"])
    candidates.update(key for key, chunk in chunks.items() if covered_units([chunk], case.evidence, "strict"))
    for _, _, ranks in probes.values():
        candidates.update(key for arm in ranks.values() for key in list(arm)[:5])
    return {
        "id": case.id, "filters": case.filters.model_dump(exclude_none=True),
        "probes": {name: {
            "query": query, "lexemes": {term: bm25.index.term_statistics(term) for term in terms},
            "matching_chunks": len(ranks["bm25"]), "chunks": {
                key: {"document_id": chunks[key].document.document_id, "pages": chunks[key].pages,
                      "expected_units": sorted(covered_units([chunks[key]], case.evidence, "strict")),
                      "ts_rank": ranks["ts_rank"].get(key), "bm25": ranks["bm25"].get(key),
                      "bm25_details": bm25.index.explain(key, terms)}
                for key in sorted(candidates)
            },
        } for name, (query, terms, ranks) in probes.items()},
    }


def run(args):
    target, diagnostics_path = output_path(args.output), output_path(args.diagnostics)
    if target == diagnostics_path:
        raise ValueError("Use distinct outputs for results and diagnostics.")
    plan, digest, phase5_plan, baseline = load_inputs(args.phase5)
    config, config_hash = load_config(BASELINE)
    manifest, cases = read_development()
    case_map = {case.id: case for case in cases}
    if (not is_reference_cohort(manifest, "development", set(case_map), set(case_map))
            or manifest.model_dump() != baseline["identity"]["dataset"]
            or any(set(baseline["rows"][mode]) != set(case_map) for mode in MODES)):
        raise ValueError("Phase 5.1 requires the exact original development cohort.")
    corpus = load_frozen_corpus()
    validate_sources(manifest, cases, corpus, (LOCAL_OUTPUT / "cleaned_pages.jsonl").read_bytes())
    model = EmbeddingService()
    config.verify_runtime(corpus.snapshot_id, model.configuration_id)
    started = datetime.now(timezone.utc).isoformat()
    start = perf_counter()
    bm25 = SnapshotBM25.load(corpus, config.strategy, model.configuration_id, plan.bm25)
    setup_ms = (perf_counter() - start) * 1000
    with retrieval_connection() as db:
        database = db.execute("SELECT current_setting('server_version') AS postgres, "
                              "(SELECT extversion FROM pg_extension WHERE extname = 'vector') AS pgvector").fetchone()
    depth = phase5_plan.candidate_depth
    reference = pinned_retriever(RetrievalService(model, hybrid_config=FUSION), config)
    chunks = {chunk.chunk_id: chunk for chunk in corpus.chunks if chunk.strategy == config.strategy}
    rows = {mode: {} for mode in RUN_MODES}
    coverage = {}
    timing_scopes = dict.fromkeys(MODES, "live_service_end_to_end") | {
        "bm25": "warm_experiment_request_including_sql_and_python_ranking",
        "hybrid_bm25": "offline_rrf_replay_and_result_construction_only",
    }
    identity = {
        "started_utc": started, "schema_version": 1, "experiment": plan.name, "split": "development",
        "dataset": manifest.model_dump(), "snapshot_id": corpus.snapshot_id, "strategy": config.strategy,
        "plan_sha256": digest, "phase5_plan_sha256": plan.phase5_plan_sha256,
        "phase5_primary_sha256": plan.phase5_primary_sha256, "baseline_configuration_sha256": config_hash,
        "sources": {name: sha256((ROOT / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
                    for name in ("scripts/evaluate_bm25.py", "scripts/evaluation/bm25.py")},
        "embedding_configuration_id": model.configuration_id, "database": database, "model_runtime": model.runtime,
        "candidate_depth": depth, "production_top_k": config.production_top_k, "rank_depth": config.rank_pool_k,
        "warmup_case_indices": phase5_plan.warmup_case_indices, "context_budget": config.context_budget,
        "bm25": plan.bm25.model_dump(), "ts_rank": LEXICAL_CONFIG.model_dump(mode="json"), "fusion": FUSION.model_dump(),
    }
    payload = {"identity": identity, "index": bm25.audit() | {"build_verify_ms": setup_ms},
               "timing_scopes": timing_scopes, "rows": rows, "coverage": coverage, "verified": False}
    save(target, payload)
    live_modes = (*MODES, "bm25")
    work = {mode: lambda case, mode=mode: measure(case, mode, depth, config, reference) for mode in MODES}
    work["bm25"] = lambda case: measure_bm25(case, config, depth, bm25)
    for index in phase5_plan.warmup_case_indices:
        case = cases[index]
        warm = {mode: work[mode](case) for mode in live_modes}
        warm["hybrid_bm25"] = replay_hybrid(case, config, depth, bm25, warm["dense"], warm["bm25"])
        for mode, row in warm.items():
            if row["error"]:
                payload.setdefault("warmup_failures", []).append({"id": case.id, "mode": mode} | row["error"])
    for i, case in enumerate(cases):
        offset = i % len(live_modes)
        current = {mode: work[mode](case) for mode in live_modes[offset:] + live_modes[:offset]}
        current["hybrid_bm25"] = replay_hybrid(case, config, depth, bm25, current["dense"], current["bm25"])
        for mode, row in current.items():
            rows[mode][case.id] = row
        coverage[case.id] = candidate_coverage(case, current, chunks)
        save(target, payload)
        print(f"Phase 5.1 {case.id} ({i + 1}/{len(cases)})", flush=True)
    payload["control_differences"] = control_differences(rows, baseline["rows"])
    payload["summary"] = {mode: summarize(values.values(), case_map, config.rank_pool_k)
                          for mode, values in rows.items()}
    payload["summary"]["bm25"]["offline_scoring_latency"] = latency(
        row["offline_scoring_ms"] for row in rows["bm25"].values() if not row["error"])
    payload["paired"] = {f"{b}_vs_{a}": compare_modes(rows[a], rows[b], case_map, config.rank_pool_k)
                         for a, b in PAIRS}
    payload["coverage_summary"] = summarize_coverage(coverage)
    # Persist the measured comparison even if a supplementary diagnostic cannot run.
    save(target, payload)
    probes = {key: diagnose(case_map[key], config, code, bm25, chunks) for key, code in plan.identifier_probes.items()}
    payload["verified"] = not payload["control_differences"]
    save(target, payload)
    save(diagnostics_path, {"identity": identity, "comparison_sha256": sha256(target.read_bytes()).hexdigest(),
                            "index": payload["index"], "cases": probes})
    print(f"Saved {target} and {diagnostics_path}")
    return 0 if payload["verified"] else 1


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--phase5", type=Path, default=LOCAL_OUTPUT / "phase5-primary.json")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--diagnostics", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        return run(args)
    except ValidationError:
        parser.exit(2, "Phase 5.1 configuration is invalid.\n")
    except RETRIEVAL_ERRORS + (CorpusError, OSError, ValueError, KeyError) as exc:
        parser.exit(2, f"Phase 5.1 failed: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
