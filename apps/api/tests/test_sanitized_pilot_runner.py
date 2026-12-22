"""Use exact sanitized bytes, injected responses and a fake clock without provider I/O."""

from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json

import httpx
import pytest

from scripts import run_sanitized_pilot as runner
from scripts.evaluation.compact_readiness import run_comparison_case
from scripts.evaluation.hosted_readiness import CaptureRequest, RequestCaptured
from scripts.prepare_sanitized_pilot import inspect_payload


@pytest.fixture(scope="module")
def bundle():
    manifest = json.loads(runner.MANIFEST.read_bytes())
    saved = runner.SavedContexts()
    settings = runner.load_config(runner.BASELINE)[0].generation_settings
    raw_notes = {doc.verification_notes for doc, _ in saved.corpus.documents.values() if doc.verification_notes}
    payloads, inspections = {}, {}
    for row in manifest["calls"]:
        key = row["key"]
        fixed = runner.comparison_case(saved, *key.split("/"))
        with pytest.raises(RequestCaptured) as captured:
            run_comparison_case(fixed, saved.sources, CaptureRequest(), settings)
        payloads[key] = captured.value.body
        inspections[key] = inspect_payload(payloads[key], raw_notes)
    return {"plan": manifest, "plan_sha256": runner.PLAN_DIGEST, "payloads": payloads, "inspections": inspections}


@pytest.fixture(scope="module")
def evaluator():
    return runner.replay_evaluator()


class Clock:
    wall = datetime(2026, 12, 22, 10, 0, 1, tzinfo=timezone.utc)
    elapsed = 0

    def now(self):
        return self.wall + timedelta(seconds=self.elapsed)

    def tick(self):
        return self.elapsed

    def sleep(self, seconds):
        self.elapsed += seconds


@pytest.fixture
def authorization(bundle, tmp_path):
    scope = {"provider": "groq", "model": "openai/gpt-oss-20b", "organization": "synthetic-org",
             "project": "synthetic-project", "tier": "free"}

    return {"decision": "developer_and_mentor_approved", "plan_sha256": runner.PLAN_DIGEST,
            "allowed_payloads": {row["key"]: row["wire_sha256"] for row in bundle["plan"]["calls"]},
            "mode": "conditional_full", "quota_policy": "evidence_required", "operator": "fixture-operator",
            "max_attempts": 12, "total_token_reservation": 58010, "largest_minute_reservation": 5691,
            "minimum_gap_seconds": 65, "completion_cap": 1024, "stop_policy": "stop_on_first_failure_v2",
            "operator_ref": receipt(tmp_path, "operator"), "mentor_ref": receipt(tmp_path, "mentor"),
            "developer_ref": receipt(tmp_path, "developer"), "scope": scope,
            "scope_ref": receipt(tmp_path, "scope"), "key_sha256": "0" * 64,
            "not_before_utc": Clock.wall - timedelta(hours=1),
            "expires_utc": Clock.wall + timedelta(minutes=20), "ledger_name": runner.LEDGER_NAME}


def receipt(directory, name):
    data = f"Only an offline fixture for {name}.".encode()
    filename = name + ".txt"
    (directory / filename).write_bytes(data)
    return {"filename": filename, "sha256": sha256(data).hexdigest()}


@pytest.fixture
def runtime_quota(authorization, tmp_path):
    def bound(name, value, valid_for):
        return {"method": "provider_remaining", "observed_utc": Clock.wall,
                "valid_until_utc": Clock.wall + valid_for, "value": value, "receipt": receipt(tmp_path, name)}

    daily, minute = timedelta(minutes=20), timedelta(seconds=55)
    return {"operator": authorization["operator"], "scope": authorization["scope"].copy(),
            "reviewed_utc": Clock.wall, "valid_until_utc": Clock.wall + daily,
            "quiet_since_utc": Clock.wall - timedelta(minutes=16), "quiet_until_utc": Clock.wall + daily,
            "quiet_ref": receipt(tmp_path, "quiet"), "limits_ref": receipt(tmp_path, "limits"),
            "split_token_limits": "absent", "ceilings": {"daily_requests": 100, "daily_tokens": 200000,
                                                       "minute_requests": 10, "minute_tokens": 8000},
            "bounds": {"daily_requests": bound("daily-requests", 12, daily),
                       "daily_tokens": bound("daily-tokens", 58010, daily),
                       "minute_requests": bound("minute-requests", 10, minute),
                       "minute_tokens": bound("minute-tokens", 8000, minute)}}


