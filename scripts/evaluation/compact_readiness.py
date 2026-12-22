"""Compare the receipt-bound D/E requests with Phase 7C.2 grouped excerpts offline."""

from argparse import ArgumentParser
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path

from apps.api.app.answering.context import DEFAULT_BUDGET
from apps.api.app.answering.coverage import assess_coverage
from apps.api.app.public_metadata import SOURCE_FIELDS
from scripts.audit_reliable_answer import SavedContexts
from scripts.evaluate import LOCAL_OUTPUT, output_path, save
from scripts.evaluate_reranking import verified_trace
from scripts.evaluation.compact_answer import VERSION, distinct_excerpts, run_compact
from scripts.evaluation.context_budget import load_tokenizer
from scripts.evaluation.dataset import read_development
from scripts.evaluation.hosted_readiness import (
    AUDIT, CaptureRequest, RequestCaptured, capture_historical_fixed, completion_probe, fixed_case, measures, run_fixed,
    schema_profile, selectable_evidence, verify_historical_receipts, wire,
)
from scripts.evaluation.metrics import covered_units
from scripts.evaluation.run import BASELINE, load_config

COMPARISON = LOCAL_OUTPUT / "phase7c2-request-comparison.json"
PHASE7C1_SHA256 = "f49de19366ef7601609aaea3c2422ab4c27a5622aca2cdfc427c10f9ff6e2dc1"
COMPACT_ARM = "F"
ENGINES = {"D": "original", "E": "extractive", COMPACT_ARM: VERSION}


def checked_prior():
    return verified_trace(AUDIT, PHASE7C1_SHA256)


def comparison_case(saved, arm, case_id):
    if arm == COMPACT_ARM:
        return replace(fixed_case(saved, "D", case_id), engine=VERSION)
    return fixed_case(saved, arm, case_id)


def run_comparison_case(fixed, sources, generator, settings):
    if fixed.engine == VERSION:
        return run_compact(fixed.request, fixed.retrieval, fixed.admitted, sources, generator)
    return run_fixed(fixed, sources, generator, settings)


def capture_historical_comparison(fixed, sources, settings):
    """Reconstitute the historical grouped metadata only after offline capture."""
    if fixed.engine != VERSION:
        return capture_historical_fixed(fixed, sources, settings)
    try:
        return run_comparison_case(fixed, sources, CaptureRequest(), settings)
    except RequestCaptured as captured:
        message = captured.body["messages"][1]
        user = json.loads(message["content"])
        docs = {item.document.document_id: item.document for item in fixed.admitted.values()}
        for group in user["sources"]:
            group["scope"] = docs[group["scope"]["document_id"]].model_dump(
                mode="json", include=SOURCE_FIELDS | {"metadata_verification_status"}, exclude_none=True,
            )
        question = user.pop("question", None)
        user.pop("qualifications", None)
        coverage = assess_coverage(fixed.request, fixed.retrieval, fixed.admitted)
        if coverage.qualifications:
            user["qualifications"] = [entry.detail for entry in coverage.qualifications]
        if question is not None:
            user["question"] = question
        message["content"] = json.dumps(user, ensure_ascii=False, separators=(",", ":"))
        raise


def capture(saved, fixed, encoding, settings):
    try:
        outcome = capture_historical_comparison(fixed, saved.sources, settings)
    except RequestCaptured as captured:
        body = captured.body
        sizes = measures(body, fixed.request.query, encoding)
        return {"disposition": "eligible" if sizes["reserved_total"] <= DEFAULT_BUDGET else "over_budget",
                "sizes": sizes, "wire_sha256": sha256(wire(body)).hexdigest(), "payload": body,
                "schema_profile": schema_profile(body["response_format"]["json_schema"]["schema"])}
    return {"disposition": "local_no_call", "local_status": outcome.status, "local_answer": outcome.answer,
            "local_decision_code": getattr(outcome, "decision_code", "original_coverage_guard")}


def visible_completion(engine, excerpts, encoding, reserve):
    def count(body):
        return len(encoding.encode_ordinary(wire(body).decode("utf-8")))

    if engine == "extractive":
        return completion_probe(excerpts, encoding, reserve)
    if engine == "original":
        sample = max((count({"status": "answered", "answer": f"{e.quote} [{e.evidence_id}]",
                             "citation_ids": [e.evidence_id]}) for e in excerpts.values()), default=None)
        return {"largest_single_visible_claim_response_tokens": sample, "reasoning_tokens_calibrated": False}

    def result(selections):
        return {"disposition": "respond", "selections": selections, "missing_parts": []}

    choices = [{"part_id": "P1", "excerpt_id": int(e.excerpt_id[1:])} for e in excerpts.values()]
    choices = sorted(choices, key=lambda choice: count(result([choice])), reverse=True)[:24]
    return {"largest_single_visible_claim_response_tokens": count(result(choices[:1])) if choices else None,
            "up_to_24_largest_visible_claim_response_tokens": count(result(choices)) if choices else None,
            "reasoning_tokens_calibrated": False}


