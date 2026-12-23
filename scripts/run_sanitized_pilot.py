"""Run only the pinned sanitized pilot with separate evidence-backed authorization."""

from argparse import ArgumentParser
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from functools import partial
from hashlib import sha256
from hmac import compare_digest
import json
from pathlib import Path
import re
from time import monotonic, sleep
from typing import Annotated, Literal

import httpx
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError

from apps.api.app.answering.generation import GenerationError, GroqGenerator
from scripts.audit_reliable_answer import SavedContexts
from scripts.evaluate import LOCAL_OUTPUT
from scripts.evaluation.compact_readiness import comparison_case
from scripts.evaluation.hosted_readiness import wire
from scripts.evaluation.run import BASELINE, load_config
from scripts.hosted_pilot import ENDPOINT, append_event, response_record
from scripts.prepare_sanitized_pilot import MANIFEST, plan_bytes

PLAN_DIGEST = "eb7d4a3ca67692282aa9f06ff7ae674ffcd29da4eb498cc1365ffb82b3ae41c9"
LEDGER_NAME = f"phase10.2-sanitized-attempts-{PLAN_DIGEST}.jsonl"
GAP = 65
CALL_RUNWAY = 20
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Text = Annotated[str, Field(min_length=1, max_length=160, pattern=r"^[^\r\n]+$")]
Count = Annotated[int, Field(ge=0, strict=True)]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Receipt(Record):
    filename: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,119}$")
    sha256: Digest


class Scope(Record):
    provider: Literal["groq"]
    model: Literal["openai/gpt-oss-20b"]
    organization: Text
    project: Text
    tier: Literal["free"]


class Bound(Record):
    method: Literal["provider_remaining", "reconciled_provider_usage"]
    observed_utc: AwareDatetime
    valid_until_utc: AwareDatetime
    value: Count
    window_start_utc: AwareDatetime | None = None
    covered_from_utc: AwareDatetime | None = None
    covered_through_utc: AwareDatetime | None = None
    receipt: Receipt

    def remaining(self, now, quiet_since, ceiling):
        if not is_utc(self.observed_utc, self.valid_until_utc):
            raise ValueError("Quota windows must use UTC.")
        if not (quiet_since <= self.observed_utc <= now < self.valid_until_utc and self.value <= ceiling):
            raise ValueError("Quota evidence is stale, inconsistent or outside the quiet window.")
        if self.method == "provider_remaining":
            if any(value is not None for value in (self.window_start_utc, self.covered_from_utc, self.covered_through_utc)):
                raise ValueError("Provider balances and reconstructed usage must be recorded separately.")
            return self.value
        if (not is_utc(self.window_start_utc, self.covered_from_utc, self.covered_through_utc)
                or self.covered_from_utc != self.window_start_utc or self.covered_through_utc != self.observed_utc
                or self.window_start_utc >= self.observed_utc):
            raise ValueError("Usage bounds require reconciliation from window start through the observation timestamp.")
        return ceiling - self.value


def is_utc(*timestamps):
    return all(value is not None and value.utcoffset() == timedelta(0) for value in timestamps)


class Ceilings(Record):
    daily_requests: Count
    daily_tokens: Count
    minute_requests: Count
    minute_tokens: Count
    minute_input_tokens: Count | None = None
    minute_output_tokens: Count | None = None


class RuntimeQuota(Record):
    authorization_sha256: Digest
    operator: Text
    scope: Scope
    reviewed_utc: AwareDatetime
    valid_until_utc: AwareDatetime
    quiet_since_utc: AwareDatetime
    quiet_until_utc: AwareDatetime
    quiet_ref: Receipt
    ceilings: Ceilings
    limits_ref: Receipt
    split_token_limits: Literal["absent", "present"]
    bounds: dict[Literal["daily_requests", "daily_tokens", "minute_requests", "minute_tokens",
                         "minute_input_tokens", "minute_output_tokens"], Bound]
    diagnostic_review_ref: Receipt | None = None
    usage_covered_through_utc: AwareDatetime | None = None


