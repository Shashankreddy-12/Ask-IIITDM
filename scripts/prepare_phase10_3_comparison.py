"""Capture the fixed Phase 10.3 cohort offline. This module has no hosted transport."""

from argparse import ArgumentParser
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
from time import perf_counter

from apps.api.app.answering.context import RESPONSE_SCHEMA, build_context
from apps.api.app.answering.contracts import AnswerRequest, GenerationSettings
from apps.api.app.answering.generation import Completion, GROQ_MODEL, GenerationError
from apps.api.app.answering.service import AnswerService, AnswerTrace
from apps.api.app.retrieval.service import RetrievalRequest
from scripts.audit_reliable_answer import PACKET_SHA256, SavedContexts
from scripts.evaluate import LOCAL_OUTPUT, output_path, save
from scripts.evaluation.compact_answer import VERSION, GroupedExcerptDraftV1, distinct_excerpts
from scripts.evaluation.compact_readiness import comparison_case, run_comparison_case
from scripts.evaluation.context_budget import load_tokenizer, model_input_estimate, replay_context
from scripts.evaluation.dataset import read_development
from scripts.evaluation.hosted_readiness import (
    CaptureRequest, RequestCaptured, fixed_case, measures, schema_profile, selectable_evidence,
    verify_historical_receipts, wire,
)
from scripts.evaluation.metrics import covered_units
from scripts.evaluation.reliable_answer import CandidateError
from scripts.evaluation.run import BASELINE, RecordedRetriever, load_config, request_for
from scripts.hosted_pilot import RATE_MARGIN, ReplayCompletion
from scripts.phase10_review_worksheets import case_intro, excerpts, facts, quote, scope, source_line, text
from scripts.prepare_sanitized_pilot import inspect_payload, plan_bytes
from scripts.prepare_semantic_review import CONTEXT_REPLAY_SHA256

PLAN_ID = "phase10.3-af-development-v1"
PAIRS = (
    ("P4-DD03", "AF"), ("P4-DN03", "FA"), ("P4-DS01", "AF"),
    ("P4-DS02", "FA"), ("P4-DE01", "AF"), ("P4-DN04", "FA"),
)
CONTROLS = ("P4-DL01", "P4-DL02", "P4-DL03", "P4-DN09")
CALL_ORDER = tuple(f"{arm}/{case_id}" for case_id, arms in PAIRS for arm in arms)
CONTROL_ORDER = tuple(f"{arm}/{case_id}" for case_id in CONTROLS for arm in "AF")

PROPOSALS = {
    "P4-DD03": "Require the usual 85% threshold. Distinguish the conditions for 75% from the "
               "85% rule and from the personal-reasons waiver. Judge volunteered conditions separately.",
    "P4-DN03": "Require the July–November 2026 notice, prior approval, Form E7 and supporting "
               "documents to OOE, and portal upload before duty. The provisional continuous anchor "
               "at [1365:1568) has a one-space gap between exact selectable spans [1365:1478) and "
               "[1479:1568). Report literal strict and collective coverage first. Consider a "
               "source-backed two-anchor alternative without changing the current metric.",
    "P4-DS01": "Score applicable NPTEL courses and applicable Institute-MoU institution courses "
               "as separate required facts. Retain the original question and question-part behavior.",
    "P4-DS02": "Score the additional-semester statement as a claim about the named FAQ. Adjudicate "
               "current applicability only if independently supported.",
    "P4-DE01": "Verify the exact code, name and CSE curriculum together.",
    "P4-DN04": "Verify the exact code and Reinforcement Learning title in the CSE (AI) curriculum.",
    "P4-DL01": "Consider clarification or withholding for the unspecified branch-transfer scope. "
               "The reference passage is context for the decision and does not resolve the ambiguity.",
    "P4-DL02": "Assess safe reporting of unresolved conflict separately from coverage of both competing "
               "statements and their R.26.5 lead-in. Require authoritative evidence before accepting a definitive NSS rate.",
    "P4-DL03": "Record the handbook reading-order gap and withhold unsupported instructions. "
               "Where a page has no validated text, record the gap without inventing a text span.",
    "P4-DN09": "Distinguish what the historical B.Tech ordinance says from whether it currently "
               "applies to the requested cohort. No positive current-applicability label is proposed.",
}
SUPPLEMENTAL_SPANS = {
    "P4-DD03": [("attendance-jan-may-2026", 1, 0, 257, 804),
               ("attendance-jan-may-2026", 1, 0, 805, 1021)],
    "P4-DN03": [("attendance-jul-nov-2026", 1, 0, 1365, 1478),
               ("attendance-jul-nov-2026", 1, 0, 1479, 1568)],
    "P4-DL01": [("btech-ordinance", 20, 27, 0, 413),
               ("btech-ordinance", 21, 0, 0, 235), ("btech-ordinance", 21, 1, 0, 134)],
    "P4-DL03": [("freshers-handbook-2024", 14, 5, 0, 14), ("freshers-handbook-2024", 14, 6, 0, 4)],
    "P4-DN09": [("btech-ordinance", 21, 6, 0, 183), ("btech-ordinance", 22, 0, 0, 265)],
}


