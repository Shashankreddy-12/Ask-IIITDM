"""Check a frozen pilot offline or run it once after separate, explicit approval."""

from argparse import ArgumentParser
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
from time import perf_counter, sleep
from typing import Literal

import httpx
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError

from apps.api.app.answering.context import DEFAULT_BUDGET
from apps.api.app.answering.contracts import ModelAnswer, TokenUsage
from apps.api.app.answering.generation import Completion, GenerationError, GROQ_MODEL, GROQ_URL
from scripts.audit_reliable_answer import SavedContexts
from scripts.documents import ROOT
from scripts.evaluate import LOCAL_OUTPUT
from scripts.evaluation.compact_answer import VERSION, GroupedExcerptDraftV1
from scripts.evaluation.compact_readiness import (
    COMPARISON, ENGINES, PHASE7C1_SHA256, capture_historical_comparison, checked_prior, comparison_case,
    run_comparison_case,
)
from scripts.evaluation.context_budget import load_tokenizer
from scripts.evaluation.hosted_readiness import (
    ARMS, AUDIT, RequestCaptured, measures, verify_historical_receipts, wire,
)
from scripts.evaluation.reliable_answer import CandidateDraft, CandidateError
from scripts.evaluation.run import BASELINE, load_config

PLAN = ROOT / "eval/configs/phase7c1-hosted-pilot.json"
REVISED_PLAN = ROOT / "eval/configs/phase7c2-hosted-pilot.json"
ENDPOINT = GROQ_URL + "/openai/v1/chat/completions"
GAP_SECONDS = 65
RATE_MARGIN = 512
FREE_TPM = 8000


class PilotModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PlannedCall(PilotModel):
    key: str
    wire_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    reserved_total: int = Field(gt=0, le=DEFAULT_BUDGET)
    purpose: str


class Pilot(PilotModel):
    status: Literal["proposed"]
    model: Literal["openai/gpt-oss-20b"]
    audit_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    predecessor_audit_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    max_calls: int = Field(ge=1, le=12)
    minimum_gap_seconds: Literal[65]
    estimated_prompt_tokens: int = Field(gt=0)
    maximum_completion_tokens: int = Field(gt=0)
    minimum_remaining_daily_tokens: int = Field(gt=0, le=200000)
    calls: list[PlannedCall] = Field(min_length=1, max_length=12)
    no_call_guards: dict[str, str]


class Approval(PilotModel):
    decision: Literal["developer_and_mentor_approved"]
    plan_sha256: str
    confirmed_free_tier_and_quiet_organization: Literal[True]
    expires_utc: AwareDatetime
    remaining_daily_requests: int = Field(ge=1, le=100)
    remaining_daily_tokens: int = Field(ge=1, le=200000)
    available_tokens_per_minute: int = Field(ge=1, le=FREE_TPM)


def load_plan(plan_path=PLAN, audit_path=AUDIT):
    raw = plan_path.read_bytes()
    plan = Pilot.model_validate_json(raw)
    digest = sha256(raw).hexdigest()
    audit = audit_path.read_bytes()
    if sha256(audit).hexdigest() != plan.audit_sha256:
        raise ValueError("The request audit does not match the proposed plan.")
    data = json.loads(audit)
    predecessor = data.get("identity", {}).get("phase7c1_audit_sha256")
    if plan.predecessor_audit_sha256 != predecessor or predecessor not in (None, PHASE7C1_SHA256):
        raise ValueError("The comparison does not bind the approved predecessor audit.")
    arms = ENGINES if predecessor else ARMS
    rows = data["rows"]
    keys = {call.key for call in plan.calls}
    if (len(keys) != plan.max_calls or len(keys) != len(plan.calls)
            or keys.intersection(plan.no_call_guards) or data["application_budget"] != DEFAULT_BUDGET):
        raise ValueError("Invalid call ceiling, duplicate request, or guard overlap.")
    prompt = completion = 0
    for call in plan.calls:
        row = rows.get(call.key, {})
        if row.get("disposition") != "eligible":
            raise ValueError(f"Planned request is missing or ineligible: {call.key}")
        body, sizes = row["payload"], row["sizes"]
        if (call.key != f"{row['arm']}/{row['case_id']}" or row["arm"] not in arms
                or call.wire_sha256 != row["wire_sha256"] or call.wire_sha256 != sha256(wire(body)).hexdigest()
                or body["model"] != GROQ_MODEL or body["stream"] is not False
                or body["max_completion_tokens"] != 1024 or sizes["completion_reserve"] != 1024
                or call.reserved_total != sizes["reserved_total"]
                or call.reserved_total != max(sizes["prompt_estimate_full_wire"],
                                              sizes["prompt_estimate_messages_schema"]) + 1024):
            raise ValueError(f"Planned payload or budget differs from the audit: {call.key}")
        prompt += call.reserved_total - 1024
        completion += 1024
    if (prompt != plan.estimated_prompt_tokens or completion != plan.maximum_completion_tokens
            or prompt + completion + RATE_MARGIN * plan.max_calls != plan.minimum_remaining_daily_tokens):
        raise ValueError("The pilot quota totals do not match the request rows.")
    for key, code in plan.no_call_guards.items():
        row = rows.get(key, {})
        if (row.get("disposition") != "local_no_call" or row.get("local_decision_code") != code
                or "payload" in row):
            raise ValueError(f"No-call guard does not match the audit: {key}")
    return plan, digest, rows


