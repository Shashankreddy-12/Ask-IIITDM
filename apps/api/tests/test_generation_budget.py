"""Offline V2 quota and delivery regressions. No database server, keys or model."""

from concurrent.futures import ThreadPoolExecutor
import sqlite3
from threading import Event

from fastapi import HTTPException
import pytest

from apps.api.app.answering.contracts import AnswerRequest, TokenUsage
from apps.api.app.answering.generation import Completion, GenerationError
from apps.api.app.answering.quota import GenerationBudget
from apps.api.app.answering.routes import answer
from apps.api.tests.test_grounded_answer import _ev
from apps.api.tests.test_sections import service


def reply(tokens):
    return Completion("{}", "stop", 1, TokenUsage(total_tokens=tokens))


def test_inflight_reservations_count_and_then_reconcile(tmp_path):
    path = tmp_path / "quota.db"
    quota = GenerationBudget(path)
    started, finish = Event(), Event()

    def slow():
        started.set()
        assert finish.wait(5)
        return reply(900)

    with ThreadPoolExecutor(1) as pool:
        call = pool.submit(quota.run, 6100, slow)
        try:
            assert started.wait(5)
            with pytest.raises(GenerationError) as err:
                GenerationBudget(path).run(3000, lambda: pytest.fail("overbooked"))
            assert err.value.code == "generation_minute_limit"
        finally:
            finish.set()
        call.result()
    quota.run(6100, lambda: reply(3000))


@pytest.mark.parametrize("tokens,count", [(1000, 75), (6400, 25)])
def test_daily_request_and_token_caps_survive_restart(tmp_path, tokens, count):
    now = 100000
    path = tmp_path / "budget.db"
    quota = GenerationBudget(path, lambda: now)
    for _ in range(count):
        quota.run(tokens, lambda: reply(tokens))
        now += 61
    quota = GenerationBudget(path, lambda: now)
    with pytest.raises(GenerationError) as err:
        quota.run(tokens, lambda: pytest.fail("daily limit bypassed"))
    assert err.value.code == "generation_day_limit"
    assert err.value.retry_after == 86400 - count * 61
    now += err.value.retry_after
    quota.run(tokens, lambda: reply(tokens))


def test_provider_cooldown_and_failed_attempts(tmp_path):
    now = 1000
    path = tmp_path / "quota.db"
    quota = GenerationBudget(path, lambda: now)

    def throttled():
        raise GenerationError("provider_rate_limit", "Wait", 429, 123)

    with pytest.raises(GenerationError):
        quota.run(4000, throttled)
    now += 65
    with pytest.raises(GenerationError) as err:
        GenerationBudget(path, lambda: now).run(3000, lambda: pytest.fail("retried early"))
    assert err.value.retry_after == 58
    now += 58
    quota.run(2000, lambda: reply(None))
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT tokens FROM calls ORDER BY id").fetchall() == [(4000,), (2000,)]


def test_unavailable_budget_fails_closed(tmp_path):
    path = tmp_path / "quota.db"
    quota = GenerationBudget(path)
    path.write_bytes(b"broken database")
    with pytest.raises(GenerationError) as err:
        quota.run(100, lambda: pytest.fail("called provider without accounting"))
    assert err.value.http_status == 503


@pytest.mark.parametrize("code", ["provider_schema_rejected", "malformed_provider_output"])
def test_bad_model_output_is_a_delivery_failure(tmp_path, code):
    svc = service([_ev(1, "a"*64, "Prior approval is mandatory. Students upload the form.")], [])
    svc.generation_budget = GenerationBudget(tmp_path / "quota.db")
    if code == "provider_schema_rejected":
        def reject(*args):
            raise GenerationError(code, "Invalid response format.", 502)
        svc.generator.generate = reject
    else:
        svc.generator.payload = {"unexpected": "private rejected text"}
    with pytest.raises(HTTPException) as err:
        answer(AnswerRequest(query="What is the procedure?"), svc)
    assert err.value.status_code == 502 and err.value.detail["code"] == code
    assert "private rejected text" not in str(err.value.detail)


def test_local_answer_bypasses_exhausted_quota(tmp_path):
    svc = service([], [])
    svc.generation_budget = GenerationBudget(tmp_path / "quota.db")
    svc.generation_budget.run(6500, lambda: reply(7200))
    result = svc.answer(AnswerRequest(query="Has my refund been approved?"))
    assert result.generation_attempts == 0 and svc.generator.calls == 0
