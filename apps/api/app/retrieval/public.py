"""Student-accessible retrieval response and its explicit projection."""

from datetime import date

from pydantic import BaseModel, Field

from scripts.preprocessing.models import Span
from ..public_metadata import limitation_ids, public_registry, source_metadata, source_warnings
from .service import Digest, FusionScores, MetadataFilters, RetrievalMode, RetrievalResult, RetrievalTiming, Strategy


class PublicDocument(BaseModel):
    document_id: str
    title: str
    document_type: str
    programme: str | None
    department: str | None
    publication_date: date | None
    effective_from: date | None
    effective_to: date | None
    applicable_batches: list[str] | None
    academic_term: str | None
    curriculum_year: int | None
    version_label: str | None
    source_url: str


class PublicEvidence(BaseModel):
    chunk_id: Digest
    document: PublicDocument
    sha256: Digest
    page_start: int
    page_end: int
    pages: list[int]
    sources: list[Span]
    embedding_text: str
    strategy: Strategy
    warnings: list[str]
    limitation_ids: list[str]
    rank: int
    cosine_distance: float | None
    cosine_similarity: float | None
    lexical_score: float | None = Field(default=None, exclude_if=lambda value: value is None)
    rrf: FusionScores | None = Field(default=None, exclude_if=lambda value: value is None)


class PublicRetrievalResult(BaseModel):
    snapshot_id: Digest
    configuration_id: Digest
    strategy: Strategy
    filters: MetadataFilters
    limitations: dict
    timings: RetrievalTiming
    results: list[PublicEvidence]
    mode: RetrievalMode
    top_k: int


def public_retrieval(result: RetrievalResult) -> PublicRetrievalResult:
    hits = []
    outbound_fields = set(PublicEvidence.model_fields) - {"document", "warnings", "limitation_ids"}
    for item in result.results:
        hits.append(PublicEvidence(
            **item.model_dump(include=outbound_fields),
            document=PublicDocument(**source_metadata(item.document), source_url=item.document.source_url),
            warnings=source_warnings(item), limitation_ids=limitation_ids(item.limitation_ids),
        ))
    envelope = result.model_dump(include=set(PublicRetrievalResult.model_fields) - {"results", "limitations"})
    return PublicRetrievalResult(**envelope, results=hits, limitations=public_registry(result.limitations))