def ledger_events(ledger):
    return [json.loads(line) for line in ledger.read_bytes().splitlines()]


def synthetic_signoffs(authorization, directory):
    binding = runner.authorization_digest(runner.Authorization.model_validate(authorization))
    for role in ("operator", "mentor", "developer"):
        reference = authorization[role + "_ref"]
        data = json.dumps({"role": role, "actor": authorization["operator"] if role == "operator" else f"fixture-{role}",
                           "decision": "approve_sanitized_execution", "authorization_sha256": binding}).encode()
        (directory / reference["filename"]).write_bytes(data)
        reference["sha256"] = sha256(data).hexdigest()
    return runner.Authorization.model_validate(authorization)


def runtime_for(auth, runtime):
    return runner.RuntimeQuota.model_validate(runtime | {"authorization_sha256": runner.authorization_digest(auth)})


def first_pair(authorization):
    return authorization | {"mode": "first_pair_only", "max_attempts": 2, "total_token_reservation": 6065,
                            "largest_minute_reservation": 3222,
                            "allowed_payloads": dict(list(authorization["allowed_payloads"].items())[:2])}


def simulation(bundle, auth, runtime, directory, evaluator, *, failure=None, clock=None):
    clock = clock or Clock()
    ledger = directory / runner.LEDGER_NAME
    calls = []

    @contextmanager
    def transport(approved, stream):
        assert approved is auth and ledger.exists() and stream.name == str(ledger)

        def send(payload):
            index = len(calls)
            row = bundle["plan"]["calls"][index]
            assert sha256(payload).hexdigest() == row["wire_sha256"]
            assert ledger_events(ledger)[-1]["kind"] == "request_started"
            calls.append(clock.tick())
            clock.sleep(2)
            if failure == "expiry":
                clock.sleep(1200)
            if failure == "timeout":
                raise httpx.ReadTimeout("synthetic timeout")
            # A counter can rise after replenishment or fall by more than this pilot's single dispatch.
            headers = {"x-ratelimit-limit-requests": "100",
                       "x-ratelimit-remaining-requests": str((76, 81, 78)[index % 3]),
                       "x-ratelimit-reset-requests": ("2m59.56s", "7s", "3h")[index % 3],
                       "x-ratelimit-limit-tokens": "8000", "x-ratelimit-remaining-tokens": "6950",
                       "x-ratelimit-reset-tokens": ("58s", "1m4s", "0s")[index % 3]}
            if failure == "bad_headers":
                headers["x-ratelimit-reset-tokens"] = "unknown"
            if failure == "missing_headers":
                del headers["x-ratelimit-remaining-tokens"]
            if failure == "changed_limit":
                headers["x-ratelimit-limit-tokens"] = "9000"
            if failure == "low_next_tokens":
                headers["x-ratelimit-remaining-tokens"] = "100"
            if failure == "low_pending_requests":
                headers["x-ratelimit-remaining-requests"] = "1"
            if failure == "429":
                return httpx.Response(429, headers=headers)
            content = ({"status": "insufficient_evidence", "answer": "", "citation_ids": []}
                       if row["key"].startswith("D/") else
                       {"disposition": "respond", "selections": [], "missing_parts": ["P1"]})
            response = {"model": "other-model" if failure == "model" else "openai/gpt-oss-20b",
                        "choices": [{"finish_reason": "length" if failure == "finish" else "stop",
                                     "message": {"content": "{}" if failure == "schema" else json.dumps(content)}}],
                        "usage": {"prompt_tokens": 5000 if failure == "budget" else 1000,
                                  "completion_tokens": 50, "total_tokens": 5050 if failure == "budget" else 1050}}
            if failure == "missing_usage":
                del response["usage"]
            if failure == "contradictory_usage":
                response["usage"]["total_tokens"] = 0
            return httpx.Response(200, json=response, headers=headers)
        yield send

    stopped = runner.execute(bundle, auth, runtime, directory, auth.operator, ledger, evaluator, transport,
                             now=clock.now, tick=clock.tick, wait=clock.sleep)
    return stopped, calls, ledger_events(ledger)


