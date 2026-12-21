"""Exercise the offline audit and pilot controls without provider access."""

from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from types import SimpleNamespace

import httpx
import pytest

from apps.api.app.answering.context import RESPONSE_SCHEMA
from apps.api.app.answering.contracts import GenerationSettings
from scripts import hosted_pilot as pilot
from scripts.evaluation.hosted_readiness import measures, request_body, schema_profile, wire
from scripts.evaluation.reliable_answer import CandidateDraft


@pytest.fixture
def plan_files(tmp_path):
    body = request_body([{"role": "system", "content": "Instructions"}, {"role": "user", "content": "café"}],
                        RESPONSE_SCHEMA, GenerationSettings())
    digest = sha256(wire(body)).hexdigest()
    row = {"arm": "A", "case_id": "P4-TEST", "payload": body, "wire_sha256": digest, "disposition": "eligible",
           "sizes": {"reserved_total": 3000, "completion_reserve": 1024, "prompt_estimate_full_wire": 1976,
                     "prompt_estimate_messages_schema": 1914}}
    return SimpleNamespace(
        row=row, key="A/P4-TEST", audit=tmp_path / "audit.json", plan=tmp_path / "plan.json",
        call={"key": "A/P4-TEST", "wire_sha256": digest, "reserved_total": 3000, "purpose": "Test fixture"},
    )


def write_plan(files, *, max_calls=1, no_call_guards=None):
    audit = {"rows": {files.key: files.row}, "application_budget": 6500}
    files.audit.write_bytes(wire(audit))
    plan = {"status": "proposed", "model": files.row["payload"]["model"],
            "audit_sha256": sha256(wire(audit)).hexdigest(), "max_calls": max_calls, "minimum_gap_seconds": 65,
            "estimated_prompt_tokens": 1976, "maximum_completion_tokens": 1024,
            "minimum_remaining_daily_tokens": 3512, "calls": [files.call], "no_call_guards": no_call_guards or {}}
    files.plan.write_bytes(wire(plan))
    return pilot.load_plan(files.plan, files.audit)


def test_request_estimates_account_for_unicode_schema_and_both_reserves(plan_files):
    body = plan_files.row["payload"]
    assert "café".encode() in wire(body)
    assert body["response_format"]["json_schema"]["strict"] is True
    counts = measures(body, "café", SimpleNamespace(encode_ordinary=lambda text: text.encode("utf-8")))
    assert counts["question_reserve"] == 3
    assert counts["framing_reserve"] == 512
    assert counts["wire_bytes"] == counts["full_wire_json_tokens"]
    assert counts["reserved_total"] == max(counts["prompt_estimate_full_wire"],
                                           counts["prompt_estimate_messages_schema"]) + 1024
    assert schema_profile(CandidateDraft.model_json_schema())["definitions"] == ["DraftClaim", "Selection"]
    with pytest.raises(ValueError, match="closed objects"):
        schema_profile(RESPONSE_SCHEMA | {"additionalProperties": True})


def test_plan_binds_audit_exact_payload_ceiling_and_guards(plan_files):
    plan, _, _ = write_plan(plan_files)
    assert plan.max_calls == 1
    plan_files.audit.write_bytes(plan_files.audit.read_bytes() + b" ")
    with pytest.raises(ValueError, match="audit does not match"):
        pilot.load_plan(plan_files.plan, plan_files.audit)
    with pytest.raises(ValueError, match="call ceiling"):
        write_plan(plan_files, max_calls=2)
    with pytest.raises(ValueError, match="guard overlap"):
        write_plan(plan_files, no_call_guards={plan_files.key: "guard"})
    plan_files.row["disposition"] = "over_budget"
    with pytest.raises(ValueError, match="ineligible"):
        write_plan(plan_files)
    plan_files.row["disposition"] = "eligible"
    plan_files.row["payload"]["messages"][1]["content"] = "changed"
    with pytest.raises(ValueError, match="differs from the audit"):
        write_plan(plan_files)


def test_approval_failures_stop_before_replay_or_credentials(plan_files, monkeypatch, tmp_path):
    plan, digest, rows = write_plan(plan_files)
    monkeypatch.setattr(pilot, "verify_replay", lambda *_: pytest.fail("replay started without approval"))
    monkeypatch.setattr(pilot.GroqGenerator, "check_access", lambda *_: pytest.fail("read credentials"))
    with pytest.raises(ValueError, match="separate developer and mentor approval"):
        pilot.execute(plan, digest, rows, None)
    now = datetime.now(timezone.utc)
    approved = {"decision": "developer_and_mentor_approved", "plan_sha256": digest,
                "confirmed_free_tier_and_quiet_organization": True,
                "expires_utc": (now + timedelta(hours=1)).isoformat(), "remaining_daily_requests": 1,
                "remaining_daily_tokens": 3512, "available_tokens_per_minute": 3512}
    path = tmp_path / "synthetic-approval.json"
    path.write_bytes(wire(approved))
    assert pilot.require_approval(path, plan, digest, now).plan_sha256 == digest
    for changes in ({"remaining_daily_tokens": 3511}, {"available_tokens_per_minute": 3511},
                    {"expires_utc": now.isoformat()}, {"plan_sha256": "a" * 64}):
        path.write_bytes(wire(approved | changes))
        with pytest.raises(ValueError, match="does not bind this plan"):
            pilot.execute(plan, digest, rows, path)