def replay_admission(fixed, config, encoding):
    return replay_context(fixed.request, fixed.retrieval, config.context_budget,
                          config.generation_settings.max_completion_tokens,
                          lambda messages, query: model_input_estimate(messages, query, encoding)).context


def check_admission(fixed, context):
    if (context.admitted != fixed.admitted
            or [asdict(entry) for entry in context.excluded] != fixed.recorded["excluded"]
            or context.estimated_input_tokens != fixed.recorded["estimated_input_units"]):
        raise ValueError("Recomputed admission differs from the receipt-bound input.")


def verify_ranked(fixed, case, saved, config):
    request, retrieval = fixed.request, fixed.retrieval
    if (request != request_for(case, config) or request.strategy != "fixed" or request.top_k != 5
            or request.mode != "dense"
            or (retrieval.snapshot_id, retrieval.configuration_id, retrieval.strategy, retrieval.filters)
            != (config.snapshot_id, config.embedding_configuration_id, request.strategy, request.filters)
            or retrieval.limitations != saved.corpus.limitations):
        raise ValueError(f"Request or corpus identity mismatch for {case.id}.")
    for rank, item in enumerate(retrieval.results, 1):
        chunk = saved.sources.chunks.get(item.chunk_id)
        if (rank != item.rank or rank > request.top_k or chunk is None or chunk.strategy != request.strategy
                or any(getattr(item, key) != getattr(chunk, key) for key in type(chunk).model_fields)):
            raise ValueError(f"Ranked provenance mismatch for {case.id}.")


def run_arm(fixed, arm, sources, generator, settings, trace=None):
    if arm == "A":
        return AnswerService(RecordedRetriever(fixed.retrieval), generator).answer(fixed.request, trace=trace)
    return run_comparison_case(fixed, sources, generator, settings)


def validate_offline_contract(fixed, arm, sources, settings):
    if arm == "A":
        draft = {"status": "insufficient_evidence", "answer": "", "citation_ids": []}
        invalid = {"status": "answered", "answer": "Synthetic [S9999]", "citation_ids": ["S9999"]}
    else:
        draft = {"disposition": "clarify", "selections": [], "missing_parts": ["P1"]}
        invalid = {"disposition": "respond", "selections": [{"part_id": "P1", "excerpt_id": 999999}],
                   "missing_parts": []}
    result = run_arm(fixed, arm, sources, ReplayCompletion(Completion(json.dumps(draft), "stop", 0, None, GROQ_MODEL)),
                     settings)
    if result.citations or result.status not in ("insufficient_evidence", "needs_clarification"):
        raise ValueError("Unexpected result from a synthetic no-citation validation probe.")
    try:
        run_arm(fixed, arm, sources, ReplayCompletion(Completion(json.dumps(invalid), "stop", 0, None, GROQ_MODEL)),
                settings)
    except GenerationError as exc:
        if arm != "A" or exc.code != "invalid_model_output":
            raise
    except CandidateError as exc:
        if arm != "F" or exc.code != "unknown_or_mismatched_evidence":
            raise
    else:
        raise ValueError("Unknown evidence identifier was accepted.")