@pytest.mark.parametrize("mode,count,budget", [("first_pair_only", 2, 6065), ("conditional_full", 12, 58010)])
def test_approved_attempt_count_and_single_reservation_margin(bundle, authorization, runtime_quota, tmp_path, evaluator,
                                                               mode, count, budget):
    auth = synthetic_signoffs(first_pair(authorization) if mode == "first_pair_only" else authorization, tmp_path)
    runtime_quota["bounds"]["daily_requests"]["value"] = count
    runtime_quota["bounds"]["daily_tokens"]["value"] = budget
    stopped, starts, records = simulation(bundle, auth, runtime_for(auth, runtime_quota), tmp_path, evaluator)
    assert stopped is None and starts == [67 * i for i in range(count)]
    assert sum(r["kind"] == "local_no_call" for r in records) == 8
    assert sum(r["kind"] == "conditional_continuation" for r in records) == (count == 12)
    assert [r["charged_tokens"] for r in records if r["kind"] == "response"] == [1050] * count
    assert records[-1] == {"kind": "finished", "attempts": count, "validated": count,
                           "completed_pairs": count // 2, "unattempted": 0,
                           "remaining_local_token_lower_bound": budget - 1050 * count, "stop_reason": None}


@pytest.mark.parametrize(("failure", "reason"), [
    ("expiry", "evidence_or_authorization_expired"), ("model", "unexpected_returned_model"),
    ("missing_usage", "invalid_accounting_or_model"), ("contradictory_usage", "invalid_accounting_or_model"),
    ("budget", "measured_budget"), ("schema", "response_schema"), ("finish", "invalid_model_output"),
    ("timeout", "transport_failure"), ("429", "rate_limit"),
    ("bad_headers", "invalid_or_contradictory_quota_headers"),
    ("missing_headers", "invalid_or_contradictory_quota_headers"),
    ("changed_limit", "invalid_or_contradictory_quota_headers"),
    ("low_next_tokens", "invalid_or_contradictory_quota_headers"),
    ("low_pending_requests", "invalid_or_contradictory_quota_headers"),
])
def test_failures_cost_one_attempt_and_never_retry(bundle, authorization, runtime_quota, tmp_path, evaluator,
                                                   failure, reason):
    auth = synthetic_signoffs(authorization, tmp_path)
    runtime = runtime_for(auth, runtime_quota)
    stopped, starts, records = simulation(bundle, auth, runtime, tmp_path, evaluator, failure=failure)
    assert stopped == reason and starts == [0]
    assert records[-2]["charged_tokens"] >= 3222
    assert records[-1]["attempts"] == 1 and records[-1]["unattempted"] == 11
    with pytest.raises(FileExistsError):
        simulation(bundle, auth, runtime, tmp_path, evaluator)


@pytest.mark.parametrize("defect", ["stale", "insufficient", "ceiling_only", "unreconciled", "missing_reference",
                                    "scope", "operator", "digest", "payload", "envelope", "runtime_binding"])
def test_invalid_preflight_never_opens_transport(bundle, authorization, runtime_quota, tmp_path, evaluator, defect):
    bundle = deepcopy(bundle)
    quota = runtime_quota["bounds"]
    if defect == "stale":
        quota["minute_tokens"]["valid_until_utc"] = Clock.wall
    elif defect == "insufficient":
        quota["daily_tokens"]["value"] = 58009
    elif defect == "ceiling_only":
        quota["daily_tokens"]["method"] = "configured_limit"
    elif defect == "unreconciled":
        quota["daily_tokens"]["method"] = "reconciled_provider_usage"
    elif defect == "missing_reference":
        (tmp_path / "daily-tokens.txt").unlink()
    elif defect == "scope":
        runtime_quota["scope"]["project"] = "other-project"
    elif defect == "operator":
        authorization["operator"] = "other-operator"
    elif defect == "digest":
        authorization["plan_sha256"] = "1" * 64
    elif defect == "payload":
        bundle["payloads"]["D/P4-DD02"]["messages"][1]["content"] = "{}"
    elif defect == "envelope":
        bundle["plan"]["application_budget"] += 1
    with pytest.raises((ValueError, FileNotFoundError)):
        auth = synthetic_signoffs(authorization, tmp_path)
        runtime = runtime_for(auth, runtime_quota)
        if defect == "runtime_binding":
            runtime.authorization_sha256 = "1" * 64
        runner.execute(bundle, auth, runtime, tmp_path, "fixture-operator", tmp_path / runner.LEDGER_NAME,
                       evaluator, lambda *_: pytest.fail("transport or credentials accessed"), now=Clock().now)
    assert not (tmp_path / runner.LEDGER_NAME).exists()