def mocked_response(content, *, prompt=1900, model=pilot.GROQ_MODEL):
    return httpx.Response(200, json={"model": model, "choices": [
        {"finish_reason": "stop", "message": {"content": content}},
    ], "usage": {"prompt_tokens": prompt, "completion_tokens": 100, "total_tokens": prompt + 100}})


def test_response_preserves_distinct_accounting_schema_and_guard_outcomes(plan_files, monkeypatch):
    args = (10, plan_files.row, SimpleNamespace(engine="original"), None, None)
    failure = pilot.response_record(httpx.Response(429, json={"error": "quota"}), *args)
    assert failure["classification"] == "provider_failure"
    bad_schema = pilot.response_record(mocked_response("{}"), *args)
    assert bad_schema["classification"] == "validation_failure" and bad_schema["schema_compliance"] is False
    assert bad_schema["prompt_minus_full_wire"] == -76 and bad_schema["prompt_minus_messages_schema"] == -14
    abstention = json.dumps({"status": "insufficient_evidence", "answer": "", "citation_ids": []})

    def validate(fixed, sources, generator, settings):
        assert generator.generate().content == abstention
        return SimpleNamespace(status="insufficient_evidence", model_dump=lambda **_: {"answer": "unavailable"})

    monkeypatch.setattr(pilot, "run_comparison_case", validate)
    result = pilot.response_record(mocked_response(abstention), *args)
    assert result["classification"] == "abstention" and result["schema_compliance"] is True
    assert all(value is None for value in result["independent_judgments"].values())
    assert pilot.response_record(mocked_response(abstention, prompt=5550), *args)["stop_reason"] == "measured_budget"
    assert pilot.response_record(mocked_response(abstention, model="other"), *args)["stop_reason"] == "unexpected_returned_model"


def test_mock_transport_stops_on_first_error_and_never_resends(plan_files, monkeypatch, tmp_path):
    plan, digest, rows = write_plan(plan_files)
    second = plan.calls[0].model_copy(update={"key": "A/P4-SECOND"})
    plan = plan.model_copy(update={"calls": [plan.calls[0], second], "max_calls": 2,
                                  "no_call_guards": {"A/P4-GUARD": "coverage"}})
    rows["A/P4-GUARD"] = {"local_status": "insufficient_evidence", "local_decision_code": "coverage",
                         "local_answer": "Unavailable"}
    events = []
    monkeypatch.setattr(pilot, "LOCAL_OUTPUT", tmp_path)
    monkeypatch.setattr(pilot, "require_approval", lambda *_: SimpleNamespace(
        expires_utc=datetime.now(timezone.utc) + timedelta(hours=1), remaining_daily_requests=100,
        remaining_daily_tokens=200000, available_tokens_per_minute=8000))
    monkeypatch.setattr(pilot, "verify_replay", lambda *_: (None, None, {plan_files.key: None}))
    monkeypatch.setattr(pilot.GroqGenerator, "check_access", lambda *_: "synthetic-fixture")
    monkeypatch.setattr(pilot, "sleep", lambda *_: pytest.fail("attempted to continue after error"))
    real_client = httpx.Client

    def reply(request):
        events.append(request)
        assert request.url == pilot.ENDPOINT and request.content == wire(plan_files.row["payload"])
        ledger = next(tmp_path.glob("phase7c1-hosted-pilot-*"))
        assert json.loads(ledger.read_bytes().splitlines()[-1])["kind"] == "request_started"
        return httpx.Response(429, json={"error": "synthetic rate limit"})

    def mock_client(**settings):
        settings["transport"].close()
        return real_client(transport=httpx.MockTransport(reply), **{
            key: value for key, value in settings.items() if key != "transport"
        })

    monkeypatch.setattr(pilot.httpx, "Client", mock_client)
    path, stopped = pilot.execute(plan, digest, rows, None)
    assert stopped == "provider_failure"
    assert [json.loads(line)["kind"] for line in path.read_bytes().splitlines()] == [
        "plan", "local_no_call", "request_started", "response", "finished",
    ]
    assert json.loads(path.read_bytes().splitlines()[-2])["classification"] == "provider_failure"
    with pytest.raises(FileExistsError):
        pilot.execute(plan, digest, rows, None)
    assert len(events) == 1


def test_post_request_quota_check_accounts_for_pending_calls_and_full_gap(plan_files):
    plan, _, _ = write_plan(plan_files)
    record = {"rate_limit_headers": {"x-ratelimit-remaining-requests": "1", "x-ratelimit-limit-tokens": "8000",
                                     "x-ratelimit-remaining-tokens": "1000"}}
    assert pilot.quota_stop(record, plan.calls, 3512) is None
    assert pilot.quota_stop(record, plan.calls, 3511) == "insufficient_remaining_quota"
    record["rate_limit_headers"]["x-ratelimit-remaining-requests"] = "0"
    assert pilot.quota_stop(record, plan.calls, 3512) == "insufficient_remaining_quota"
    assert pilot.quota_stop(record, [], 0) is None
