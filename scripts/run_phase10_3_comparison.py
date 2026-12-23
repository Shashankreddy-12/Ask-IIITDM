"""One-time Phase 10.3 binding for the reviewed A/F comparison."""

from argparse import ArgumentParser
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from functools import partial
from hashlib import sha256
import json
from pathlib import Path
from typing import Literal

from pydantic import ValidationError

from scripts import run_sanitized_pilot as bounded
from scripts.audit_reliable_answer import SavedContexts
from scripts.documents import ROOT
from scripts.evaluate import LOCAL_OUTPUT, output_path, save
from scripts.evaluation.compact_answer import distinct_excerpts
from scripts.evaluation.compact_readiness import comparison_case
from scripts.evaluation.hosted_readiness import CaptureRequest, RequestCaptured, fixed_case
from scripts.evaluation.run import BASELINE, load_config
from scripts.hosted_pilot import RATE_MARGIN, response_record
from scripts.phase10_review_worksheets import excerpts, quote
from scripts.prepare_phase10_3_comparison import CALL_ORDER, CONTROL_ORDER, frozen_span, paired_form, run_arm

PLAN_DIGEST = "56df69ca63a0e2941023cdc79585a7a4d0dec617b47b88d82ac548dcb6b39e65"
MANIFEST = ROOT / "eval/configs/phase10.3-controlled-comparison.json"
LEDGER_NAME = f"phase10.3-attempts-{PLAN_DIGEST}.jsonl"
BOUNDED_POLICY = "phase10.3_bounded_full_free_tier_diagnostic"


class Authorization(bounded.Authorization):
    plan_sha256: Literal[PLAN_DIGEST]
    ledger_name: Literal[LEDGER_NAME]
    mode: Literal["conditional_full"]
    quota_policy: Literal["evidence_required", BOUNDED_POLICY]
    max_attempts: Literal[12]
    total_token_reservation: Literal[48495]
    largest_minute_reservation: Literal[5005]
    execution_order: tuple[str, ...]


def pinned_manifest():
    manifest = MANIFEST.read_bytes().replace(b"\r\n", b"\n")
    if sha256(manifest).hexdigest() != PLAN_DIGEST:
        raise ValueError("Phase 10.3 plan digest mismatch.")
    return manifest, json.loads(manifest)


def verified_bundle(directory):
    manifest, plan = pinned_manifest()
    if (directory / "plan.json").read_bytes() != manifest:
        raise ValueError("Phase 10.3 bundle plan digest mismatch.")
    evidence = (directory / "offline-evidence.json").read_bytes()
    if sha256(evidence).hexdigest() != plan["offline_evidence_sha256"]:
        raise ValueError("Phase 10.3 evidence receipt mismatch.")
    names = {key.replace("/", "-") + ".wire.json" for key in CALL_ORDER}
    if ({path.name for path in directory.glob("*.wire.json")} != names
            or tuple(plan["execution_order"]) != CALL_ORDER
            or set(plan["local_outcomes"]) != set(CONTROL_ORDER)):
        raise ValueError("Phase 10.3 call order or cohort changed.")
    calls = []
    for key in CALL_ORDER:
        row = plan["eligible_payloads"][key]
        path = directory / (key.replace("/", "-") + ".wire.json")
        payload = path.read_bytes()
        if path.is_symlink() or sha256(payload).hexdigest() != row["wire_sha256"] or row["inspection"]["categories"]:
            raise ValueError(f"Wire receipt or inspection failure for {key}.")
        sizes = row["sizes"]
        calls.append(bounded.Call(key, row["wire_sha256"], payload,
                                  (sizes["prompt_estimate_messages_schema"], sizes["prompt_estimate_full_wire"]),
                                  sizes["reserved_total"] + RATE_MARGIN))
    if sum(call.reserve for call in calls) != 48495 or max(call.reserve for call in calls) != 5005:
        raise ValueError("Phase 10.3 reservations changed.")
    return plan, tuple(calls)