class Authorization(Record):
    decision: Literal["developer_and_mentor_approved"]
    plan_sha256: Digest
    allowed_payloads: dict[str, Digest]
    mode: Literal["first_pair_only", "conditional_full"]
    quota_policy: Literal["evidence_required", "bounded_free_tier_diagnostic"]
    max_attempts: Literal[2, 12]
    total_token_reservation: Count
    largest_minute_reservation: Count
    completion_cap: Literal[1024]
    minimum_gap_seconds: Literal[65]
    stop_policy: Literal["stop_on_first_failure_v2"]
    operator: Text
    operator_ref: Receipt
    mentor_ref: Receipt
    developer_ref: Receipt
    scope: Scope
    scope_ref: Receipt
    key_sha256: Digest
    not_before_utc: AwareDatetime
    expires_utc: AwareDatetime
    ledger_name: Literal[LEDGER_NAME]


class Signoff(Record):
    role: Literal["operator", "mentor", "developer"]
    actor: Text
    decision: Literal["approve_sanitized_execution"]
    authorization_sha256: Digest


def authorization_digest(approval):
    """Bind the signoffs to every execution field without a circular receipt hash."""
    body = approval.model_dump(mode="json", exclude={"operator_ref", "mentor_ref", "developer_ref"})
    return sha256(json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


@dataclass(frozen=True)
class Call:
    key: str
    digest: str
    payload: bytes
    prompt_estimates: tuple[int, int]
    reserve: int

    @property
    def minute_requirements(self):
        return 1, self.reserve, self.reserve - 1024, 1024


def verified_calls(bundle):
    """Read the approved manifest and snapshot the exact bytes before opening any transport."""
    plan = MANIFEST.read_bytes().replace(b"\r\n", b"\n")
    if (sha256(plan).hexdigest() != PLAN_DIGEST or bundle["plan_sha256"] != PLAN_DIGEST
            or plan_bytes(bundle["plan"]) != plan):
        raise ValueError("Sanitized manifest or plan digest mismatch.")
    calls = bundle["plan"]["calls"]
    expected = {call["key"] for call in calls}
    if len(calls) != 12 or set(bundle["payloads"]) != expected or set(bundle["inspections"]) != expected:
        raise ValueError("Sanitized call set differs from the approved manifest.")
    verified = []
    for row in calls:
        key = row["key"]
        body = wire(bundle["payloads"][key])
        if sha256(body).hexdigest() != row["wire_sha256"] or bundle["inspections"][key]["categories"]:
            raise ValueError(f"Payload receipt or safety inspection failed for {key}.")
        verified.append(Call(key, row["wire_sha256"], body,
                             (row["prompt_estimate_messages_schema"], row["prompt_estimate_full_wire"]),
                             row["reserved_total"] + bundle["plan"]["per_attempt_quota_margin"]))
    return tuple(verified)


def read_receipt(reference, directory):
    file = directory / reference.filename
    if file.is_symlink() or file.resolve().parent != directory.resolve():
        raise ValueError("References must be local sibling files.")
    raw = file.read_bytes()
    if not raw.strip() or sha256(raw).hexdigest() != reference.sha256:
        raise ValueError("Authorization or quota evidence receipt mismatch.")
    return raw


def verify_signoffs(approval, directory):
    roles = (approval.operator_ref, approval.mentor_ref, approval.developer_ref)
    if len({item.sha256 for item in roles}) != 3:
        raise ValueError("Operator, mentor and developer references must be distinct receipts.")
    binding = authorization_digest(approval)
    for role, reference in zip(("operator", "mentor", "developer"), roles, strict=True):
        signoff = Signoff.model_validate_json(read_receipt(reference, directory))
        if (signoff.role != role or signoff.authorization_sha256 != binding
                or (role == "operator" and signoff.actor != approval.operator)):
            raise ValueError("A signoff does not bind its role, actor and exact authorization.")
    read_receipt(approval.scope_ref, directory)


def validity_end(approval, runtime):
    daily = (runtime.bounds[key].valid_until_utc for key in ("daily_requests", "daily_tokens") if key in runtime.bounds)
    return min(approval.expires_utc, runtime.quiet_until_utc, runtime.valid_until_utc, *daily)


def check_runway(approval, runtime, now, pending):
    required = timedelta(seconds=CALL_RUNWAY * pending + GAP * (pending - 1))
    end = validity_end(approval, runtime)
    if now + required > end or now >= end:
        raise ValueError("Authorization or quota evidence has insufficient remaining runway.")


def authorize(bundle, approval, directory, operator, now):
    calls = verified_calls(bundle)
    if approval.mode == "first_pair_only":
        calls = calls[:2]
    if (approval.plan_sha256 != PLAN_DIGEST or approval.allowed_payloads != {call.key: call.digest for call in calls}
            or operator != approval.operator or approval.max_attempts != len(calls)
            or approval.total_token_reservation != sum(call.reserve for call in calls)
            or approval.largest_minute_reservation != max(call.reserve for call in calls)):
        raise ValueError("Authorization does not bind the operator, exact sanitized calls and reservation limits.")
    if approval.quota_policy == "bounded_free_tier_diagnostic" and len(calls) != 2:
        raise ValueError("Uncertain quota may authorize only the initial matched pair.")
    if not is_utc(approval.not_before_utc, approval.expires_utc) or not (
        approval.not_before_utc <= now < approval.expires_utc <= approval.not_before_utc + timedelta(days=1)
    ):
        raise ValueError("Invalid UTC authorization timestamps.")
    verify_signoffs(approval, directory)
    return calls


def check_runtime(approval, runtime, directory, calls, now, *, allow_unknown_balances=False):
    if (runtime.authorization_sha256 != authorization_digest(approval) or runtime.operator != approval.operator
            or runtime.scope != approval.scope):
        raise ValueError("Runtime evidence does not match the signed authorization and account.")
    if not is_utc(runtime.reviewed_utc, runtime.valid_until_utc, runtime.quiet_since_utc, runtime.quiet_until_utc) or not (
        runtime.quiet_since_utc <= runtime.reviewed_utc <= now < runtime.valid_until_utc <= runtime.quiet_until_utc
    ):
        raise ValueError("Runtime evidence or quiet-window timestamps are invalid or stale.")
    check_runway(approval, runtime, now, len(calls))
    limits = runtime.ceilings
    minute_keys = ["minute_requests", "minute_tokens"]
    split_keys = ("minute_input_tokens", "minute_output_tokens")
    configured = [getattr(limits, name) is not None for name in split_keys]
    if runtime.split_token_limits == "present" and all(configured):
        minute_keys.extend(split_keys)
    elif runtime.split_token_limits != "absent" or any(configured):
        raise ValueError("Separate token ceilings conflict with the reviewed profile.")
    daily_demand = {"daily_requests": len(calls), "daily_tokens": sum(call.reserve for call in calls)}
    required = dict(daily_demand)
    required.update(zip(minute_keys, calls[0].minute_requirements, strict=False))
    if not runtime.bounds.keys() <= required.keys():
        raise ValueError("Quota evidence contains a measure outside the reviewed profile.")
    references = [runtime.limits_ref, runtime.quiet_ref]
    if approval.quota_policy == "bounded_free_tier_diagnostic":
        coverage = runtime.usage_covered_through_utc
        if (runtime.diagnostic_review_ref is None or not is_utc(coverage)
                or not runtime.quiet_since_utc <= coverage <= runtime.reviewed_utc
                or runtime.reviewed_utc - runtime.quiet_since_utc < timedelta(minutes=15)):
            raise ValueError("Bounded diagnostic requires reviewed usage coverage and a quiet period covering dashboard lag.")
        references.append(runtime.diagnostic_review_ref)
    elif not allow_unknown_balances and runtime.bounds.keys() != required.keys():
        raise ValueError("This authorization requires evidence of headroom for every relevant quota measure.")
    for reference in references:
        read_receipt(reference, directory)
    max_minute = zip(minute_keys, map(max, zip(*(call.minute_requirements for call in calls))), strict=False)
    if any(getattr(limits, name) < demand for name, demand in [*max_minute, *daily_demand.items()]):
        raise ValueError("Configured ceilings cannot accommodate the authorized diagnostic.")
    if not first_minute_valid(runtime, now):
        raise ValueError("Initial minute evidence lacks runway for dispatch.")
    balances = {}
    for name, bound in runtime.bounds.items():
        read_receipt(bound.receipt, directory)
        balance = bound.remaining(runtime.reviewed_utc, runtime.quiet_since_utc, getattr(limits, name))
        if balance < required[name]:
            raise ValueError("Observed quota cannot cover the authorized reservation.")
        balances[name] = balance
    return balances


def first_minute_valid(runtime, now):
    return all(now + timedelta(seconds=CALL_RUNWAY) <= bound.valid_until_utc
               for key, bound in runtime.bounds.items() if key.startswith("minute_"))


def reset_seconds(value):
    if len(value) > 40:
        raise ValueError("Unrecognized rate-limit reset duration.")
    match = re.fullmatch(r"(?:(\d+)h)?(?:(\d+)m)?(?:(\d+(?:\.\d+)?)s)?(?:(\d+)ms)?", value)
    if match is None or not any(match.groups()):
        raise ValueError("Unrecognized rate-limit reset duration.")
    hours, minutes, seconds, millis = (float(part or 0) for part in match.groups())
    return hours * 3600 + minutes * 60 + seconds + millis / 1000


def check_headers(record, limits, pending):
    def unsigned(name):
        value = record["rate_limit_headers"][name]
        if not re.fullmatch(r"[0-9]{1,12}", value):
            raise ValueError("Invalid rate-limit counter.")
        return int(value)

    headers = record["rate_limit_headers"]
    remaining_requests = unsigned("x-ratelimit-remaining-requests")
    remaining_tokens = unsigned("x-ratelimit-remaining-tokens")
    if (unsigned("x-ratelimit-limit-requests") != limits.daily_requests
            or unsigned("x-ratelimit-limit-tokens") != limits.minute_tokens
            or not 0 <= remaining_requests <= limits.daily_requests
            or not 0 <= remaining_tokens <= limits.minute_tokens
            or "retry-after" in headers):
        raise ValueError("Rate-limit headers contradict the reviewed limits.")
    # The reported durations concern RPD and TPM. A reset never grants reservation credit.
    reset_seconds(headers["x-ratelimit-reset-requests"])
    reset_seconds(headers["x-ratelimit-reset-tokens"])
    if pending and (remaining_requests < len(pending) or remaining_tokens < pending[0].reserve):
        raise ValueError("Reported balances cannot cover the remaining requests or next minute reservation.")
    return remaining_requests


def usage_stop(record, call):
    if record.get("http_status") == 429:
        return "rate_limit"
    if reason := record.get("stop_reason"):
        return reason
    if record["classification"] in {"provider_failure", "validation_failure"}:
        return record.get("error", "invalid_response")
    usage = record.get("usage", {})
    prompt, completion, total = (usage.get(key) for key in ("prompt_tokens", "completion_tokens", "total_tokens"))
    if (any(type(value) is not int or value <= 0 for value in (prompt, completion, total))
            or prompt + completion != total):
        return "invalid_provider_usage"
    if record.get("returned_model") != "openai/gpt-oss-20b" or record.get("finish_reason") != "stop":
        return "unexpected_model_or_finish"
    if prompt + 1024 > 6500 or prompt > call.reserve - 1024 or completion > 1024 or total > call.reserve:
        return "measured_budget"
    return None


def execute(bundle, approval, runtime, directory, operator, ledger, evaluator, open_transport, *,
            now=lambda: datetime.now(timezone.utc), tick=monotonic, wait=sleep):
    calls = authorize(bundle, approval, directory, operator, now())
    return execute_bound(calls, bundle["plan"]["local_guards"], approval, runtime, directory, ledger,
                         evaluator, open_transport, now=now, tick=tick, wait=wait)


def execute_bound(calls, guards, approval, runtime, directory, ledger, evaluator, open_transport, *,
                  now=lambda: datetime.now(timezone.utc), tick=monotonic, wait=sleep, runtime_check=check_runtime):
    balances = runtime_check(approval, runtime, directory, calls, now())
    requests, tokens = balances.get("daily_requests"), balances.get("daily_tokens")
    if ledger.name != approval.ledger_name:
        raise ValueError("Use the exclusive sanitized pilot ledger for this plan.")
    attempts = validated = 0
    stopped = None
    with ledger.open("xb") as stream, ExitStack() as transport_stack:
        append_event(stream, {"kind": "plan", "plan_sha256": approval.plan_sha256, "mode": approval.mode,
                              "quota_policy": approval.quota_policy,
                              "runtime_quota_sha256": sha256(wire(runtime.model_dump(mode="json"))).hexdigest(),
                              "authorized_token_reservation": approval.total_token_reservation,
                              "authorized_attempts": len(calls), "starting_token_lower_bound": tokens,
                              "starting_request_lower_bound": requests})
        for key, guard in guards.items():
            append_event(stream, {"kind": "local_no_call", "key": key, **guard})
        # Revalidate fresh evidence after exclusive creation and before accessing credentials.
        try:
            runtime_check(approval, runtime, directory, calls, now())
            send = transport_stack.enter_context(open_transport(approval, stream))
        except (OSError, ValueError, GenerationError, httpx.HTTPError):
            stopped = "pre_transport_failure"
        else:
            for index, call in enumerate(calls):
                pending = len(calls) - index
                try:
                    before = now()
                    check_runway(approval, runtime, before, pending)
                    verify_signoffs(approval, directory)
                    if not attempts:
                        runtime_check(approval, runtime, directory, calls, before)
                    if ((tokens is not None and tokens < sum(item.reserve for item in calls[index:]))
                            or (requests is not None and requests < pending)):
                        raise ValueError("Insufficient remaining reservation.")
                except (OSError, ValueError):
                    stopped = "pre_dispatch_evidence_or_expiry"
                    break
                if index == 2:
                    append_event(stream, {"kind": "conditional_continuation",
                                          "verified_first_pair": validated == 2,
                                          "pending_reservations": sum(item.reserve for item in calls[index:]),
                                          "local_token_lower_bound": tokens})
                attempts += 1
                if requests is not None:
                    requests -= 1
                append_event(stream, {"kind": "request_started", "key": call.key, "wire_sha256": call.digest,
                                      "attempt": attempts, "reserved_tokens": call.reserve,
                                      "started_utc": now().isoformat()})
                started = tick()
                try:
                    dispatch_at = now()
                    check_runway(approval, runtime, dispatch_at, 1)
                    if index == 0 and not first_minute_valid(runtime, dispatch_at):
                        raise ValueError("Initial minute evidence expired before dispatch.")
                except ValueError:
                    record = {"kind": "response", "classification": "provider_failure",
                              "error": "pre_dispatch_evidence_or_expiry"}
                else:
                    try:
                        response = send(call.payload)
                    except httpx.HTTPError:
                        record = {"kind": "response", "classification": "provider_failure", "error": "transport_failure"}
                    except ValueError:
                        record = {"kind": "response", "classification": "provider_failure",
                                  "error": "transport_authorization_failed"}
                    else:
                        elapsed = (tick() - started) * 1000
                        record = evaluator(call, response, elapsed)
                        record.pop("provider_response", None)
                response_at = now()
                reason = usage_stop(record, call)
                usage = record.get("usage", {})
                total = usage.get("total_tokens")
                if response_at >= validity_end(approval, runtime):
                    reason = reason or "evidence_or_authorization_expired"
                if reason is None:
                    try:
                        observed_requests = check_headers(record, runtime.ceilings, calls[index + 1:])
                        # A later header can reduce a proven floor. It cannot raise it or create a TPD balance.
                        requests = observed_requests if requests is None else min(requests, observed_requests)
                    except (KeyError, TypeError, ValueError, OverflowError):
                        reason = "invalid_or_contradictory_quota_headers"
                charged = total if reason is None else max(call.reserve, total if type(total) is int else 0)
                if tokens is not None:
                    tokens -= charged
                append_event(stream, record | {"key": call.key, "charged_tokens": charged, "stop_reason": reason})
                if reason is not None:
                    stopped = reason
                    break
                validated += 1
                if attempts < len(calls):
                    # Measure from completion of the response and its checks, conservatively.
                    start_wait = tick()
                    wait(GAP)
                    if tick() - start_wait < GAP:
                        stopped = "pace_not_established"
                        break
        append_event(stream, {"kind": "finished", "attempts": attempts, "validated": validated,
                              "completed_pairs": validated // 2, "unattempted": len(calls) - attempts,
                              "remaining_local_token_lower_bound": tokens, "stop_reason": stopped})
    return stopped


def replay_evaluator():
    saved = SavedContexts()
    settings = load_config(BASELINE)[0].generation_settings

    def evaluate(call, response, elapsed):
        arm, case_id = call.key.split("/")
        fixed = comparison_case(saved, arm, case_id)
        first, second = call.prompt_estimates
        sizes = {"prompt_estimate_messages_schema": first, "prompt_estimate_full_wire": second,
                 "completion_reserve": 1024, "reserved_total": max(first, second) + 1024}
        return response_record(response, elapsed, {"sizes": sizes}, fixed, saved.sources, settings)
    return evaluate


@contextmanager
def groq_transport(approval, stream, *, bundle, runtime, directory, operator, now=lambda: datetime.now(timezone.utc)):
    calls = authorize(bundle, approval, directory, operator, now())
    with bound_transport(approval, stream, calls=calls, runtime=runtime, directory=directory, now=now) as send:
        yield send


@contextmanager
def bound_transport(approval, stream, *, calls, runtime, directory, now, runtime_check=check_runtime):
    runtime_check(approval, runtime, directory, calls, now())
    ledger = Path(stream.name)
    if stream.closed or ledger.name != approval.ledger_name:
        raise ValueError("Real transport requires the active sanitized ledger.")

    def read_ledger():
        return [json.loads(line) for line in ledger.read_bytes().splitlines()]

    entries = read_ledger()
    if (len(entries) != 9 or entries[0].get("plan_sha256") != approval.plan_sha256 or entries[0].get("mode") != approval.mode
            or any(entry["kind"] != "local_no_call" for entry in entries[1:])):
        raise ValueError("Real transport requires a fresh ledger with eight local guard records.")
    key = GroqGenerator().check_access()
    if not compare_digest(sha256(key.encode()).hexdigest(), approval.key_sha256):
        raise ValueError("The configured credential differs from the authorized key fingerprint.")
    with httpx.Client(transport=httpx.HTTPTransport(retries=0), trust_env=False, follow_redirects=False,
                      timeout=httpx.Timeout(15.0, connect=3.0)) as client:
        sent = 0

        def send(payload):
            nonlocal sent
            if sent >= len(calls) or sha256(payload).hexdigest() != calls[sent].digest:
                raise ValueError("Outbound bytes do not match the next authorized sanitized call.")
            latest = read_ledger()[-1]
            if (latest.get("kind"), latest.get("attempt"), latest.get("wire_sha256")) != (
                "request_started", sent + 1, calls[sent].digest,
            ):
                raise ValueError("Attempt has no durable sanitized ledger entry.")
            dispatch_at = now()
            check_runway(approval, runtime, dispatch_at, 1)
            if sent == 0 and not first_minute_valid(runtime, dispatch_at):
                raise ValueError("Initial minute evidence lacks runway for dispatch.")
            sent += 1
            return client.post(ENDPOINT, content=payload, headers={
                "Authorization": f"Bearer {key}", "Content-Type": "application/json",
            })
        yield send


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("preflight", "execute"))
    parser.add_argument("--operator", required=True)
    parser.add_argument("--approval", type=Path, required=True)
    parser.add_argument("--bundle", type=Path, required=True, help="Ignored output of prepare_sanitized_pilot.")
    parser.add_argument("--runtime-quota", type=Path, help="Fresh operator evidence, required for execute.")
    args = parser.parse_args(argv)
    try:
        approval_path = args.approval.resolve()
        bundle_path = args.bundle.resolve()
        if not all(path.is_relative_to(LOCAL_OUTPUT.resolve()) for path in (approval_path, bundle_path)):
            raise ValueError("The bundle, authorization and evidence belong in ignored data/processed storage.")
        approval = Authorization.model_validate_json(approval_path.read_bytes())
        bundle = json.loads(bundle_path.read_bytes())
        ledger = LOCAL_OUTPUT / LEDGER_NAME
        if ledger.exists():
            raise ValueError("This plan already has an attempt ledger. Restart and resume are forbidden.")
        calls = authorize(bundle, approval, approval_path.parent, args.operator, datetime.now(timezone.utc))
        if args.command == "execute" and args.runtime_quota is None:
            raise ValueError("Execution requires fresh operator runtime quota evidence.")
        evaluator = replay_evaluator() if args.command == "execute" else None
        runtime = None
        if args.runtime_quota is not None:
            runtime_path = args.runtime_quota.resolve()
            if runtime_path.parent != approval_path.parent:
                raise ValueError("Runtime quota evidence must be kept next to the approval and its receipts.")
            runtime = RuntimeQuota.model_validate_json(runtime_path.read_bytes())
            check_runtime(approval, runtime, approval_path.parent, calls, datetime.now(timezone.utc))
        if args.command == "preflight":
            scope = " and runtime evidence" if runtime is not None else " (runtime evidence still required)"
            print(f"Offline preflight verified {len(calls)} authorized payloads{scope}. No credentials used.")
            return 0
        transport = partial(groq_transport, bundle=bundle, runtime=runtime, directory=approval_path.parent,
                            operator=args.operator)
        stopped = execute(bundle, approval, runtime, approval_path.parent, args.operator, ledger, evaluator, transport)
    except ValidationError:
        parser.exit(1, "Invalid authorization record. No authorization values were logged.\n")
    except (OSError, ValueError, GenerationError) as exc:
        parser.exit(1, f"{exc}\n")
    if stopped:
        parser.exit(2, f"Sanitized pilot stopped ({stopped}). Inspect the local ledger.\n")
    print("Sanitized pilot completed the authorized attempt count.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