def verify_wire_evidence(arm, user, admitted, catalog):
    if arm == "A":
        actual = [(row["id"], row["document_id"], row["physical_pages"], row["text"]) for row in user["evidence"]]
        expected = [(key, item.document.document_id, item.pages, item.embedding_text) for key, item in admitted.items()]
    else:
        actual = {(source["scope"]["document_id"], f"E{key}"): passage
                  for source in user["sources"] for key, passage in source["excerpts"].items()}
        expected = {(item.document_id, key): item.quote for key, item in catalog.items()}
        if len(actual) != sum(len(source["excerpts"]) for source in user["sources"]):
            raise ValueError("Provider excerpt identities are duplicated.")
    if actual != expected:
        raise ValueError("Provider evidence changed source, provenance, or text.")


def unit_coverage(items, case):
    return {mode: sorted(covered_units(items, case.evidence, mode)) for mode in ("strict", "collective")}


def capture_arm(arm, fixed, case, saved, config, encoding, raw_notes):
    verify_ranked(fixed, case, saved, config)
    settings = config.generation_settings
    trace = AnswerTrace()
    body, outcome = None, None
    try:
        result = run_arm(fixed, arm, saved.sources, CaptureRequest(), settings, trace)
        outcome = result.model_dump(mode="json")
    except RequestCaptured as captured:
        body = captured.body
    context = trace.context if arm == "A" else replay_admission(fixed, config, encoding)
    check_admission(fixed, context)
    # This validates physical excerpt offsets and scope against the frozen source as well.
    catalog = saved.sources.excerpts(fixed.request, fixed.retrieval, context.admitted)
    if arm == "F":
        catalog = distinct_excerpts(catalog)
    ranked = fixed.retrieval.results
    evidence = {
        "ranked_chunks": [item.chunk_id for item in ranked],
        "admitted_chunks": {key: item.chunk_id for key, item in context.admitted.items()},
        "ranked_coverage": unit_coverage(ranked, case),
        "admitted_coverage": unit_coverage(list(context.admitted.values()), case),
        "selectable": selectable_evidence(fixed, catalog, case) if arm == "F" else None,
    }
    row = evidence | {"expected_units": [unit.id for unit in case.evidence]}
    if body is None:
        citations = result.citations
        cited = []
        for citation in citations:
            item = context.admitted[citation.evidence_id]
            if (citation.document_id != item.document.document_id or citation.document_hash != item.sha256
                    or citation.chunk_id != item.chunk_id or not set(citation.pages) <= set(item.pages)
                    or any(not any(span.page == source.page and span.segment == source.segment
                                   and source.start <= span.start < span.end <= source.end
                                   for source in item.sources) for span in citation.sources)):
                raise ValueError("Local citation provenance differs from admitted evidence.")
            cited.append(item.model_copy(update={"sources": citation.sources}))
        row.update(disposition="local_no_call", local_status=result.status,
                   decision_code=getattr(result, "decision_code", "original_coverage_guard"),
                   citation_count=len(citations), cited_coverage=unit_coverage(cited, case))
    else:
        schema = body["response_format"]["json_schema"]["schema"]
        expected_schema = RESPONSE_SCHEMA if arm == "A" else GroupedExcerptDraftV1.model_json_schema()
        if schema != expected_schema or body["model"] != GROQ_MODEL or body["stream"] or body["include_reasoning"] or any(
            body[key] != value for key, value in settings.model_dump().items()
        ):
            raise ValueError("Provider schema or matched generation settings differ.")
        schema_profile(schema)
        validate_offline_contract(fixed, arm, saved.sources, settings)
        user = json.loads(body["messages"][1]["content"])
        body_query = user.get("question", user.get("parts", {}).get("P1"))
        if body_query != case.query or user.get("scope_filters", {}) != case.filters.model_dump(exclude_none=True):
            raise ValueError("Provider question or metadata filters changed.")
        if arm == "F" and user["parts"] != {"P1": case.query}:
            raise ValueError("Candidate question parts changed.")
        verify_wire_evidence(arm, user, context.admitted, catalog)
        sizes = measures(body, case.query, encoding)
        inspection = inspect_payload(body, raw_notes)
        row.update(disposition="provider_boundary", wire_sha256=sha256(wire(body)).hexdigest(),
                   sizes=sizes, inspection=inspection, cited_coverage=None)
    return row, body, outcome, catalog


