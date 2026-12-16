"""Validate model output and resolve citations exclusively against admitted evidence."""

import json
import re

from pydantic import ValidationError

from ..retrieval.service import Evidence
from .contracts import Citation, ModelAnswer
from .generation import Completion, GenerationError

INLINE_ID = re.compile(r"\[(S[1-9][0-9]*)\]")
MALFORMED_ID = re.compile(r"\b[sS]\s*\d+")
SOURCE_LINK = re.compile(r"[a-z][a-z0-9+.-]*://|www\.|\]\s*\(", re.IGNORECASE)


def invalid_output() -> GenerationError:
    return GenerationError("invalid_model_output", "The answer model returned an invalid response.", 502)


def _unique_fields(pairs: list[tuple[str, object]]) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON fields")
    return result


def validate_completion(completion: Completion, admitted: dict[str, Evidence]) -> ModelAnswer:
    """Check answer-wide citation agreement and admission.

    Sentence-level evidence support and claim entailment remain Phase 7 work.
    """
    if completion.finish_reason != "stop" or not isinstance(completion.content, str) or not completion.content.strip():
        raise invalid_output()
    try:
        payload = json.loads(completion.content, object_pairs_hook=_unique_fields)
        draft = ModelAnswer.model_validate(payload)
        draft.answer.encode("utf-8")
    except (ValueError, ValidationError):
        raise invalid_output() from None
    answer = draft.answer.strip()
    ids = draft.citation_ids
    if draft.status in ("insufficient_evidence", "needs_clarification"):
        if answer or ids:
            raise invalid_output()
        return draft

    if not answer or not ids or any(key not in admitted for key in ids) or "\0" in answer:
        raise invalid_output()
    inline = list(dict.fromkeys(INLINE_ID.findall(answer)))
    remainder = INLINE_ID.sub("", answer)
    if (inline != ids or not re.search(r"\w", remainder) or MALFORMED_ID.search(remainder)
            or SOURCE_LINK.search(answer) or "[" in remainder or "]" in remainder):
        raise invalid_output()
    return draft


def resolve_citations(ids: list[str], admitted: dict[str, Evidence]) -> list[Citation]:
    citations = []
    for key in ids:
        if key not in admitted:
            raise invalid_output()
        item = admitted[key]
        doc = item.document
        citations.append(Citation(
            evidence_id=key, document_id=doc.document_id, document_hash=item.sha256, title=doc.title,
            source_url=doc.source_url, chunk_id=item.chunk_id, pages=item.pages, sources=item.sources,
            programme=doc.programme, applicable_batches=doc.applicable_batches, version_label=doc.version_label,
            curriculum_year=doc.curriculum_year, academic_term=doc.academic_term,
            effective_from=doc.effective_from.isoformat() if doc.effective_from else None,
            effective_to=doc.effective_to.isoformat() if doc.effective_to else None,
            warnings=list(dict.fromkeys([*item.warnings, *([doc.verification_notes] if doc.verification_notes else [])])),
            limitation_ids=item.limitation_ids,
        ))
    return citations
