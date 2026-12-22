"""Separate the provider serialization from sealed internal context accounting."""

from ..public_metadata import SCOPE_FIELDS, limitation_ids, public_qualification_detail, public_registry
from ..public_metadata import source_metadata, source_warnings
from .context import SYSTEM_PROMPT, _json
from .contracts import Qualification


def public_qualifications(qualifications: list[Qualification]) -> list[Qualification]:
    return [Qualification(id=item.id, detail=detail) for item in qualifications
            if (detail := public_qualification_detail(item.id)) is not None]


def provider_messages(request, registry, admitted):
    evidence = [
        {"id": key, "document_id": item.document.document_id, "physical_pages": item.pages,
         "scope": source_metadata(item.document, fields=SCOPE_FIELDS),
         "warnings": source_warnings(item), "limitation_ids": limitation_ids(item.limitation_ids),
         "text": item.embedding_text}
        for key, item in admitted.items()
    ]
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": _json({
            "question": request.query, "scope_filters": request.filters.model_dump(exclude_none=True),
            "coverage_registry": public_registry(registry), "evidence": evidence,
        })},
    ]