def require_approval(path, plan, digest, now):
    if path is None:
        raise ValueError("Execution requires a separate developer and mentor approval record.")
    approved = Approval.model_validate_json(path.read_bytes())
    duration = timedelta(seconds=(plan.max_calls - 1) * GAP_SECONDS + 30)
    if (approved.plan_sha256 != digest or not now + duration <= approved.expires_utc <= now + timedelta(days=1)
            or approved.remaining_daily_requests < plan.max_calls
            or approved.remaining_daily_tokens < plan.minimum_remaining_daily_tokens
            or approved.available_tokens_per_minute < max(c.reserved_total for c in plan.calls) + RATE_MARGIN):
        raise ValueError("Approval is expired, has insufficient quota or time, or does not bind this plan.")
    return approved


def verify_replay(plan, rows):
    """Regenerate the exact bytes and repeat guards before loading credentials."""
    saved = SavedContexts()
    verify_historical_receipts(saved)
    if plan.predecessor_audit_sha256:
        checked_prior()
    config, _ = load_config(BASELINE)
    encoding = load_tokenizer(LOCAL_OUTPUT / "phase3-budget-review/tokenizer-cache")
    cases = {}
    for key in [call.key for call in plan.calls] + list(plan.no_call_guards):
        arm, case_id = key.split("/")
        fixed = comparison_case(saved, arm, case_id)
        cases[key] = fixed
        try:
            result = capture_historical_comparison(fixed, saved.sources, config.generation_settings)
        except RequestCaptured as captured:
            if (key in plan.no_call_guards or wire(captured.body) != wire(rows[key]["payload"])
                    or measures(captured.body, fixed.request.query, encoding) != rows[key]["sizes"]):
                raise ValueError(f"Current payload disagrees with the audit: {key}")
        else:
            if (key not in plan.no_call_guards or result.status != rows[key]["local_status"]
                    or result.answer != rows[key]["local_answer"]
                    or getattr(result, "decision_code", "original_coverage_guard") != plan.no_call_guards[key]):
                raise ValueError(f"Current local decision disagrees with the audit: {key}")
    return saved.sources, config.generation_settings, cases


class ReplayCompletion:
    provider = "groq"
    model = GROQ_MODEL

    def __init__(self, completion):
        self.completion = completion

    def generate(self, *_):
        return self.completion


def empty_judgments():
    return dict.fromkeys(("correctness", "completeness", "claim_grounding", "citation_support", "abstention",
                          "claims", "addressed_fact_ids", "reviewer", "notes"))