def trace_boundaries(case, excerpts, evidence):
    """Explain the same strict and collective metric losses with exact frozen offsets."""
    strict = set(evidence["strict"]["lost_at_excerpt_boundary"])
    collective = set(evidence["collective"]["lost_at_excerpt_boundary"])
    findings = []
    for unit in case.evidence:
        if unit.id not in strict | collective:
            continue
        options = []
        for option in unit.alternatives:
            anchors = []
            for anchor in option:
                hits = [item for item in excerpts.values()
                        if (item.document_id, item.page, item.segment) == (anchor.document_id, anchor.page, anchor.segment)
                        and item.start < anchor.end and anchor.start < item.end]
                cursor, gaps = anchor.start, []
                for item in sorted(hits, key=lambda e: e.start):
                    if item.start > cursor:
                        gaps.append((cursor, item.start))
                    cursor = max(cursor, min(anchor.end, item.end))
                if cursor < anchor.end:
                    gaps.append((cursor, anchor.end))
                anchors.append({"document_id": anchor.document_id, "page": anchor.page, "segment": anchor.segment,
                                "start": anchor.start, "end": anchor.end,
                                "excerpts": [{k: getattr(e, k) for k in ("excerpt_id", "evidence_id", "start", "end")}
                                             for e in hits],
                                "gaps": [{"start": a, "end": b,
                                          "text": anchor.anchor[a - anchor.start:b - anchor.start]} for a, b in gaps]})
            options.append(anchors)
        findings.append({"unit_id": unit.id, "strict_loss": unit.id in strict,
                         "collective_loss": unit.id in collective, "alternatives": options})
    return findings


def accounting_counterfactual(prior):
    results = {}
    for key, row in prior["rows"].items():
        if row["arm"] != "C" or row["disposition"] != "over_budget":
            continue
        sizes = row["sizes"]
        results[key] = {"wire_sha256": row["wire_sha256"], "admitted_chunk_ids": row["admitted_chunk_ids"],
                        "gated_reserved_total": sizes["reserved_total"],
                        "messages_schema_only_total": sizes["prompt_estimate_messages_schema"] + sizes["completion_reserve"],
                        "without_duplicate_question_allowance_total": sizes["reserved_total"] - sizes["question_reserve"],
                        "authorized_for_pilot": False}
    return results


def build_comparison(saved, encoding, config):
    count = verify_historical_receipts(saved)
    prior = checked_prior()
    _, cases = read_development()
    settings = config.generation_settings
    rows, evidence_inputs = {}, []
    for case in cases:
        for arm, engine in ENGINES.items():
            fixed = comparison_case(saved, arm, case.id)
            if fixed.request.query != case.query or fixed.request.filters != case.filters:
                raise ValueError("Recorded question or filters differ from the pinned development case.")
            key = f"{arm}/{case.id}"
            admitted_ids = [e.chunk_id for e in fixed.admitted.values()]
            ranked_ids = [e.chunk_id for e in fixed.retrieval.results]
            row = capture(saved, fixed, encoding, settings)
            reference = prior["rows"][key if arm != COMPACT_ARM else f"D/{case.id}"]
            if (reference["admitted_chunk_ids"] != admitted_ids
                    or (arm != COMPACT_ARM and any(row[field] != reference[field] for field in row))):
                raise ValueError(f"Phase 7C.1 replay differs: {key}")
            rows[key] = row | {"arm": arm, "engine": engine, "case_id": case.id, "question": fixed.request.query,
                               "scope_filters": fixed.request.filters.model_dump(exclude_none=True),
                               "ranked_chunk_ids": ranked_ids, "admitted_chunk_ids": admitted_ids,
                               "completion_reserve": settings.max_completion_tokens}
            evidence_inputs.append((key, fixed, case))

    # Expected labels enter here only, after every provider body and guard are resolved.
    for key, fixed, case in evidence_inputs:
        excerpts = saved.sources.excerpts(fixed.request, fixed.retrieval, fixed.admitted)
        arm = rows[key]["arm"]
        if arm == COMPACT_ARM:
            excerpts = distinct_excerpts(excerpts)
        row = rows[key]
        row["expected_evidence_unit_count"] = len(case.evidence)
        row["completion_probe"] = visible_completion(fixed.engine, excerpts, encoding, settings.max_completion_tokens)
        if arm == "D":
            row["source_evidence"] = {mode: sorted(covered_units(list(fixed.admitted.values()), case.evidence, mode))
                                      for mode in ("strict", "collective")}
        else:
            evidence = selectable_evidence(fixed, excerpts, case)
            row["selectable_evidence"] = evidence
            row["strict_collective_boundary_diagnostics"] = trace_boundaries(case, excerpts, evidence)
            if arm == "E" and evidence != prior["rows"][key]["selectable_evidence"]:
                raise ValueError(f"Historical excerpt diagnostics differ: {key}")
    return {"identity": prior["identity"] | {"phase7c1_audit_sha256": PHASE7C1_SHA256,
                                            "phase4_to_6_receipts_verified": count,
                                            "corpus_snapshot_id": saved.corpus.snapshot_id},
            "application_budget": DEFAULT_BUDGET, "arm_definitions": ENGINES, "rows": rows,
            "arm_c_counterfactual": accounting_counterfactual(prior), "hosted_calls": 0,
            "semantic_judgment_status": "unsubmitted"}


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=COMPARISON)
    args = parser.parse_args(argv)
    try:
        target = output_path(args.output)
        config, _ = load_config(BASELINE)
        encoding = load_tokenizer(LOCAL_OUTPUT / "phase3-budget-review/tokenizer-cache")
        comparison = build_comparison(SavedContexts(), encoding, config)
        save(target, comparison)
        print(f"Compared {len(comparison['rows'])} case-arm rows offline in {target}.")
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