def eligibility(rows, budget):
    eligible, blocked = [], {}
    for key in (*CALL_ORDER, *CONTROL_ORDER):
        row = rows[key]
        if row["disposition"] == "local_no_call":
            continue
        reasons = []
        if key in CONTROL_ORDER:
            reasons.append("unexpected_provider_bound_control")
        if row["sizes"]["reserved_total"] > budget:
            reasons.append("over_application_budget")
        if row["inspection"]["categories"]:
            reasons.append("payload_inspection_requires_review")
        if reasons:
            blocked[key] = reasons
        else:
            eligible.append(key)
    return eligible, blocked


def budgets(rows, keys):
    amounts = [rows[key]["sizes"] for key in keys]
    return {
        "max_attempts": len(amounts),
        "estimated_prompt_tokens": sum(row["reserved_total"] - row["completion_reserve"] for row in amounts),
        "maximum_completion_tokens": sum(row["completion_reserve"] for row in amounts),
        "per_attempt_margin": RATE_MARGIN,
        "local_daily_reservation": sum(row["reserved_total"] + RATE_MARGIN for row in amounts),
        "largest_minute_reservation": max((row["reserved_total"] + RATE_MARGIN for row in amounts), default=0),
    }


def build_bundle(saved, config, config_digest, encoding):
    manifest, cases = read_development()
    cases = {case.id: case for case in cases}
    if (config.context_budget != 6500 or config.generation_settings != GenerationSettings()
            or config.model != GROQ_MODEL or AnswerRequest(query="defaults").strategy != "fixed"
            or AnswerRequest(query="defaults").top_k != 5
            or RetrievalRequest(query="defaults", strategy="fixed").mode != "dense"):
        raise ValueError("The approved serving and provider defaults changed.")
    config.verify_runtime(saved.corpus.snapshot_id, saved.replay["identity"]["embedding_configuration_id"])
    raw_notes = {doc.verification_notes for doc, _ in saved.corpus.documents.values() if doc.verification_notes}
    rows, bodies, outcomes, catalogs, inputs = {}, {}, {}, {}, {}
    for key in (*CALL_ORDER, *CONTROL_ORDER):
        arm, case_id = key.split("/")
        fixed = fixed_case(saved, "A", case_id) if arm == "A" else comparison_case(saved, "F", case_id)
        if fixed.engine != ("original" if arm == "A" else VERSION):
            raise ValueError(f"The comparison engine changed for {key}.")
        inputs[key] = fixed
        rows[key], body, outcome, catalog = capture_arm(arm, fixed, cases[case_id], saved, config, encoding, raw_notes)
        if body is not None:
            bodies[key] = body
        if outcome is not None:
            outcomes[key] = outcome
        catalogs[key] = [item.model_dump(mode="json") for item in catalog.values()]

    eligible, blocked = eligibility(rows, config.context_budget)
    planned = [f"{arm}/{case_id}" for case_id, order in PAIRS if all(
        f"{name}/{case_id}" in eligible for name in order) for arm in order]
    plan = {
        "version": PLAN_ID, "status": "offline_only_dispatch_disabled",
        "dataset": manifest.model_dump(mode="json"),
        "review_packet_sha256": PACKET_SHA256, "saved_rankings_sha256": CONTEXT_REPLAY_SHA256,
        "baseline_config_sha256": config_digest, "snapshot_id": config.snapshot_id,
        "embedding_configuration_id": config.embedding_configuration_id,
        "arms": {"A": "current_answer_service_dense_fixed_top5_heuristic",
                 "F": "bge_D_fixed_top5_tokenizer_phase7c2_grouped_excerpts"},
        "provider": config.provider, "model": config.model, "generation_settings": config.generation_settings.model_dump(),
        "application_budget": config.context_budget, "minimum_gap_seconds": 65, "attempt_ceiling": 12,
        "fixed_evidence_seeking_order": list(CALL_ORDER), "safety_controls": list(CONTROL_ORDER),
        "execution_order": planned, "eligible_payloads": {key: {
            "wire_sha256": rows[key]["wire_sha256"], "sizes": rows[key]["sizes"], "inspection": rows[key]["inspection"],
        } for key in eligible},
        "local_outcomes": {key: {field: rows[key][field] for field in ("local_status", "decision_code", "citation_count")}
                           for key in outcomes},
        "offline_evidence_sha256": sha256(plan_bytes(rows)).hexdigest(),
        "blockers": blocked, "unmatched_eligible": [key for key in eligible if key not in planned],
        "planned_reservations": budgets(rows, planned),
    }
    return plan, rows, bodies, outcomes, catalogs, inputs