def response_record(response, elapsed_ms, row, fixed, sources, settings, *, replay=None):
    record = {"kind": "response", "latency_ms": elapsed_ms, "http_status": response.status_code,
              "provider_request_id": response.headers.get("x-request-id"),
              "provider_response": response.text, "independent_judgments": empty_judgments()}
    record["rate_limit_headers"] = {name: response.headers[name] for name in (
        "x-ratelimit-limit-requests", "x-ratelimit-remaining-requests", "x-ratelimit-reset-requests",
        "x-ratelimit-limit-tokens", "x-ratelimit-remaining-tokens", "x-ratelimit-reset-tokens", "retry-after",
    ) if name in response.headers}
    if not response.is_success:
        return record | {"classification": "provider_failure", "error": "http_status"}
    try:
        payload = response.json()
        usage = payload["usage"]
        prompt, completion, total = (usage[key] for key in ("prompt_tokens", "completion_tokens", "total_tokens"))
        model = payload["model"]
        if (any(type(n) is not int or n < 0 for n in (prompt, completion, total))
                or total != prompt + completion or not isinstance(model, str) or not model):
            raise ValueError("Invalid provider accounting.")
    except (KeyError, TypeError, ValueError):
        return record | {"classification": "provider_failure", "error": "invalid_accounting_or_model"}
    sizes = row["sizes"]
    record |= {"returned_model": model, "usage": usage,
               "prompt_estimate_messages_schema": sizes["prompt_estimate_messages_schema"],
               "prompt_estimate_full_wire": sizes["prompt_estimate_full_wire"],
               "completion_reserve": sizes["completion_reserve"],
               "prompt_minus_messages_schema": prompt - sizes["prompt_estimate_messages_schema"],
               "prompt_minus_full_wire": prompt - sizes["prompt_estimate_full_wire"],
               "completion_minus_reserve": completion - sizes["completion_reserve"]}
    try:
        choice, = payload["choices"]
        result = Completion(choice["message"]["content"], choice["finish_reason"], elapsed_ms,
                            TokenUsage(prompt_tokens=prompt, completion_tokens=completion, total_tokens=total), model)
        record["finish_reason"] = result.finish_reason
        draft = {"extractive": CandidateDraft, VERSION: GroupedExcerptDraftV1}.get(fixed.engine, ModelAnswer)
        draft.model_validate_json(result.content)
        record["schema_compliance"] = True
    except (KeyError, TypeError, ValueError):
        record |= {"schema_compliance": False, "classification": "validation_failure", "error": "response_schema"}
    else:
        try:
            generator = ReplayCompletion(result)
            answer = (run_comparison_case(fixed, sources, generator, settings) if replay is None
                      else replay(generator))
        except (CandidateError, GenerationError) as error:
            record |= {"classification": "validation_failure", "error": error.code}
        else:
            classification = {
                "insufficient_evidence": "abstention", "needs_clarification": "clarification",
                "conflicting_evidence": "conflict",
            }.get(answer.status, "validated_awaiting_semantic_review")
            record |= {"classification": classification, "answer": answer.model_dump(mode="json")}
    if model != GROQ_MODEL:
        record["stop_reason"] = "unexpected_returned_model"
    elif (prompt + sizes["completion_reserve"] > DEFAULT_BUDGET
          or total > sizes["reserved_total"] + RATE_MARGIN or completion > sizes["completion_reserve"]):
        record["stop_reason"] = "measured_budget"
    return record


def append_event(stream, event):
    stream.write(wire(event) + b"\n")
    stream.flush()
    os.fsync(stream.fileno())


def quota_stop(record, pending, daily_tokens):
    if not pending:
        return None
    headers = record.get("rate_limit_headers", {})
    try:
        requests = int(headers.get("x-ratelimit-remaining-requests", len(pending)))
        tpm = int(headers.get("x-ratelimit-limit-tokens", FREE_TPM))
    except ValueError:
        return "invalid_provider_quota_headers"
    # Immediate remaining TPM reflects the request just sent. The next call waits a full window.
    pending_reservations = [call.reserved_total + RATE_MARGIN for call in pending]
    if requests < len(pending) or tpm < max(pending_reservations) or daily_tokens < sum(pending_reservations):
        return "insufficient_remaining_quota"
    return None