def authorize(calls, approval, directory, operator, now):
    _, plan = pinned_manifest()
    approved_hashes = {key: plan["eligible_payloads"][key]["wire_sha256"] for key in CALL_ORDER}
    if (not isinstance(approval, Authorization) or tuple(call.key for call in calls) != CALL_ORDER
            or approval.execution_order != CALL_ORDER or operator != approval.operator
            or approval.allowed_payloads != approved_hashes):
        raise ValueError("Authorization must bind the complete Phase 10.3 call set and order.")
    for call in calls:
        sizes = plan["eligible_payloads"][call.key]["sizes"]
        if (sha256(call.payload).hexdigest() != call.digest or call.digest != approved_hashes[call.key]
                or call.reserve != sizes["reserved_total"] + RATE_MARGIN
                or call.prompt_estimates != (sizes["prompt_estimate_messages_schema"], sizes["prompt_estimate_full_wire"])):
            raise ValueError("An outbound payload or reservation differs from the pinned plan.")
    if not bounded.is_utc(approval.not_before_utc, approval.expires_utc) or not (
        approval.not_before_utc <= now < approval.expires_utc <= approval.not_before_utc + timedelta(days=1)
    ):
        raise ValueError("Invalid Phase 10.3 UTC authorization window.")
    bounded.verify_signoffs(approval, directory)


def validate_runtime(calls, approval, runtime, directory, now):
    # The current transport reconciles RPD and aggregate TPM headers. Do not infer independent directional headroom.
    if runtime.split_token_limits != "absent" or runtime.usage_covered_through_utc is not None:
        raise ValueError("This full-run binding requires aggregate token limits and its own evidence profile.")
    uncertain = approval.quota_policy == BOUNDED_POLICY
    if uncertain:
        if (runtime.diagnostic_review_ref is None
                or runtime.reviewed_utc - runtime.quiet_since_utc < timedelta(minutes=15)):
            raise ValueError("Bounded full-run diagnostic requires a usage review and at least 15 minutes of confirmed quiet.")
        bounded.read_receipt(runtime.diagnostic_review_ref, directory)
    elif runtime.diagnostic_review_ref is not None:
        raise ValueError("An uncertain usage review cannot substitute for quota evidence under this policy.")
    return bounded.check_runtime(approval, runtime, directory, calls, now, allow_unknown_balances=uncertain)


def runtime_check(approval, runtime, directory, calls, now):
    return validate_runtime(calls, approval, runtime, directory, now)


def replay_inputs(plan, calls):
    saved = SavedContexts()
    config, digest = load_config(BASELINE)
    config.verify_runtime(plan["snapshot_id"], plan["embedding_configuration_id"])
    if digest != plan["baseline_config_sha256"] or saved.corpus.snapshot_id != plan["snapshot_id"]:
        raise ValueError("The current baseline and corpus must match the reviewed plan.")
    settings = config.generation_settings
    by_key = {call.key: call for call in calls}
    fixed_inputs, local = {}, {}
    for key in (*CALL_ORDER, *CONTROL_ORDER):
        arm, case_id = key.split("/")
        fixed = fixed_case(saved, "A", case_id) if arm == "A" else comparison_case(saved, "F", case_id)
        fixed_inputs[key] = fixed
        try:
            answer = run_arm(fixed, arm, saved.sources, CaptureRequest(), settings)
        except RequestCaptured as captured:
            if key not in by_key or bounded.wire(captured.body) != by_key[key].payload:
                raise ValueError(f"Current provider boundary differs for {key}.") from None
        else:
            identity = {"local_status": answer.status, "citation_count": len(answer.citations),
                        "decision_code": getattr(answer, "decision_code", "original_coverage_guard")}
            if identity != plan["local_outcomes"].get(key):
                raise ValueError(f"Local safety outcome differs for {key}.")
            local[key] = answer.model_dump(mode="json")
    return saved, settings, fixed_inputs, local


def evaluate_response(saved, settings, fixed_inputs, call, response, elapsed):
    arm = call.key.split("/")[0]
    fixed = fixed_inputs[call.key]
    prompt_messages, prompt_wire = call.prompt_estimates
    sizes = {"prompt_estimate_messages_schema": prompt_messages, "prompt_estimate_full_wire": prompt_wire,
             "completion_reserve": 1024, "reserved_total": call.reserve - RATE_MARGIN}
    record = response_record(response, elapsed, {"sizes": sizes}, fixed, saved.sources, settings,
                             replay=lambda generator: run_arm(fixed, arm, saved.sources, generator, settings))
    usage = record.get("usage", {})
    breakdown = usage.get("completion_tokens_details")
    if breakdown is not None and (
        not isinstance(breakdown, dict) or ("reasoning_tokens" in breakdown and (
            type(breakdown["reasoning_tokens"]) is not int
            or not 0 <= breakdown["reasoning_tokens"] <= usage["completion_tokens"]
        ))
    ):
        record["stop_reason"] = "invalid_reasoning_accounting"
    return record