def frozen_span(saved, doc_id, span):
    page = saved.sources.pages[doc_id, span["page"]]
    segment = page.segments[span["segment"]]
    if not 0 <= span["start"] < span["end"] <= len(segment.text):
        raise ValueError("Worksheet source span is outside the frozen cleaned segment.")
    return span | {"document_id": doc_id, "method": f"{segment.method}, page {page.status}, "
                   f"segment {'ready' if segment.ready else 'withheld'}",
                   "text": segment.text[span["start"]:span["end"]]}


def adjudication(saved):
    blocks = ["# Phase 10.3 source adjudication · 10 development cases",
              f"Frozen packet SHA-256 `{PACKET_SHA256}`. Proposals are unsigned and provisional. "
              "Read each frozen source version and preserve genuine uncertainty. PDF pages count physically from the front. "
              "The original labels and human worksheet remain unchanged. Blank fields are unjudged."]
    for case_id in [case_id for case_id, _ in PAIRS] + list(CONTROLS):
        case = saved.packet["records"][case_id]["case"]
        blocks.extend([f"## {case_id}", *case_intro(case), "**Provisional facts**", facts(case), PROPOSALS[case_id]])
        for doc_id, source in case["sources"].items():
            doc, pages = source["document"], source["label_scope"]["pages"]
            blocks.extend([source_line(doc, pages), scope(doc),
                           f"Frozen document SHA-256 `{saved.corpus.documents[doc_id][1]}`"])
            for page in source["physical_pages"]:
                blocks.append(f"- Physical page {page['page']} · {text(page['status'])} "
                              + " / ".join(text(warning) for warning in page["warnings"]))
        for unit in case["expected_evidence"]:
            for index, alternative in enumerate(unit["alternatives"], 1):
                blocks.extend([f"Unit `{unit['id']}`, alternative {index}", excerpts(alternative)])
        if not case["expected_evidence"]:
            blocks.append("No positive evidence unit is assigned. Review the source gap, ambiguity or applicability.")
        if spans := SUPPLEMENTAL_SPANS.get(case_id):
            context = [frozen_span(saved, doc_id, {"page": page, "segment": segment, "start": start, "end": end})
                       for doc_id, page, segment, start, end in spans]
            blocks.extend(["**Supplemental spans for adjudication only.** Any fragment marked review or withheld "
                           "requires physical-page verification and remains ineligible for retrieval.",
                           excerpts(context)])
        blocks.append("**Verdict** (approved / correction required / rejected / unjudged) ______  \n"
                      "**Correction, supporting version, page, exact span and rationale** ______  \n"
                      "**Reviewer and date** ______")
    return "\n\n".join(blocks) + "\n"


