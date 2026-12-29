"""Bounded, synchronous Groq generation behind a small injectable interface."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import math
from time import perf_counter, sleep
from typing import Protocol

import httpx
from pydantic import ValidationError

from ..core.config import GroqSettings
from .contracts import GenerationSettings, TokenUsage

GROQ_MODEL = "openai/gpt-oss-20b"
GROQ_URL = "https://api.groq.com"
MAX_ATTEMPTS = 2
MAX_RETRY_WAIT = 2.0


@dataclass(frozen=True)
class Completion:
    content: str | None
    finish_reason: str
    elapsed_ms: float
    usage: TokenUsage | None = None
    model: str | None = None
    attempts: int = 1


class Generator(Protocol):
    provider: str
    model: str

    def generate(self, messages: list[dict[str, str]], schema: dict,
                 settings: GenerationSettings) -> Completion: ...


class GenerationError(RuntimeError):
    def __init__(self, code: str, message: str, http_status: int, retry_after: int | None = None):
        super().__init__(message)
        self.code = code
        self.http_status = http_status
        self.retry_after = retry_after


def retry_delay(header: str | None) -> float | None:
    if not header:
        return None
    try:
        seconds = float(header)
        return max(0.0, seconds) if math.isfinite(seconds) else None
    except ValueError:
        try:
            date = parsedate_to_datetime(header)
            return max(0.0, (date - datetime.now(timezone.utc)).total_seconds()) if date.tzinfo else None
        except (TypeError, ValueError, OverflowError):
            return None


class GroqGenerator:
    provider = "groq"
    model = GROQ_MODEL

    def __init__(self, settings_factory: Callable[[], GroqSettings] = GroqSettings, *,
                 client_factory=None, wait: Callable[[float], None] = sleep, retry_transient: bool = True):
        self.settings_factory = settings_factory
        self.client_factory = client_factory
        self.wait = wait
        self.retry_transient = retry_transient

    def check_access(self) -> str:
        try:
            config = self.settings_factory()
        except ValidationError:
            raise GenerationError("provider_configuration", "Groq configuration is invalid.", 503) from None
        key = config.groq_api_key.get_secret_value().strip() if config.groq_api_key else ""
        if not key or key.startswith("REPLACE_"):
            raise GenerationError("missing_groq_key", "Groq credentials are unavailable.", 503)
        if not config.groq_free_tier_confirmed:
            raise GenerationError("free_tier_unverified", "Groq free-tier access has not been confirmed.", 503)
        return key

    def generate(self, messages: list[dict[str, str]], schema: dict,
                 settings: GenerationSettings) -> Completion:
        key = self.check_access()
        try:
            import groq
        except ImportError:
            raise GenerationError("provider_configuration", "The Groq SDK is unavailable.", 503) from None

        start = perf_counter()
        factory = self.client_factory or groq.Groq
        with factory(api_key=key, base_url=GROQ_URL, max_retries=0,
                     timeout=httpx.Timeout(15.0, connect=3.0)) as client:
            for attempt in range(1, MAX_ATTEMPTS + 1):
                delay = None
                try:
                    response = client.chat.completions.create(
                        model=self.model, messages=messages,
                        response_format={"type": "json_schema", "json_schema": {
                            "name": "academic_answer", "strict": True, "schema": schema,
                        }},
                        include_reasoning=False, stream=False, **settings.model_dump(),
                    )
                except groq.APITimeoutError:
                    error = GenerationError("provider_timeout", "Groq timed out.", 504)
                    transient = True
                except groq.APIConnectionError:
                    error = GenerationError("provider_unavailable", "Groq is unavailable.", 503)
                    transient = True
                except groq.APIStatusError as exc:
                    delay = retry_delay(exc.response.headers.get("retry-after"))
                    body = exc.body if isinstance(exc.body, dict) else {}
                    detail = body.get("error", body)
                    provider_code = detail.get("code") if isinstance(detail, dict) else None
                    status = 404 if provider_code in ("model_not_found", "model_decommissioned") else exc.status_code
                    error, transient = self._status_error(status, delay)
                    if provider_code == "json_validate_failed" and status in (400, 422):
                        # Never forward failed_generation: it can contain a rejected policy claim.
                        raise GenerationError(
                            "provider_schema_rejected", "The provider could not produce a structured answer.", 502,
                        ) from None
                except (groq.APIError, ValueError):
                    raise GenerationError("malformed_provider_output", "Groq returned an invalid completion.", 502) from None
                else:
                    return self._completion(response, start, attempt)
                wait = 0.25 if delay is None else delay
                if not self.retry_transient or not transient or attempt == MAX_ATTEMPTS or wait > MAX_RETRY_WAIT:
                    raise error from None
                self.wait(wait)
        raise AssertionError("Generation must return a completion or raise a provider error.")

    @staticmethod
    def _status_error(status: int, delay: float | None) -> tuple[GenerationError, bool]:
        if status == 429:
            header = math.ceil(delay) if delay is not None and delay <= 86400 else None
            return GenerationError("provider_rate_limit", "Groq rate limit reached.", 429, header), True
        if status in (401, 403):
            return GenerationError("provider_authentication", "Groq authentication or access failed.", 503), False
        if status in (404, 410):
            return GenerationError("model_unavailable", "The configured Groq model is unavailable.", 503), False
        if status in (408, 504):
            return GenerationError("provider_timeout", "Groq timed out.", 504), True
        if status in (500, 502, 503):
            return GenerationError("provider_unavailable", "Groq is unavailable.", 503), True
        return GenerationError("provider_request", "Groq rejected the generation request.", 502), False

    @staticmethod
    def _completion(response, start: float, attempt: int) -> Completion:
        try:
            choice, = response.choices
            if not isinstance(response.model, str) or not response.model:
                raise ValueError("Missing response model")
            if response.model != GROQ_MODEL:
                raise GenerationError("unexpected_model", "Groq returned a model outside the configured baseline.", 502)
            message = choice.message
            if message.tool_calls or message.function_call or getattr(message, "refusal", None):
                raise ValueError("Unexpected tool response")
            raw = response.usage
            details = getattr(raw, "completion_tokens_details", None)
            usage = None if raw is None else TokenUsage(
                prompt_tokens=raw.prompt_tokens, completion_tokens=raw.completion_tokens,
                total_tokens=raw.total_tokens, reasoning_tokens=getattr(details, "reasoning_tokens", None),
            )
            return Completion(message.content, choice.finish_reason, (perf_counter() - start) * 1000,
                              usage, response.model, attempt)
        except (AttributeError, TypeError, ValueError):
            raise GenerationError("malformed_provider_output", "Groq returned an invalid completion.", 502) from None