def ledger_outcomes(events):
    """Project durable events, including an interrupted attempt that has no response."""
    if not events or events[0].get("plan_sha256") != PLAN_DIGEST:
        raise ValueError("Ledger does not belong to the Phase 10.3 plan.")
    rows = {key: {"state": "unattempted"} for key in CALL_ORDER}
    started = 0
    pending = None
    for event in events[1:]:
        kind = event["kind"]
        if kind == "request_started":
            if pending or started >= len(CALL_ORDER) or event["key"] != CALL_ORDER[started]:
                raise ValueError("Invalid attempt sequence in Phase 10.3 ledger.")
            pending = event["key"]
            rows[pending] = {"state": "attempted_without_recorded_response"}
            started += 1
        elif kind == "response":
            if pending is None or event["key"] != pending:
                raise ValueError("A ledger response has no matching attempt.")
            rows[pending] = {"state": "failed" if event["stop_reason"] else "validated", "response": event}
            pending = None
    finished = events[-1] if events[-1]["kind"] == "finished" else None
    return {"outcomes": rows, "terminal": finished,
            "stop_reason": finished["stop_reason"] if finished else "interrupted_or_incomplete"}


def write_review(destination, ledger, calls, saved, fixed_inputs, local):
    raw = ledger.read_bytes()
    complete_lines = raw.split(b"\n")[:-1]
    report = ledger_outcomes([json.loads(line) for line in complete_lines])
    outcomes = local | {key: row["response"]["answer"] for key, row in report["outcomes"].items()
                        if row["state"] == "validated"}
    form, operator = paired_form(saved, outcomes)
    for key, metrics in operator["operator_metrics"].items():
        row = report["outcomes"].get(key, {"state": "local_no_call"})
        response = row.get("response", {})
        usage = response.get("usage", {})
        details = usage.get("completion_tokens_details")
        metrics.update(state=row["state"], http_status=response.get("http_status"),
                       technical_failure=response.get("stop_reason"), usage_prompt=usage.get("prompt_tokens"),
                       usage_completion=usage.get("completion_tokens"), usage_total=usage.get("total_tokens"),
                       usage_reasoning_within_completion=details.get("reasoning_tokens") if isinstance(details, dict) else None,
                       http_latency_ms=response.get("latency_ms"))
    for case_id, differences in operator["paired_differences"].items():
        a, f = [operator["operator_metrics"][f"{arm}/{case_id}"] for arm in "AF"]
        differences["validated_pair"] = a["state"] == f["state"] == "validated"
        if differences["validated_pair"]:
            for metric, field in (("http_ms", "http_latency_ms"), ("prompt_tokens", "usage_prompt"),
                                  ("completion_tokens", "usage_completion"), ("total_tokens", "usage_total"),
                                  ("reasoning_tokens", "usage_reasoning_within_completion")):
                if a[field] is not None and f[field] is not None:
                    differences[f"f_minus_a_{metric}"] = f[field] - a[field]
    calls_by_key = {call.key: call for call in calls}
    blocks = [form, "## Exact evidence for each masked answer slot",
              "The frozen admitted spans and exact prompt text include uncited passages. "
              "Provider evidence is marked prospectively for unattempted slots. Evidence format can hint at arm identity."]
    for slot, key in operator["arm_key"].items():
        row = report["outcomes"].get(key, {"state": "local_no_call"})
        fixed = fixed_inputs[key]
        blocks.extend([f"### {slot}", f"Recorded state · {row['state']}"])
        if row["state"] == "failed" and (answer := row["response"].get("answer")):
            blocks.extend(["Rejected technical outcome · recorded answer text", quote(answer["answer"])])
            for cite in answer["citations"]:
                blocks.append(excerpts([frozen_span(saved, cite["document_id"], span) for span in cite["sources"]]))
        for item in fixed.admitted.values():
            doc = item.document
            blocks.append(f"**{doc.title}** · {doc.version_label or 'version unspecified'} · frozen SHA-256 `{item.sha256}`")
            blocks.append(excerpts([frozen_span(saved, doc.document_id, span.model_dump()) for span in item.sources]))
        if call := calls_by_key.get(key):
            user_message = json.loads(call.payload)["messages"][1]["content"]
            user = json.loads(user_message)
            blocks.append("**Exact provider evidence text (including uncited text)**")
            for item in user.get("evidence", []):
                blocks.extend([f"`{item['document_id']}` · physical pages "
                               + ", ".join(map(str, item["physical_pages"])), quote(item["text"])])
            if user.get("sources"):
                catalog = distinct_excerpts(saved.sources.excerpts(fixed.request, fixed.retrieval, fixed.admitted))
                for group in user["sources"]:
                    for excerpt_id, passage in group["excerpts"].items():
                        item = catalog[f"E{excerpt_id}"]
                        span = frozen_span(saved, item.document_id, dict(page=item.page, segment=item.segment,
                                                                        start=item.start, end=item.end))
                        if span["text"] != passage:
                            raise ValueError("The exact reviewer excerpt differs from the captured passage.")
                        blocks.append(excerpts([span]))
    destination.mkdir()
    (destination / "paired-review.md").write_text("\n\n".join(blocks), encoding="utf-8")
    save(destination / "operator-results.json", operator | report | {"ledger_sha256": sha256(raw).hexdigest()})


