from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
import json
import os

import groq
import httpx
import pytest

from apps.api.app.answering.context import RESPONSE_SCHEMA
from apps.api.app.answering.contracts import GenerationSettings
from apps.api.app.answering.generation import GenerationError, GroqGenerator, retry_delay
from apps.api.app.core.config import GroqSettings

MESSAGES = [{"role": "system", "content": "Use the supplied sources."},
            {"role": "user", "content": "Private test prompt."}]
SETTINGS = GenerationSettings()


def _response():
    return {
        "id": "mock", "object": "chat.completion", "created": 1, "model": "openai/gpt-oss-20b",
        "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant",
                     "content": '{"status":"answered","answer":"A claim [S1].","citation_ids":["S1"]}'}}],
        "usage": {"prompt_tokens": 100, "completion_tokens": 40, "total_tokens": 140,
                  "completion_tokens_details": {"reasoning_tokens": 10}},
    }


def provider_with_responses(*responses):
    requests, waits = [], []

    def configured():
        return GroqSettings(groq_api_key="fixture-api-key", groq_free_tier_confirmed=True)

    def handle(request):
        requests.append(request)
        reply = responses[len(requests) - 1]
        if reply == "timeout":
            raise httpx.ReadTimeout("sensitive timeout", request=request)
        return reply

    def client(**kwargs):
        assert kwargs["max_retries"] == 0
        assert kwargs["timeout"].connect == 3.0 and kwargs["timeout"].read == 15.0
        return groq.Groq(**kwargs, http_client=httpx.Client(transport=httpx.MockTransport(handle)))
    return GroqGenerator(configured, client_factory=client, wait=waits.append), requests, waits


def test_sdk_contract_and_usage():
    provider, requests, _ = provider_with_responses(httpx.Response(200, json=_response()))
    result = provider.generate(MESSAGES, RESPONSE_SCHEMA, SETTINGS)
    request, = requests
    payload = json.loads(request.content)
    assert str(request.url) == "https://api.groq.com/openai/v1/chat/completions"
    assert payload["model"] == "openai/gpt-oss-20b" and payload["reasoning_effort"] == "low"
    assert payload["temperature"] == 0 and payload["max_completion_tokens"] == 1024
    assert payload["response_format"]["json_schema"]["strict"] is True
    assert payload["response_format"]["json_schema"]["schema"] == RESPONSE_SCHEMA
    assert payload["include_reasoning"] is False and payload["stream"] is False
    assert "tools" not in payload
    assert result.finish_reason == "stop" and result.usage.total_tokens == 140 and result.usage.reasoning_tokens == 10


@pytest.mark.parametrize(("status", "deadline", "code"), [
    (401, None, "provider_authentication"), (403, None, "provider_authentication"),
    (404, None, "model_unavailable"), (429, "120", "provider_rate_limit"), (400, None, "provider_request"),
])
def test_permanent_and_deferred_errors(status, deadline, code):
    provider, requests, waits = provider_with_responses(httpx.Response(
        status, headers={"Retry-After": deadline} if deadline else {},
        json={"error": {"message": "private provider response"}}))
    with pytest.raises(GenerationError) as failure:
        provider.generate(MESSAGES, RESPONSE_SCHEMA, SETTINGS)
    assert failure.value.code == code and "private" not in str(failure.value)
    assert len(requests) == 1 and not waits
    if deadline:
        assert failure.value.retry_after == int(deadline)


@pytest.mark.parametrize("response,code", [
    (httpx.Response(429, headers={"Retry-After": "1"}, json={"error": {}}), "provider_rate_limit"),
    ("timeout", "provider_timeout"),
    (httpx.Response(503, json={"error": {}}), "provider_unavailable"),
])
def test_single_attempt_beta_preserves_provider_errors(response, code):
    provider, requests, waits = provider_with_responses(response)
    provider.retry_transient = False
    with pytest.raises(GenerationError) as failure:
        provider.generate(MESSAGES, RESPONSE_SCHEMA, SETTINGS)
    assert failure.value.code == code and len(requests) == 1 and not waits
    if code == "provider_rate_limit":
        assert failure.value.retry_after == 1


def test_retry_is_bounded_and_honors_retry_after():
    first = httpx.Response(429, headers={"Retry-After": "1.1"}, json={"error": {"message": "retry"}})
    provider, requests, waits = provider_with_responses(first, httpx.Response(200, json=_response()))
    assert provider.generate(MESSAGES, RESPONSE_SCHEMA, SETTINGS).attempts == 2
    assert len(requests) == 2 and waits == [1.1]
    provider, requests, waits = provider_with_responses("timeout", "timeout")
    with pytest.raises(GenerationError) as failure:
        provider.generate(MESSAGES, RESPONSE_SCHEMA, SETTINGS)
    assert failure.value.code == "provider_timeout" and len(requests) == 2 and waits == [0.25]


@pytest.mark.parametrize(("key", "free", "code"), [
    (None, True, "missing_groq_key"), ("fixture-api-key", False, "free_tier_unverified"),
])
def test_key_and_free_tier_validated_before_sdk_start(key, free, code):
    def factory(**kwargs):
        pytest.fail("SDK must remain unloaded")
    provider = GroqGenerator(lambda: GroqSettings(groq_api_key=key, groq_free_tier_confirmed=free),
                             client_factory=factory)
    with pytest.raises(GenerationError) as failure:
        provider.generate(MESSAGES, RESPONSE_SCHEMA, SETTINGS)
    assert failure.value.code == code


def test_malformed_provider_completion_is_not_retried():
    provider, requests, _ = provider_with_responses(httpx.Response(200, json={"choices": []}))
    with pytest.raises(GenerationError) as failure:
        provider.generate(MESSAGES, RESPONSE_SCHEMA, SETTINGS)
    assert failure.value.code == "malformed_provider_output" and len(requests) == 1


@pytest.mark.parametrize(("status", "body", "code"), [
    (200, _response() | {"model": "another-model"}, "unexpected_model"),
    (400, {"error": {"code": "model_decommissioned", "message": "private provider response"}}, "model_unavailable"),
])
def test_no_model_substitution(status, body, code):
    provider, requests, waits = provider_with_responses(httpx.Response(status, json=body))
    with pytest.raises(GenerationError) as failure:
        provider.generate(MESSAGES, RESPONSE_SCHEMA, SETTINGS)
    assert failure.value.code == code and len(requests) == 1 and not waits


def test_http_date_retry_after():
    now = datetime.now(timezone.utc)
    assert 20 < retry_delay(format_datetime(now + timedelta(seconds=30), usegmt=True)) <= 30
    assert retry_delay("NaN") is None


@pytest.mark.skipif(os.getenv("ASK_IIITDM_LIVE_GROQ") != "1", reason="Opt-in Groq Free plan verification.")
def test_live_groq_completion():
    # One public, synthetic question. The provider response is still validated by the app.
    from apps.api.app.answering.validation import validate_completion

    messages = [
        {"role": "system", "content": 'Return exactly {"status":"insufficient_evidence","answer":"","citation_ids":[]}'
                                      " when there is no supplied evidence."},
        {"role": "user", "content": "What academic rule applies? The evidence list is empty."},
    ]
    completion = GroqGenerator().generate(messages, RESPONSE_SCHEMA, SETTINGS)
    assert validate_completion(completion, {}).status == "insufficient_evidence"
    assert completion.model == "openai/gpt-oss-20b" and completion.usage.total_tokens > 0
