"""Deterministic prompt construction and whole-chunk admission."""

from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
from typing import Literal

from ..retrieval.service import Evidence, RetrievalResult
from .contracts import AnswerRequest, ModelAnswer

SYSTEM_PROMPT = Path(__file__).with_name("system_prompt.txt").read_text(encoding="utf-8").strip()
PROMPT_VERSION = sha256(SYSTEM_PROMPT.encode("utf-8")).hexdigest()
RESPONSE_SCHEMA = ModelAnswer.model_json_schema()
DEFAULT_BUDGET = 6500
MAX_BUDGET = 7000
FRAMING_RESERVE = 512


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _scope(item: Evidence) -> dict:
    fields = ("programme", "applicable_batches", "version_label", "curriculum_year",
              "effective_from", "effective_to", "academic_term", "verification_notes")
    return item.document.model_dump(mode="json", include=set(fields))


def build_messages(request: AnswerRequest, registry: dict, admitted: dict[str, Evidence]) -> list[dict[str, str]]:
    evidence = [
        {"id": key, "document_id": item.document.document_id, "physical_pages": item.pages,
         "scope": _scope(item), "sections": item.section_path, "warnings": item.warnings,
         "limitation_ids": item.limitation_ids, "text": item.embedding_text}
        for key, item in admitted.items()
    ]
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": _json({
            "question": request.query, "scope_filters": request.filters.model_dump(exclude_none=True),
            "coverage_registry": registry, "evidence": evidence,
        })},
    ]


def estimate_input(messages: list[dict[str, str]], question: str) -> int:
    """Coarse allowance for English-heavy JSON, with extra room for untrusted queries."""
    payload = _json({"messages": messages, "schema": RESPONSE_SCHEMA})
    ascii_chars = sum(char.isascii() for char in payload)
    non_ascii_bytes = len(payload.encode("utf-8")) - ascii_chars
    return (ascii_chars + 1) // 2 + non_ascii_bytes + (len(question.encode("utf-8")) + 1) // 2 + FRAMING_RESERVE


@dataclass(frozen=True)
class ExcludedEvidence:
    rank: int
    chunk_id: str
    reason: Literal["duplicate", "context_budget"]


@dataclass(frozen=True)
class Context:
    admitted: dict[str, Evidence]
    excluded: list[ExcludedEvidence]
    messages: list[dict[str, str]]
    estimated_input_tokens: int
    budget_tokens: int


def build_context(request: AnswerRequest, retrieval: RetrievalResult, budget_tokens: int,
                  completion_tokens: int) -> Context:
    if not 1 <= budget_tokens <= MAX_BUDGET or not 1 <= completion_tokens <= 1024:
        raise ValueError("Answer budget or completion reserve is out of range.")
    admitted: dict[str, Evidence] = {}
    excluded = []
    seen = set()
    messages = build_messages(request, retrieval.limitations, admitted)
    estimate = estimate_input(messages, request.query)

    for item in retrieval.results:
        # Ignore rank and score when identifying an exact repeat. Keep distinct sources and warnings.
        identity = item.model_dump_json(exclude={"rank", "cosine_distance", "cosine_similarity"})
        if identity in seen:
            excluded.append(ExcludedEvidence(item.rank, item.chunk_id, "duplicate"))
            continue
        seen.add(identity)
        candidate = admitted | {f"S{len(admitted) + 1}": item}
        candidate_messages = build_messages(request, retrieval.limitations, candidate)
        candidate_size = estimate_input(candidate_messages, request.query)
        if candidate_size + completion_tokens > budget_tokens:
            excluded.append(ExcludedEvidence(item.rank, item.chunk_id, "context_budget"))
            continue
        admitted, messages, estimate = candidate, candidate_messages, candidate_size
    return Context(admitted, excluded, messages, estimate, budget_tokens)