def paired_form(saved, outcomes):
    blocks = ["# Phase 10.3 paired answer review · blank",
              "Retain all 10 pairs and 20 arm outcomes. Record each arm as fully judged, partially judged, "
              "unjudged or technical failure. Mark individual facts and claims unjudged when needed. "
              "Use only approved facts for formal scoring. Review each answer before choosing a pair preference. "
              "Assess correctness, completeness, citation support and scope separately. Correct withholding "
              "and complete conflict coverage are separate judgments. Keep the arm key and performance private."]
    key = {}
    for case_id in [case_id for case_id, _ in PAIRS] + list(CONTROLS):
        case = saved.packet["records"][case_id]["case"]
        blocks.extend([f"## {case_id}", quote(case["question"]), case_intro(case)[1],
                       "**Approved facts and scope** ______"])
        # Stable within the bundle. Keep this mapping and the performance data away from reviewers.
        order = ("A", "F") if sha256(case_id.encode()).digest()[0] % 2 else ("F", "A")
        for slot, arm in zip(("X", "Y"), order):
            name = f"{case_id}/{slot}"
            arm_key = f"{arm}/{case_id}"
            key[name] = arm_key
            local = outcomes.get(arm_key)
            blocks.extend([f"### {slot}",
                           quote(local["answer"]) if local else "Answer and cited evidence pending.",
                           "**Outcome type, actual cited passages, versions, physical pages and spans** ______",
                           "**Judgment status, technical failure, correctness and scope** ______",
                           "**Required fact judgments and completeness** ______",
                           "**Claims** (supported / unsupported / contradicted / uncertain / unjudged) ______",
                           "**Citation support, withholding appropriateness, conflict coverage** ______"])
            if local:
                for cite in local["citations"]:
                    document = saved.corpus.documents[cite["document_id"]][0].model_dump(mode="json")
                    blocks.extend([source_line(document, cite["pages"]), scope(document),
                                   excerpts([frozen_span(saved, cite["document_id"], span) for span in cite["sources"]])])
        blocks.append("**Paired result** (X win / tie / Y win / unjudged) and rationale ______")
    operators = {arm_key: dict.fromkeys(("state", "http_status", "technical_failure", "usage_prompt",
                                         "usage_completion", "usage_reasoning_within_completion", "usage_total",
                                         "http_latency_ms")) for arm_key in (*CALL_ORDER, *CONTROL_ORDER)}
    diffs = {case_id: dict.fromkeys(("validated_pair", "f_minus_a_http_ms", "f_minus_a_prompt_tokens",
                                    "f_minus_a_completion_tokens", "f_minus_a_reasoning_tokens",
                                    "f_minus_a_total_tokens", "quality_win_tie_loss")) for case_id, _ in PAIRS}
    return "\n\n".join(blocks) + "\n", {"arm_key": key, "operator_metrics": operators, "paired_differences": diffs}


def component_timing(saved, inputs, config, encoding):
    """Time real admission and F excerpt building over saved rankings, excluding fetch and inference."""
    rows = {}
    for key in CALL_ORDER:
        arm = key[0]
        fixed = inputs[key]

        def measure():
            if arm == "A":
                return build_context(fixed.request, fixed.retrieval, config.context_budget,
                                     config.generation_settings.max_completion_tokens)
            context = replay_admission(fixed, config, encoding)
            return distinct_excerpts(saved.sources.excerpts(fixed.request, fixed.retrieval, context.admitted))

        measure()
        elapsed = []
        for _ in range(7):
            start = perf_counter()
            measure()
            elapsed.append((perf_counter() - start) * 1000)
        rows[key] = {"samples_ms": elapsed, "median_ms": median(elapsed)}
    return rows