def execute(plan, calls, approval, runtime, directory, operator, ledger, evaluator, open_transport, *,
            now=lambda: datetime.now(timezone.utc), **clock):
    if plan != pinned_manifest()[1]:
        raise ValueError("Execution requires the exact pinned plan and local outcomes.")
    authorize(calls, approval, directory, operator, now())
    validate_runtime(calls, approval, runtime, directory, now())
    @contextmanager
    def authorized_transport(approved, stream):
        authorize(calls, approved, directory, operator, now())
        validate_runtime(calls, approved, runtime, directory, now())
        with open_transport(approved, stream) as send:
            yield send

    return bounded.execute_bound(calls, plan["local_outcomes"], approval, runtime, directory, ledger,
                                 evaluator, authorized_transport, now=now, runtime_check=runtime_check, **clock)


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("preflight", "execute", "review"))
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--approval", type=Path)
    parser.add_argument("--runtime-quota", type=Path)
    parser.add_argument("--operator")
    parser.add_argument("--review-dir", type=Path)
    args = parser.parse_args(argv)
    try:
        plan, calls = verified_bundle(private_path(args.bundle))
        ledger = LOCAL_OUTPUT / LEDGER_NAME
        if args.command != "review" and ledger.exists():
            raise ValueError("The exclusive Phase 10.3 ledger exists. Restart and resume are forbidden.")
        saved, settings, inputs, local = replay_inputs(plan, calls)
        if args.command == "review":
            if args.review_dir is None:
                raise ValueError("Review requires a fresh private output directory.")
            write_review(output_path(args.review_dir), ledger, calls, saved, inputs, local)
            return 0
        if not args.approval or not args.operator or not args.runtime_quota:
            raise ValueError("Signed authorization, operator and fresh full-run runtime evidence are required.")
        approval_path = private_path(args.approval)
        directory = approval_path.parent
        runtime_path = private_path(args.runtime_quota)
        if runtime_path.parent != directory:
            raise ValueError("Keep runtime evidence and all receipts next to the authorization.")
        approval = Authorization.model_validate_json(approval_path.read_bytes())
        runtime = bounded.RuntimeQuota.model_validate_json(runtime_path.read_bytes())
        now = lambda: datetime.now(timezone.utc)
        authorize(calls, approval, directory, args.operator, now())
        validate_runtime(calls, approval, runtime, directory, now())
        if args.command == "preflight":
            print("Preflight verified the exact 12-call plan and current runtime evidence. No credentials accessed.")
            return 0
        if args.review_dir is None:
            raise ValueError("Execution requires a fresh private review output directory.")
        destination = output_path(args.review_dir)
        transport = partial(bounded.bound_transport, calls=calls, runtime=runtime, directory=directory, now=now,
                            runtime_check=runtime_check)
        evaluator = partial(evaluate_response, saved, settings, inputs)
        stopped = execute(plan, calls, approval, runtime, directory, args.operator, ledger, evaluator, transport, now=now)
        write_review(destination, ledger, calls, saved, inputs, local)
    except ValidationError:
        parser.exit(1, "Invalid Phase 10.3 record. Private values were not printed.\n")
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")
    print(f"Comparison stopped ({stopped})." if stopped else "Comparison completed the authorized attempt count.")
    return 2 if stopped else 0


def private_path(path):
    if path is None or not path.resolve().is_relative_to(LOCAL_OUTPUT.resolve()):
        raise ValueError("Use an ignored data/processed path.")
    return path.resolve()


if __name__ == "__main__":
    raise SystemExit(main())