def test_reconciled_usage_requires_full_confirmed_window(bundle, authorization, runtime_quota, tmp_path):
    daily = runtime_quota["bounds"]["daily_tokens"]
    start = Clock.wall - timedelta(hours=7, minutes=23)
    daily.update(method="reconciled_provider_usage", value=200000 - 58010,
                 window_start_utc=start, covered_from_utc=start, covered_through_utc=daily["observed_utc"])
    auth = synthetic_signoffs(authorization, tmp_path)
    calls = runner.authorize(bundle, auth, tmp_path, auth.operator, Clock().now())
    balances = runner.check_runtime(auth, runtime_for(auth, runtime_quota), tmp_path, calls, Clock().now())
    assert balances["daily_tokens"] == 58010
    daily["covered_from_utc"] += timedelta(seconds=1)
    with pytest.raises(ValueError, match="reconciliation"):
        runner.check_runtime(auth, runtime_for(auth, runtime_quota), tmp_path, calls, Clock().now())


def test_a_changed_authorization_cannot_reuse_role_signoffs(bundle, authorization, tmp_path):
    auth = synthetic_signoffs(authorization, tmp_path)
    authorization["key_sha256"] = "1" * 64
    with pytest.raises(ValueError, match="signoff"):
        runner.authorize(bundle, runner.Authorization.model_validate(authorization), tmp_path,
                         auth.operator, Clock().now())


@pytest.mark.parametrize("expiry", ["authorization", "runtime_evidence"])
def test_conditional_run_stops_before_pair_two_if_window_expires(bundle, authorization, runtime_quota, tmp_path,
                                                                evaluator, expiry):
    if expiry == "runtime_evidence":
        runtime_quota["valid_until_utc"] = Clock.wall + timedelta(seconds=1060)

    class ExpiringClock(Clock):
        def sleep(self, seconds):
            jump = 1050 if expiry == "runtime_evidence" else 1200
            super().sleep(jump if seconds == 65 and self.elapsed > 60 else seconds)

    auth = synthetic_signoffs(authorization, tmp_path)
    stopped, starts, records = simulation(bundle, auth, runtime_for(auth, runtime_quota), tmp_path, evaluator,
                                          clock=ExpiringClock())
    assert stopped == "pre_dispatch_evidence_or_expiry" and starts == [0, 67]
    assert all(r["kind"] != "conditional_continuation" for r in records)
    assert records[-1]["completed_pairs"] == 1 and records[-1]["unattempted"] == 10


def test_mismatched_key_fingerprint_cannot_create_real_transport(bundle, authorization, runtime_quota, tmp_path,
                                                               monkeypatch):
    auth = synthetic_signoffs(authorization, tmp_path)
    monkeypatch.setattr(runner.GroqGenerator, "check_access", lambda _: "synthetic-unmatched-key")
    monkeypatch.setattr(runner.httpx, "HTTPTransport", lambda **_: pytest.fail("real transport opened"))
    with (tmp_path / runner.LEDGER_NAME).open("xb") as stream:
        runner.append_event(stream, {"kind": "plan", "plan_sha256": runner.PLAN_DIGEST, "mode": auth.mode})
        for _ in range(8):
            runner.append_event(stream, {"kind": "local_no_call"})
        with pytest.raises(ValueError, match="fingerprint"):
            with runner.groq_transport(auth, stream, bundle=bundle, runtime=runtime_for(auth, runtime_quota),
                                       directory=tmp_path,
                                       operator=auth.operator, now=Clock().now):
                pytest.fail("credential mismatch reached transport")