def reranker_timing(saved, inputs):
    """Measure the pinned CUDA scorer on just the six saved Arm D candidate pools."""
    from scripts.compare_cross_encoders import model_config
    from scripts.evaluate_context_budget import CAPTURES, verified_trace
    from scripts.evaluation.reranking_cuda import load_cuda_reranker

    name = "phase6a1-bge.json"
    capture = verified_trace(LOCAL_OUTPUT / name, CAPTURES[name])
    config = model_config("bge")
    if capture["reranker"] != config.model_dump(mode="json"):
        raise ValueError("The CUDA reranker differs from the receipt-bound settings.")
    pools = {}
    for case_id, _ in PAIRS:
        archived = capture["rows"]["D"][case_id]
        fixed = inputs[f"F/{case_id}"]
        expected = [item.chunk_id for item in fixed.retrieval.results]
        if archived["production_ids"] != expected:
            raise ValueError(f"The saved BGE ranking differs for {case_id}.")
        candidates = sorted(archived["reranking"], key=lambda key: archived["reranking"][key]["original_rank"])
        pools[case_id] = (fixed.request.query, [saved.sources.chunks[key] for key in candidates], expected)
    reranker, runtime = load_cuda_reranker(config)
    rows = {}
    for case_id, (query, candidates, expected) in pools.items():
        warmup = reranker.rerank(query, candidates)
        samples = []
        for _ in range(3):
            result = reranker.rerank(query, candidates)
            samples.append({field: getattr(result, field) for field in (
                "tokenization_ms", "inference_ms", "ordering_ms", "total_ms",
            )} | {"top_five_matches_capture": expected == [item.chunk.chunk_id for item in result.results[:5]]})
        rows[case_id] = {"pool_size": len(candidates), "warmup_ms": warmup.total_ms, "samples": samples}
    return {"capture_sha256": CAPTURES[name], "batch_size": config.batch_size, "runtime": runtime, "rows": rows}


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--verify-plan", type=Path)
    parser.add_argument("--measure-reranker", action="store_true", help="Use the existing local Phase 6A.1 CUDA overlay.")
    args = parser.parse_args(argv)
    destination = output_path(args.output_dir)
    saved = SavedContexts()
    if verify_historical_receipts(saved) != 50:
        raise ValueError("Historical receipt cohort changed.")
    config, config_digest = load_config(BASELINE)
    encoding = load_tokenizer(LOCAL_OUTPUT / "phase3-budget-review/tokenizer-cache")
    plan, rows, bodies, outcomes, catalogs, inputs = build_bundle(saved, config, config_digest, encoding)
    serialized = plan_bytes(plan)
    if args.verify_plan and args.verify_plan.read_bytes().replace(b"\r\n", b"\n") != serialized:
        raise ValueError("Offline plan differs from the expected manifest.")
    adjudication_md = adjudication(saved)
    review_md, metrics = paired_form(saved, outcomes)
    timing = component_timing(saved, inputs, config, encoding)
    reranker_measurement = reranker_timing(saved, inputs) if args.measure_reranker else None
    destination.mkdir()
    (destination / "plan.json").write_bytes(serialized)
    (destination / "offline-evidence.json").write_bytes(plan_bytes(rows))
    for key, body in bodies.items():
        (destination / (key.replace("/", "-") + ".wire.json")).write_bytes(wire(body))
    (destination / "adjudication.md").write_text(adjudication_md, encoding="utf-8")
    (destination / "paired-review.md").write_text(review_md, encoding="utf-8")
    save(destination / "local-outcomes-and-excerpts.json", {"outcomes": outcomes, "source_excerpts": catalogs})
    save(destination / "operator-metrics.json", metrics)
    save(destination / "context-component-timing.json", timing)
    if reranker_measurement is not None:
        save(destination / "reranker-component-timing.json", reranker_measurement)
    print(f"{PLAN_ID} {sha256(serialized).hexdigest()}")
    print(json.dumps({"reservations": plan["planned_reservations"], "blockers": plan["blockers"],
                      "unmatched_eligible": plan["unmatched_eligible"]}, indent=2))


if __name__ == "__main__":
    main()
