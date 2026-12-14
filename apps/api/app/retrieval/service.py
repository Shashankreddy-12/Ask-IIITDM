"""Exact cosine search with explicit scope and snapshot selection."""

from time import perf_counter
from typing import Annotated, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, field_validator

from scripts.preprocessing.models import Chunk

from .database import NoActiveSnapshot, connect, vector_connection
from .embeddings import EmbeddingService, InvalidText, validate_text, validate_vectors

Strategy = Literal["fixed", "structured"]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Scope = Annotated[str, Field(min_length=1, max_length=240)]


class MetadataFilters(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)

    document_id: Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,79}$")] | None = None
    document_type: Literal["curriculum", "ordinance", "circular", "calendar", "handbook", "faq"] | None = None
    programme: Scope | None = None
    cohort: Scope | None = None
    curriculum_year: Annotated[int, Field(ge=1900, le=2200)] | None = None
    version_label: Scope | None = None

    @field_validator("programme", "cohort", "version_label")
    @classmethod
    def valid_scope(cls, value):
        if value is not None:
            validate_text(value)
            if any(ord(c) < 32 or ord(c) == 127 for c in value):
                raise ValueError("Scope labels must be single-line text.")
        return value


class RetrievalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    query: str = Field(min_length=1, max_length=8192)
    strategy: Strategy
    top_k: int = Field(default=5, ge=1, le=50)
    filters: MetadataFilters = Field(default_factory=MetadataFilters)
    configuration_id: Digest | None = None

    @field_validator("query")
    @classmethod
    def valid_query(cls, value):
        validate_text(value)
        return value


class Evidence(Chunk):
    rank: int
    cosine_distance: float
    cosine_similarity: float
    limitation_ids: list[str]


class RetrievalTiming(BaseModel):
    query_embedding_ms: float
    database_search_ms: float
    end_to_end_ms: float


class RetrievalResult(BaseModel):
    snapshot_id: Digest
    configuration_id: Digest
    strategy: Strategy
    filters: MetadataFilters
    limitations: dict
    timings: RetrievalTiming
    results: list[Evidence]


# Bind all values. Metadata equality is literal, case-sensitive and NULL-excluding
# for an active filter. Cohort matches a whole manifest list entry, including shared labels.
SEARCH_SQL = """
    SELECT c.chunk_id, c.sha256, c.strategy, c.embedding_text, c.token_count, c.provenance,
           d.metadata, e.embedding <=> %(embedding)s AS distance
    FROM retrieval.snapshot_chunks AS m
    JOIN retrieval.chunks AS c USING (chunk_id)
    JOIN retrieval.snapshot_documents AS d USING (snapshot_id, document_id, sha256)
    JOIN retrieval.embeddings AS e ON e.chunk_id = c.chunk_id AND e.configuration_id = %(configuration_id)s
    WHERE m.snapshot_id = %(snapshot_id)s AND c.strategy = %(strategy)s
      AND (%(document_id)s::text IS NULL OR c.document_id = %(document_id)s)
      AND (%(document_type)s::text IS NULL OR d.metadata->>'document_type' = %(document_type)s)
      AND (%(programme)s::text IS NULL OR d.metadata->>'programme' = %(programme)s)
      AND (%(cohort)s::text IS NULL OR (d.metadata->'applicable_batches') ? %(cohort)s)
      AND (%(curriculum_year)s::integer IS NULL OR (d.metadata->>'curriculum_year')::integer = %(curriculum_year)s)
      AND (%(version_label)s::text IS NULL OR d.metadata->>'version_label' = %(version_label)s)
    ORDER BY distance, c.chunk_id COLLATE "C"
    LIMIT %(top_k)s
"""


def matches_filters(document, filters: MetadataFilters) -> bool:
    """Independent scope assertion for diagnostic measurements."""
    for key, expected in filters.model_dump(exclude_none=True).items():
        if key == "cohort":
            if expected not in (document.applicable_batches or []):
                return False
        elif getattr(document, key) != expected:
            return False
    return True


def _evidence(rows: list[dict], registry: dict) -> list[Evidence]:
    evidence = []
    for rank, row in enumerate(rows, 1):
        distance = row["distance"]
        document = row["metadata"]
        provenance = row["provenance"]
        limitations = [
            entry["id"] for entry in registry["limitations"]
            if any(source["document_id"] == document["document_id"]
                   and (source.get("scope") == "document"
                        or set(source.get("pages", ())).intersection(provenance["pages"]))
                   for source in entry["sources"])
        ]
        evidence.append(Evidence(
            rank=rank, cosine_distance=distance, cosine_similarity=1 - distance,
            limitation_ids=limitations, document=document, **provenance,
            **{name: row[name] for name in ("chunk_id", "sha256", "strategy", "embedding_text", "token_count")},
        ))
    return evidence


class RetrievalService:
    def __init__(self, embedder: EmbeddingService, connection_factory=connect):
        self.embedder = embedder
        self.connection_factory = connection_factory

    def retrieve(self, request: RetrievalRequest) -> RetrievalResult:
        start = perf_counter()
        configuration_id = self.embedder.configuration_id
        if request.configuration_id not in (None, configuration_id):
            raise InvalidText("Requested configuration is incompatible with the loaded model.")
        vector = np.asarray(self.embedder.embed_query(request.query))
        validate_vectors(vector[None, ...], 1)
        embedded = perf_counter()
        with vector_connection(self.connection_factory) as connection:
            snapshot = connection.execute("""
                SELECT s.snapshot_id, s.limitations
                FROM retrieval.active_snapshots AS a JOIN retrieval.snapshots AS s USING (snapshot_id)
                WHERE a.configuration_id = %s
            """, (configuration_id,)).fetchone()
            if snapshot is None:
                raise NoActiveSnapshot("No active corpus snapshot for this embedding configuration.")
            search_started = perf_counter()
            rows = connection.execute(SEARCH_SQL, request.filters.model_dump() | {
                "snapshot_id": snapshot["snapshot_id"], "configuration_id": configuration_id,
                "embedding": vector, "strategy": request.strategy, "top_k": request.top_k,
            }).fetchall()
            search_ms = (perf_counter() - search_started) * 1000
        results = _evidence(rows, snapshot["limitations"])
        return RetrievalResult(
            snapshot_id=snapshot["snapshot_id"], configuration_id=configuration_id,
            limitations=snapshot["limitations"], strategy=request.strategy, filters=request.filters,
            results=results, timings=RetrievalTiming(
                query_embedding_ms=(embedded - start) * 1000, database_search_ms=search_ms,
                end_to_end_ms=(perf_counter() - start) * 1000,
            ),
        )


_default_service = RetrievalService(EmbeddingService())


def retrieval_service() -> RetrievalService:
    return _default_service