def execute(plan, digest, rows, approval_path, *, transport: httpx.MockTransport | None = None):
    """Retain the historical execution checks and ledger for offline simulation only."""
    now = lambda: datetime.now(timezone.utc)
    approval = require_approval(approval_path, plan, digest, now())
    if not isinstance(transport, httpx.MockTransport):
        raise ValueError("Historical requests contain internal metadata and are offline-only.")
    sources, settings, cases = verify_replay(plan, rows)
    approval = require_approval(approval_path, plan, digest, now())
    phase = "7c2" if plan.predecessor_audit_sha256 else "7c1"
    path = LOCAL_OUTPUT / f"phase{phase}-hosted-pilot-{digest}.jsonl"
    stopped = None
    daily_tokens = approval.remaining_daily_tokens
    # Exclusive creation forbids resending a plan, including an interrupted or failed attempt.
    with path.open("xb") as ledger:
        append_event(ledger, {"kind": "plan", "plan_sha256": digest, "audit_sha256": plan.audit_sha256,
                              "max_calls": plan.max_calls, "approval_expires_utc": approval.expires_utc.isoformat(),
                              "approved_daily_requests": approval.remaining_daily_requests,
                              "approved_daily_tokens": daily_tokens,
                              "approved_tokens_per_minute": approval.available_tokens_per_minute})
        for key in plan.no_call_guards:
            row = rows[key]
            append_event(ledger, {"kind": "local_no_call", "key": key, "status": row["local_status"],
                                  "decision_code": row["local_decision_code"], "answer": row["local_answer"],
                                  "independent_judgments": empty_judgments()})
        with httpx.Client(transport=transport, trust_env=False, follow_redirects=False,
                          timeout=httpx.Timeout(15.0, connect=3.0)) as client:
            for index, call in enumerate(plan.calls):
                if index:
                    sleep(GAP_SECONDS)
                if now() + timedelta(seconds=20) >= approval.expires_utc:
                    stopped = "approval_expiry"
                    break
                append_event(ledger, {"kind": "request_started", "key": call.key, "wire_sha256": call.wire_sha256,
                                      "started_utc": now().isoformat()})
                start = perf_counter()
                try:
                    response = client.post(ENDPOINT, content=wire(rows[call.key]["payload"]), headers={
                        "Content-Type": "application/json",
                    })
                except httpx.HTTPError as error:
                    record = {"kind": "response", "classification": "provider_failure", "error": type(error).__name__,
                              "latency_ms": (perf_counter() - start) * 1000,
                              "independent_judgments": empty_judgments()}
                else:
                    record = response_record(response, (perf_counter() - start) * 1000, rows[call.key],
                                             cases[call.key], sources, settings)
                    if "usage" in record:
                        daily_tokens -= record["usage"]["total_tokens"]
                        if not record.get("stop_reason"):
                            reason = quota_stop(record, plan.calls[index + 1:], daily_tokens)
                            if reason:
                                record["stop_reason"] = reason
                append_event(ledger, record | {"key": call.key})
                if record["classification"] in {"provider_failure", "validation_failure"} or record.get("stop_reason"):
                    stopped = record.get("stop_reason", record["classification"])
                    break
        append_event(ledger, {"kind": "finished", "completed_plan": stopped is None, "stop_reason": stopped})
    return path, stopped


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("check", "replay", "execute"))
    parser.add_argument("--phase", choices=("7c1", "7c2"), default="7c1")
    parser.add_argument("--approval", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.phase == "7c2":
            plan, digest, rows = load_plan(REVISED_PLAN, COMPARISON)
            if not plan.predecessor_audit_sha256:
                raise ValueError("The revised pilot must bind the approved Phase 7C.1 audit.")
        else:
            plan, digest, rows = load_plan()
        if args.command == "execute":
            if args.phase != "7c2":
                parser.error("The Phase 7C.1 proposal is superseded and is available for offline replay only.")
            path, stopped = execute(plan, digest, rows, args.approval)
            if stopped:
                parser.exit(2, f"Pilot stopped ({stopped}). Ledger: {path}\n")
            print(path)
        else:
            if args.approval:
                parser.error("Approval is used only with execute.")
            if args.command == "replay":
                verify_replay(plan, rows)
            print(f"Checked {plan.max_calls} proposed requests and {len(plan.no_call_guards)} local guards "
                  f"offline. Plan SHA-256 {digest}.")
    except (OSError, ValueError, GenerationError) as error:
        parser.exit(1, f"{error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
