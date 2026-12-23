"""Bounded A/F simulations with real offline validators and synthetic provider I/O."""

from contextlib import contextmanager
from dataclasses import replace
from datetime import timedelta
from functools import partial
from hashlib import sha256
import json

import httpx
import pytest
from pydantic import ValidationError

from apps.api.tests.test_sanitized_pilot_runner import Clock, ledger_events, receipt
from scripts import run_phase10_3_comparison as phase
from scripts.evaluation.hosted_readiness import wire


@pytest.fixture(scope="module")
def comparison():
    plan = json.loads(phase.MANIFEST.read_bytes())
    saved = phase.SavedContexts()
    settings = phase.load_config(phase.BASELINE)[0].generation_settings
    calls = []
    for key in phase.CALL_ORDER:
        arm, case_id = key.split("/")
        fixed = phase.fixed_case(saved, "A", case_id) if arm == "A" else phase.comparison_case(saved, "F", case_id)
        with pytest.raises(phase.RequestCaptured) as captured:
            phase.run_arm(fixed, arm, saved.sources, phase.CaptureRequest(), settings)
        payload = wire(captured.value.body)
        meta = plan["eligible_payloads"][key]
        assert sha256(payload).hexdigest() == meta["wire_sha256"]
        sizes = meta["sizes"]
        calls.append(phase.bounded.Call(key, meta["wire_sha256"], payload,
                                        (sizes["prompt_estimate_messages_schema"], sizes["prompt_estimate_full_wire"]),
                                        sizes["reserved_total"] + phase.RATE_MARGIN))
    replay_saved, settings, fixed, local = phase.replay_inputs(plan, calls)
    return plan, tuple(calls), partial(phase.evaluate_response, replay_saved, settings, fixed), (replay_saved, fixed, local)


@pytest.fixture
def authority(comparison, tmp_path):
    _, calls, _, _ = comparison
    now = Clock.wall
    scope = {"provider": "groq", "model": "openai/gpt-oss-20b", "organization": "fixture", "project": "fixture", "tier": "free"}
    raw = dict(decision="developer_and_mentor_approved", plan_sha256=phase.PLAN_DIGEST,
               allowed_payloads={call.key: call.digest for call in calls}, execution_order=phase.CALL_ORDER,
               mode="conditional_full", quota_policy="evidence_required", max_attempts=12,
               total_token_reservation=48495, largest_minute_reservation=5005,
               completion_cap=1024, minimum_gap_seconds=65, stop_policy="stop_on_first_failure_v2",
               operator="fixture", scope=scope, scope_ref=receipt(tmp_path, "scope"), key_sha256="0" * 64,
               not_before_utc=now, expires_utc=now + timedelta(minutes=20), ledger_name=phase.LEDGER_NAME)
    for role in ("operator", "mentor", "developer"):
        raw[f"{role}_ref"] = receipt(tmp_path, role)
    digest = phase.bounded.authorization_digest(phase.Authorization.model_validate(raw))
    for role in ("operator", "mentor", "developer"):
        ref = raw[f"{role}_ref"]
        data = wire(dict(role=role, actor="fixture" if role == "operator" else role,
                         decision="approve_sanitized_execution", authorization_sha256=digest))
        (tmp_path / ref["filename"]).write_bytes(data)
        ref["sha256"] = sha256(data).hexdigest()
    bound = {name: dict(method="provider_remaining", observed_utc=now, value=value,
                        valid_until_utc=now + timedelta(seconds=50) if name.startswith("minute") else raw["expires_utc"],
                        receipt=receipt(tmp_path, name))
             for name, value in dict(daily_requests=12, daily_tokens=48495, minute_requests=2, minute_tokens=8000).items()}
    runtime = phase.bounded.RuntimeQuota.model_validate(dict(
        authorization_sha256=digest, operator="fixture", scope=scope, reviewed_utc=now,
        valid_until_utc=raw["expires_utc"], quiet_since_utc=now-timedelta(minutes=20), quiet_until_utc=raw["expires_utc"],
        quiet_ref=receipt(tmp_path, "quiet"), limits_ref=receipt(tmp_path, "limits"), split_token_limits="absent",
        ceilings=dict(daily_requests=100, daily_tokens=200000, minute_requests=10, minute_tokens=8000), bounds=bound,
    ))
    return phase.Authorization.model_validate(raw), runtime