def test_transport_adapter_rejects_nonallowlisted_bytes_and_unsaved_attempt(bundle, authorization, runtime_quota, tmp_path,
                                                                           monkeypatch):
    key = "synthetic-bound-key"
    authorization["key_sha256"] = sha256(key.encode()).hexdigest()
    auth = synthetic_signoffs(authorization, tmp_path)
    posted = []

    def reply(request):
        posted.append(request.content)
        return httpx.Response(200)

    monkeypatch.setattr(runner.GroqGenerator, "check_access", lambda _: key)
    monkeypatch.setattr(runner.httpx, "HTTPTransport", lambda retries: httpx.MockTransport(reply))
    intended = runner.verified_calls(bundle)[0]
    with (tmp_path / runner.LEDGER_NAME).open("xb") as stream:
        runner.append_event(stream, {"kind": "plan", "plan_sha256": runner.PLAN_DIGEST, "mode": auth.mode})
        for _ in range(8):
            runner.append_event(stream, {"kind": "local_no_call"})
        with runner.groq_transport(auth, stream, bundle=bundle, runtime=runtime_for(auth, runtime_quota), directory=tmp_path,
                                   operator=auth.operator, now=Clock().now) as send:
            with pytest.raises(ValueError, match="durable"):
                send(intended.payload)
            runner.append_event(stream, {"kind": "request_started", "attempt": 1, "wire_sha256": intended.digest})
            with pytest.raises(ValueError, match="Outbound bytes"):
                send(b'{"verification_notes":"synthetic legacy metadata"}')
            send(intended.payload)
            with pytest.raises(ValueError, match="Outbound bytes"):
                send(intended.payload)
    assert posted == [intended.payload]


def test_minute_evidence_refreshes_after_delay_without_resigning(bundle, authorization, runtime_quota, tmp_path,
                                                                evaluator):
    auth = synthetic_signoffs(authorization, tmp_path)
    signoffs = {ref.filename: (tmp_path / ref.filename).read_bytes()
                for ref in (auth.operator_ref, auth.mentor_ref, auth.developer_ref)}
    clock = Clock()
    runner.authorize(bundle, auth, tmp_path, auth.operator, clock.now())
    clock.sleep(120)
    calls = runner.authorize(bundle, auth, tmp_path, auth.operator, clock.now())
    with pytest.raises(ValueError, match="Initial minute"):
        runner.check_runtime(auth, runtime_for(auth, runtime_quota), tmp_path, calls, clock.now())
    runtime_quota["reviewed_utc"] = clock.now()
    for name in ("minute_requests", "minute_tokens"):
        runtime_quota["bounds"][name].update(observed_utc=clock.now(), valid_until_utc=clock.now() + timedelta(seconds=43),
                                             receipt=receipt(tmp_path, name + "-fresh"))
    stopped, starts, _ = simulation(bundle, auth, runtime_for(auth, runtime_quota), tmp_path, evaluator, clock=clock)
    assert stopped is None and starts == [120 + 67 * i for i in range(12)]
    assert all((tmp_path / filename).read_bytes() == raw for filename, raw in signoffs.items())


def test_explicit_bounded_pair_keeps_unknown_balances_null(bundle, authorization, runtime_quota, tmp_path, evaluator):
    auth = synthetic_signoffs(first_pair(authorization) | {"quota_policy": "bounded_free_tier_diagnostic"}, tmp_path)
    runtime_quota.update(bounds={}, diagnostic_review_ref=receipt(tmp_path, "diagnostic"),
                         usage_covered_through_utc=Clock.wall - timedelta(minutes=15))
    stopped, starts, records = simulation(bundle, auth, runtime_for(auth, runtime_quota), tmp_path, evaluator)
    assert stopped is None and starts == [0, 67]
    assert records[0]["starting_token_lower_bound"] is None and records[0]["starting_request_lower_bound"] is None
    assert records[0]["authorized_token_reservation"] == 6065
    assert records[-1]["remaining_local_token_lower_bound"] is None


@pytest.mark.parametrize("defect", ["full_mode", "missing_review", "delayed_unreconciled", "known_insufficient"])
def test_bounded_policy_does_not_authorize_full_or_override_bad_evidence(bundle, authorization, runtime_quota, tmp_path,
                                                                          defect):
    approved = (authorization if defect == "full_mode" else first_pair(authorization))
    auth = synthetic_signoffs(approved | {"quota_policy": "bounded_free_tier_diagnostic"}, tmp_path)
    runtime_quota.update(diagnostic_review_ref=receipt(tmp_path, "diagnostic"),
                         usage_covered_through_utc=Clock.wall - timedelta(minutes=15))
    if defect == "missing_review":
        runtime_quota["diagnostic_review_ref"] = None
    elif defect == "delayed_unreconciled":
        runtime_quota["usage_covered_through_utc"] = Clock.wall - timedelta(minutes=30)
    elif defect == "known_insufficient":
        runtime_quota["bounds"]["daily_tokens"]["value"] = 6064
    with pytest.raises(ValueError):
        calls = runner.authorize(bundle, auth, tmp_path, auth.operator, Clock().now())
        runner.check_runtime(auth, runtime_for(auth, runtime_quota), tmp_path, calls, Clock().now())
