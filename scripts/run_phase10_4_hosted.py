"""Bounded 5-request Phase 10.4 hosted verification runner.

Uses the committed AdvancedAnswerService and GroqGenerator directly (never constructing
Completion manually). Saves raw provider responses before any validation, wraps generate()
only to persist its return value, enforces exclusive ledger creation, and blocks retries.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from typing import Callable

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from apps.api.app.answering.advanced import (
    ADVANCED_PROMPT_VERSION,
    AdvancedAnswerService,
    GroupedExcerptDraftV2,
    admit_context,
    build_excerpts,
    build_tokenizer_estimator,
    grouped_messages,
    load_cleaned_pages,
    load_pinned_tokenizer,
)
from apps.api.app.answering.context import DEFAULT_BUDGET, FRAMING_RESERVE
from apps.api.app.answering.contracts import AnswerRequest
from apps.api.app.answering.coverage import assess_coverage
from apps.api.app.answering.generation import GROQ_MODEL, MAX_ATTEMPTS, GenerationError, GroqGenerator
from apps.api.app.retrieval.advanced import AdvancedRetrievalService
from apps.api.app.retrieval.embeddings import EmbeddingService
from apps.api.app.retrieval.service import RetrievalRequest
from scripts.evaluation.dataset import read_development

TARGET_CASES = ["P4-DD03", "P4-DS01", "P4-DS02", "P4-DN03", "P4-DE01"]
MAX_REQUESTS = 5
MAX_RESERVED_TOKENS = 23000
MAX_COMPLETION_TOKENS = 1024
GAP_SECONDS = 65
DEFAULT_OUT_DIR = ROOT / "data/processed/phase10.4-hosted"
DEFAULT_LEDGER = DEFAULT_OUT_DIR / "attempts-r2.jsonl"


def append_event(handle, event: dict) -> None:
    handle.write(json.dumps(event, ensure_ascii=False, separators=(",", ":")) + "\n")
    handle.flush()


def _raw_response_snapshot(response) -> dict:
    choices = []
    for choice in getattr(response, "choices", None) or []:
        msg = getattr(choice, "message", None)
        choices.append({
            "finish_reason": getattr(choice, "finish_reason", None),
            "content": getattr(msg, "content", None) if msg is not None else None,
            "refusal": getattr(msg, "refusal", None) if msg is not None else None,
        })
    usage = getattr(response, "usage", None)
    details = getattr(usage, "completion_tokens_details", None) if usage is not None else None
    return {
        "model": getattr(response, "model", None),
        "choices": choices,
        "usage": None if usage is None else {
            "prompt_tokens": getattr(usage, "prompt_tokens", None),
            "completion_tokens": getattr(usage, "completion_tokens", None),
            "total_tokens": getattr(usage, "total_tokens", None),
            "reasoning_tokens": getattr(details, "reasoning_tokens", None) if details is not None else None,
        },
    }


def _recording_client_factory(base_factory: Callable, ledger_handle, case_id: str, attempt_counter: list[int]):
    """Wrap the SDK client so raw provider output is persisted BEFORE any validation."""

    def factory(*args, **kwargs):
        if kwargs.get("max_retries", 0) != 0:
            raise RuntimeError("Groq SDK max_retries must be 0.")
        client = base_factory(*args, **kwargs)
        original_create = client.chat.completions.create

        def recording_create(*c_args, **c_kwargs):
            if attempt_counter[0] >= 1:
                raise RuntimeError(f"Retry blocked for {case_id}: only 1 SDK request allowed.")
            attempt_counter[0] += 1
            append_event(ledger_handle, {
                "kind": "attempt_start",
                "ts_utc": datetime.now(timezone.utc).isoformat(),
                "case_id": case_id,
                "model": c_kwargs.get("model"),
                "prompt_version": ADVANCED_PROMPT_VERSION,
            })
            response = original_create(*c_args, **c_kwargs)
            append_event(ledger_handle, {
                "kind": "raw_provider_response",
                "ts_utc": datetime.now(timezone.utc).isoformat(),
                "case_id": case_id,
                "raw": _raw_response_snapshot(response),
            })
            return response

        client.chat.completions.create = recording_create
        return client

    return factory


class RecordingGroqGenerator:
    """Delegate exclusively to GroqGenerator.generate() and persist the returned Completion."""

    def __init__(self, inner: GroqGenerator, ledger_handle, case_id: str):
        self._inner = inner
        self._ledger = ledger_handle
        self._case_id = case_id
        self.provider = inner.provider
        self.model = inner.model

    def generate(self, messages, schema, settings):
        completion = self._inner.generate(messages, schema, settings)
        append_event(self._ledger, {
            "kind": "completion_returned",
            "ts_utc": datetime.now(timezone.utc).isoformat(),
            "case_id": self._case_id,
            "model": completion.model,
            "finish_reason": completion.finish_reason,
            "attempts": completion.attempts,
            "elapsed_ms": round(completion.elapsed_ms, 1),
            "usage": completion.usage.model_dump() if completion.usage else None,
            "content": completion.content,
        })
        return completion


def _no_retry_wait(_seconds: float) -> None:
    raise RuntimeError("Retries are disabled; aborting before any retry wait.")


def run_verification(
    *,
    cases,
    retriever,
    estimator,
    source_pages,
    out_dir: Path = DEFAULT_OUT_DIR,
    ledger_path: Path = DEFAULT_LEDGER,
    settings_factory: Callable | None = None,
    base_client_factory: Callable | None = None,
    gap_sleep: Callable[[float], None] | None = None,
    require_no_retry_setting: bool = True,
    commit: str | None = None,
) -> dict:
    if require_no_retry_setting and MAX_ATTEMPTS != 1:
        raise RuntimeError(
            f"Refusing live dispatch: apps/api/app/answering/generation.py hardcodes MAX_ATTEMPTS={MAX_ATTEMPTS} "
            "with no existing setting to disable retries."
        )
    if len(cases) > MAX_REQUESTS:
        raise ValueError(f"Requested {len(cases)} cases, exceeding max {MAX_REQUESTS}.")

    schema = GroupedExcerptDraftV2.model_json_schema()
    plan = []
    total_reserved = 0
    for case in cases:
        req = AnswerRequest(query=case.query, strategy="fixed", top_k=5, filters=case.filters)
        res = retriever.retrieve(RetrievalRequest.model_validate(req.model_dump()))
        ctx = admit_context(req, res, DEFAULT_BUDGET, MAX_COMPLETION_TOKENS, estimator=estimator)
        excerpts, _ = build_excerpts(ctx.admitted, source_pages=source_pages)
        cov = assess_coverage(req, res, ctx.admitted)
        msgs = grouped_messages(req, {"P1": case.query}, excerpts, ctx.admitted, cov.qualifications)
        wire_json = json.dumps({"messages": msgs, "schema": schema}, ensure_ascii=False, separators=(",", ":"))
        prompt_est = len(wire_json) // 3  # overwritten when real encoding is available
        if hasattr(estimator, "encoding"):
            prompt_est = (
                len(estimator.encoding.encode_ordinary(wire_json))
                + (len(case.query.encode("utf-8")) + 1) // 2
                + FRAMING_RESERVE
            )
        else:
            prompt_est = estimator(msgs, case.query)
        reserve = prompt_est + MAX_COMPLETION_TOKENS
        if reserve > DEFAULT_BUDGET:
            raise ValueError(f"{case.id} reserve {reserve} exceeds budget {DEFAULT_BUDGET}.")
        total_reserved += reserve
        plan.append((case, req, reserve, len(ctx.admitted), len(excerpts)))

    if total_reserved > MAX_RESERVED_TOKENS:
        raise ValueError(f"Total reserved {total_reserved} exceeds {MAX_RESERVED_TOKENS}.")

    out_dir.mkdir(parents=True, exist_ok=True)
    if ledger_path.exists():
        raise FileExistsError(f"Exclusive ledger already exists: {ledger_path}")

    import groq

    sdk_factory = base_client_factory or groq.Groq
    commit_sha = commit or subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT).decode("ascii").strip()
    records = []
    stopped_reason = None

    with ledger_path.open("x", encoding="utf-8") as ledger:
        for idx, (case, req, reserve, _, _) in enumerate(plan):
            if idx > 0 and gap_sleep is not None:
                gap_sleep(GAP_SECONDS)
            counter = [0]
            wrapped_factory = _recording_client_factory(sdk_factory, ledger, case.id, counter)
            kwargs = {"client_factory": wrapped_factory, "wait": _no_retry_wait}
            if settings_factory is not None:
                kwargs["settings_factory"] = settings_factory
            inner = GroqGenerator(**kwargs)
            generator = RecordingGroqGenerator(inner, ledger, case.id)
            service = AdvancedAnswerService(retriever, generator, estimator=estimator, source_pages=source_pages)
            try:
                result = service.answer(req)
                record = {
                    "case_id": case.id,
                    "question": case.query,
                    "status": result.status,
                    "answer": result.answer,
                    "citations": [c.model_dump(mode="json") for c in result.citations],
                    "qualifications": [q.model_dump(mode="json") for q in result.qualifications],
                    "retrieved_count": result.retrieved_count,
                    "admitted_count": result.admitted_count,
                    "prompt_version": result.prompt_version,
                    "returned_model": result.returned_model,
                    "generation_attempts": result.generation_attempts,
                    "usage": result.usage.model_dump() if result.usage else None,
                    "reserved_tokens": reserve,
                }
                append_event(ledger, {
                    "kind": "attempt_validated",
                    "ts_utc": datetime.now(timezone.utc).isoformat(),
                    "case_id": case.id,
                    "status": result.status,
                    "usage": record["usage"],
                })
                records.append(record)
            except (GenerationError, RuntimeError, ValueError) as exc:
                stopped_reason = f"{case.id}: {type(exc).__name__}: {exc}"
                append_event(ledger, {
                    "kind": "stopped",
                    "ts_utc": datetime.now(timezone.utc).isoformat(),
                    "reason": stopped_reason,
                })
                break

    ledger_sha256 = sha256(ledger_path.read_bytes()).hexdigest()
    summary = {
        "commit": commit_sha,
        "model": GROQ_MODEL,
        "prompt_version": ADVANCED_PROMPT_VERSION,
        "attempts_completed": len(records),
        "total_reserved_tokens": total_reserved,
        "total_prompt_tokens": sum((r["usage"] or {}).get("prompt_tokens") or 0 for r in records),
        "total_completion_tokens": sum((r["usage"] or {}).get("completion_tokens") or 0 for r in records),
        "total_reasoning_tokens": sum((r["usage"] or {}).get("reasoning_tokens") or 0 for r in records),
        "total_tokens": sum((r["usage"] or {}).get("total_tokens") or 0 for r in records),
        "stopped_reason": stopped_reason,
        "ledger_path": str(ledger_path),
        "ledger_sha256": ledger_sha256,
        "records": records,
    }
    (out_dir / "results-r2.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    return summary


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--ledger", type=Path, default=DEFAULT_LEDGER)
    parser.add_argument(
        "--allow-guarded-no-retry",
        action="store_true",
        help="Explicitly allow single-attempt dispatch using aborting wait() + single-call counter.",
    )
    args = parser.parse_args(argv)

    _, all_cases = read_development()
    by_id = {c.id: c for c in all_cases}
    cases = [by_id[cid] for cid in TARGET_CASES]
    encoding = load_pinned_tokenizer()
    estimator = build_tokenizer_estimator(encoding)
    estimator.encoding = encoding  # type: ignore[attr-defined]
    pages = load_cleaned_pages()
    retriever = AdvancedRetrievalService(EmbeddingService(cpu_threads=2), reranker=None)
    from time import sleep

    summary = run_verification(
        cases=cases,
        retriever=retriever,
        estimator=estimator,
        source_pages=pages,
        out_dir=args.out_dir,
        ledger_path=args.ledger,
        gap_sleep=sleep,
        require_no_retry_setting=not args.allow_guarded_no_retry,
    )
    print(json.dumps({k: v for k, v in summary.items() if k != "records"}, indent=2))
    return 1 if summary["stopped_reason"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