def simulated_response(call, failure=None):
    arm = call.key[0]
    user = json.loads(json.loads(call.payload)["messages"][1]["content"])
    if arm == "A":
        citation = "S999" if failure == "unknown" else user["evidence"][0]["id"]
        answer = {"status": "answered", "answer": f"Synthetic statement [{citation}]", "citation_ids": [citation]}
    elif call.key.endswith("DD03") or failure == "unknown":
        excerpt = 99999 if failure == "unknown" else int(next(iter(user["sources"][0]["excerpts"])))
        answer = {"disposition": "respond", "selections": [{"part_id": "P1", "excerpt_id": excerpt}], "missing_parts": []}
    else:
        answer = {"disposition": "clarify", "selections": [], "missing_parts": ["P1"]}
    prompt, completion = (5500 if failure == "budget" else 800), (1025 if failure == "cap" else 30)
    headers = {"x-ratelimit-limit-requests": "100", "x-ratelimit-remaining-requests": "50",
               "x-ratelimit-reset-requests": "10m", "x-ratelimit-limit-tokens": "8000",
               "x-ratelimit-remaining-tokens": "6000", "x-ratelimit-reset-tokens": "7s"}
    if failure == "headers":
        headers.pop("x-ratelimit-remaining-tokens")
    if failure == "low_next_quota":
        headers["x-ratelimit-remaining-tokens"] = "10"
    return httpx.Response(429 if failure == "429" else 200, headers=headers, json={
        "model": "other" if failure == "model" else "openai/gpt-oss-20b",
        "choices": [{"finish_reason": "length" if failure == "finish" else "stop",
                     "message": {"content": "{}" if failure == "schema" else json.dumps(answer)}}],
        "usage": {"prompt_tokens": prompt, "completion_tokens": completion, "total_tokens": prompt + completion},
    })


def simulate(comparison, authority, directory, fault=None, index=0, apply=None):
    plan, calls, evaluator, _ = comparison
    approval, quota = authority
    clock, sent = Clock(), []
    ledger = directory / phase.LEDGER_NAME

    @contextmanager
    def transport(approval, stream):
        def send(payload):
            assert ledger_events(ledger)[-1]["wire_sha256"] == sha256(payload).hexdigest()
            call = calls[len(sent)]
            sent.append(clock.tick())
            clock.sleep(2)
            failure = fault if len(sent) == index + 1 else None
            if failure == "expiry":
                clock.sleep(1250)
            if failure == "timeout":
                raise httpx.ReadTimeout("synthetic timeout")
            return simulated_response(call, failure)
        yield send

    if apply:
        approval, quota = apply(approval, quota)
    result = phase.execute(plan, calls, approval, quota, directory, approval.operator, ledger, evaluator, transport,
                           now=clock.now, tick=clock.tick, wait=clock.sleep)
    return result, sent, ledger


def test_full_run_and_exclusive_ledger(comparison, authority, tmp_path):
    stop, sent, ledger = simulate(comparison, authority, tmp_path)
    assert stop is None and len(sent) == 12 and set(b-a for a, b in zip(sent, sent[1:])) == {67}
    events = ledger_events(ledger)
    outcome = phase.ledger_outcomes(events)
    assert outcome["terminal"]["completed_pairs"] == 6
    assert outcome["outcomes"]["A/P4-DD03"]["response"]["answer"]["citations"]
    assert outcome["outcomes"]["F/P4-DD03"]["response"]["answer"]["citations"]
    saved, inputs, local = comparison[3]
    destination = tmp_path / "review"
    phase.write_review(destination, ledger, comparison[1], saved, inputs, local)
    form = (destination / "paired-review.md").read_text(encoding="utf-8")
    assert "Synthetic statement" in form and "including uncited text" in form and "A/P4-DD03" not in form
    with pytest.raises(FileExistsError):
        simulate(comparison, authority, tmp_path)
    assert ledger_events(ledger) == events


@pytest.mark.parametrize("fault,index", [
    ("unknown", 0), ("unknown", 1), ("429", 1), ("timeout", 0), ("expiry", 0), ("cap", 0),
    ("budget", 0), ("schema", 0), ("model", 0), ("finish", 0), ("headers", 0),
])
def test_stop_keeps_all_outcomes(comparison, authority, tmp_path, fault, index):
    stop, sent, ledger = simulate(comparison, authority, tmp_path, fault, index)
    assert stop and len(sent) == index + 1
    outcomes = phase.ledger_outcomes(ledger_events(ledger))["outcomes"]
    assert list(row["state"] for row in outcomes.values()) == (
        ["validated"] * index + ["failed"] + ["unattempted"] * (11 - index)
    )


@pytest.mark.parametrize("issue", ["signoff", "scope", "quota", "missing_quota", "order", "hash", "expired"])
def test_invalid_preflight_creates_no_ledger(comparison, authority, tmp_path, issue):
    def mutate(a, q):
        if issue == "signoff":
            (tmp_path / a.mentor_ref.filename).unlink()
        if issue == "scope":
            q = q.model_copy(update={"scope": q.scope.model_copy(update={"project": "wrong"})})
        if issue in ("quota", "missing_quota"):
            bounds = dict(q.bounds)
            old = bounds.pop("daily_tokens")
            if issue == "quota":
                bounds["daily_tokens"] = old.model_copy(update={"value": 48494})
            q = q.model_copy(update={"bounds": bounds})
        if issue == "order":
            a = a.model_copy(update={"execution_order": tuple(reversed(a.execution_order))})
        if issue == "hash":
            a = a.model_copy(update={"allowed_payloads": {}})
        if issue == "expired":
            a = a.model_copy(update={"expires_utc": Clock.wall})
        return a, q

    with pytest.raises((ValueError, OSError)):
        simulate(comparison, authority, tmp_path, apply=mutate)
    assert not (tmp_path / phase.LEDGER_NAME).exists()


def test_historical_and_partial_authorizations_do_not_validate(authority):
    approval, _ = authority
    old = approval.model_dump(exclude={"execution_order"}) | {
        "plan_sha256": phase.bounded.PLAN_DIGEST, "ledger_name": phase.bounded.LEDGER_NAME,
    }
    for changes in (old, approval.model_dump() | {"max_attempts": 2}, approval.model_dump() | {"completion_cap": 1025}):
        with pytest.raises(ValidationError):
            phase.Authorization.model_validate(changes)


def test_in_memory_tampering_and_wrong_plan_are_rejected(comparison, authority, tmp_path):
    plan, calls, _, _ = comparison
    approval, _ = authority
    tampered = (replace(calls[0], payload=calls[0].payload + b" "), *calls[1:])
    with pytest.raises(ValueError, match="outbound"):
        phase.authorize(tampered, approval, tmp_path, approval.operator, Clock.wall)
    with pytest.raises(ValueError, match="order"):
        phase.authorize(tuple(reversed(calls)), approval, tmp_path, approval.operator, Clock.wall)
    with pytest.raises(ValueError, match="exact pinned plan"):
        phase.execute(plan | {"local_outcomes": {}}, calls, approval, authority[1], tmp_path, approval.operator,
                      tmp_path / phase.LEDGER_NAME, None, None)


def test_interrupted_attempt_is_never_reported_as_unattempted():
    report = phase.ledger_outcomes([
        {"kind": "plan", "plan_sha256": phase.PLAN_DIGEST},
        {"kind": "request_started", "key": phase.CALL_ORDER[0]},
    ])
    assert report["terminal"] is None
    assert report["outcomes"][phase.CALL_ORDER[0]]["state"] == "attempted_without_recorded_response"
    assert report["outcomes"][phase.CALL_ORDER[1]]["state"] == "unattempted"


@pytest.mark.parametrize("fault,expected_attempts", [(None, 12), ("429", 1), ("low_next_quota", 1)])
def test_bounded_full_diagnostic_uses_unknown_balances(comparison, authority, tmp_path, fault, expected_attempts):
    approval, runtime = authority
    raw = approval.model_dump() | {"quota_policy": phase.BOUNDED_POLICY}
    digest = phase.bounded.authorization_digest(phase.Authorization.model_validate(raw))
    for role in ("operator", "mentor", "developer"):
        ref = raw[role + "_ref"]
        path = tmp_path / ref["filename"]
        data = wire(json.loads(path.read_bytes()) | {"authorization_sha256": digest})
        path.write_bytes(data)
        ref["sha256"] = sha256(data).hexdigest()
    approval = phase.Authorization.model_validate(raw)
    separate_review = receipt(tmp_path, "bounded-review")
    runtime = phase.bounded.RuntimeQuota.model_validate(runtime.model_dump() | {
        "authorization_sha256": digest, "bounds": {}, "diagnostic_review_ref": separate_review,
    })
    no_review = runtime.model_copy(update={"diagnostic_review_ref": None})
    with pytest.raises(ValueError, match="usage review"):
        simulate(comparison, (approval, no_review), tmp_path)
    too_short = runtime.model_copy(update={"quiet_since_utc": runtime.reviewed_utc - timedelta(minutes=14)})
    with pytest.raises(ValueError, match="confirmed quiet"):
        simulate(comparison, (approval, too_short), tmp_path)
    stop, sent, ledger = simulate(comparison, (approval, runtime), tmp_path, fault)
    assert len(sent) == expected_attempts
    assert (stop is None) == (fault is None)
    start = ledger_events(ledger)[0]
    assert start["starting_request_lower_bound"] is None and start["starting_token_lower_bound"] is None
    with pytest.raises(ValidationError):
        phase.bounded.Authorization.model_validate(raw | {"ledger_name": phase.bounded.LEDGER_NAME})
