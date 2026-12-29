"""Snapshot-scoped exact cosine search, PostgreSQL full-text search and rank fusion."""

from contextlib import nullcontext
from time import perf_counter
from typing import Annotated, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, field_validator

from scripts.preprocessing.models import Chunk

from .curriculum import Lookup
from .database import NoActiveSnapshot, connect, retrieval_connection
from .embeddings import EmbeddingService, InvalidText, validate_text, validate_vectors
from .fusion import HybridConfig, fuse, unique_ranks

Strategy = Literal["fixed", "structured"]
RetrievalMode = Literal["dense", "lexical", "hybrid"]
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
    academic_term: Scope | None = None

    @field_validator("programme", "cohort", "version_label", "academic_term")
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
    mode: RetrievalMode = "dense"

    @field_validator("query")
    @classmethod
    def valid_query(cls, value):
        validate_text(value)
        return value


class FusionScores(BaseModel):
    dense_rank: int | None
    lexical_rank: int | None
    dense_contribution: float
    lexical_contribution: float
    score: float


class Evidence(Chunk):
    rank: int
    cosine_distance: float | None = None
    cosine_similarity: float | None = None
    limitation_ids: list[str]
    lexical_score: float | None = Field(default=None, exclude_if=lambda value: value is None)
    rrf: FusionScores | None = Field(default=None, exclude_if=lambda value: value is None)


class RetrievalTiming(BaseModel):
    query_embedding_ms: float
    database_search_ms: float
    end_to_end_ms: float


class LexicalConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    text_search_configuration: Literal["pg_catalog.english"] = "pg_catalog.english"
    matching: Literal["or"] = "or"
    ranking: Literal["ts_rank"] = "ts_rank"
    normalization: Literal[0] = 0
    weights_d_c_b_a: tuple[float, float, float, float] = (0.1, 0.2, 0.4, 1.0)


LEXICAL_CONFIG = LexicalConfig()


class HybridCandidates(BaseModel):
    dense: list[Digest]
    lexical: list[Digest]


class RetrievalResult(BaseModel):
    curriculum: Lookup | None = Field(default=None, exclude=True)
    snapshot_id: Digest
    configuration_id: Digest
    strategy: Strategy
    filters: MetadataFilters
    limitations: dict
    timings: RetrievalTiming
    results: list[Evidence]
    mode: RetrievalMode = "dense"
    top_k: int = 5
    lexical_config: LexicalConfig | None = Field(default=None, exclude_if=lambda value: value is None)
    hybrid_config: HybridConfig | None = Field(default=None, exclude_if=lambda value: value is None)
    hybrid_candidates: HybridCandidates | None = Field(default=None, exclude_if=lambda value: value is None)


# Bind all values. Metadata equality is literal, case-sensitive and NULL-excluding
# for an active filter. Cohort matches a whole manifest list entry, including shared labels.
EVIDENCE_COLUMNS = "c.chunk_id, c.sha256, c.strategy, c.embedding_text, c.token_count, c.provenance, d.metadata"
MEMBERSHIP_SQL = """
    FROM retrieval.snapshot_chunks AS m
    JOIN retrieval.chunks AS c USING (chunk_id)
    JOIN retrieval.snapshot_documents AS d USING (snapshot_id, document_id, sha256)
"""
SCOPE_SQL = """
    WHERE m.snapshot_id = %(snapshot_id)s AND c.strategy = %(strategy)s
      AND (%(document_id)s::text IS NULL OR c.document_id = %(document_id)s)
      AND (%(document_type)s::text IS NULL OR d.metadata->>'document_type' = %(document_type)s)
      AND (%(programme)s::text IS NULL OR d.metadata->>'programme' = %(programme)s)
      AND (%(cohort)s::text IS NULL OR (d.metadata->'applicable_batches') ? %(cohort)s)
      AND (%(curriculum_year)s::integer IS NULL OR (d.metadata->>'curriculum_year')::integer = %(curriculum_year)s)
      AND (%(version_label)s::text IS NULL OR d.metadata->>'version_label' = %(version_label)s)
      AND (%(academic_term)s::text IS NULL OR d.metadata->>'academic_term' = %(academic_term)s)
"""
SEARCH_SQL = f"""
    SELECT {EVIDENCE_COLUMNS}, e.embedding <=> %(embedding)s AS distance
    {MEMBERSHIP_SQL}
    JOIN retrieval.embeddings AS e ON e.chunk_id = c.chunk_id AND e.configuration_id = %(configuration_id)s
    {SCOPE_SQL}
    ORDER BY distance, c.chunk_id COLLATE "C"
    LIMIT %(top_k)s
"""

# Parse plain text into normalized lexemes first. PostgreSQL renders each single-entry
# tsvector as a quoted lexeme with escaped quotes and backslashes. Only our OR operator
# is inserted between those operands. No lexemes yields NULL, so @@ matches no rows.
LEXICAL_SQL = f"""
    WITH query AS (
        SELECT string_agg(array_to_tsvector(ARRAY[lexeme])::text, ' | '
                          ORDER BY lexeme COLLATE "C")::tsquery AS terms
        FROM unnest(tsvector_to_array(to_tsvector('pg_catalog.english'::regconfig, %(query)s))) AS words(lexeme)
    )
    SELECT {EVIDENCE_COLUMNS},
           ts_rank(%(weights)s::real[], c.search_vector, query.terms, %(normalization)s) AS lexical_score
    {MEMBERSHIP_SQL}
    CROSS JOIN query
    {SCOPE_SQL}
      AND c.search_vector @@ query.terms
    ORDER BY lexical_score DESC, c.chunk_id COLLATE "C"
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
        distance = row.get("distance")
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
            rank=rank, cosine_distance=distance, cosine_similarity=1 - distance if distance is not None else None,
            lexical_score=row.get("lexical_score"), rrf=row.get("rrf"),
            limitation_ids=limitations, document=document, **provenance,
            **{name: row[name] for name in ("chunk_id", "sha256", "strategy", "embedding_text", "token_count")},
        ))
    return evidence


class RetrievalService:
    def __init__(self, embedder: EmbeddingService, connection_factory=connect, *,
                 hybrid_config: HybridConfig | None = None):
        self.embedder = embedder
        self.connection_factory = connection_factory
        self.hybrid_config = hybrid_config or HybridConfig()

    def retrieve(self, request: RetrievalRequest) -> RetrievalResult:
        start = perf_counter()
        uses_dense = request.mode != "lexical"
        uses_lexical = request.mode != "dense"
        hybrid = request.mode == "hybrid"
        configuration_id = request.configuration_id or self.embedder.configuration_id
        vector = None
        if uses_dense:
            if configuration_id != self.embedder.configuration_id:
                raise InvalidText("Requested configuration is incompatible with the loaded model.")
            vector = np.asarray(self.embedder.embed_query(request.query))
            validate_vectors(vector[None, ...], 1)
        embedded = perf_counter()
        dense_rows, lexical_rows = [], []
        with retrieval_connection(self.connection_factory, vector=uses_dense) as connection:
            with connection.transaction() if hybrid else nullcontext():
                if hybrid:
                    connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
                snapshot = connection.execute("""
                    SELECT s.snapshot_id, s.limitations
                    FROM retrieval.active_snapshots AS a JOIN retrieval.snapshots AS s USING (snapshot_id)
                    WHERE a.configuration_id = %s
                """, (configuration_id,)).fetchone()
                if snapshot is None:
                    raise NoActiveSnapshot("No active corpus snapshot for this embedding configuration.")
                scope = request.filters.model_dump() | {
                    "snapshot_id": snapshot["snapshot_id"], "strategy": request.strategy,
                }
                search_started = perf_counter()
                if uses_dense:
                    dense_rows = connection.execute(SEARCH_SQL, scope | {
                        "embedding": vector, "configuration_id": configuration_id,
                        "top_k": self.hybrid_config.dense_pool if hybrid else request.top_k,
                    }).fetchall()
                if uses_lexical:
                    lexical_rows = connection.execute(LEXICAL_SQL, scope | {
                        "query": request.query, "weights": list(LEXICAL_CONFIG.weights_d_c_b_a),
                        "normalization": LEXICAL_CONFIG.normalization,
                        "top_k": self.hybrid_config.lexical_pool if hybrid else request.top_k,
                    }).fetchall()
                search_ms = (perf_counter() - search_started) * 1000
        rows = dense_rows if uses_dense else lexical_rows
        candidates = None
        if hybrid:
            dense, lexical = unique_ranks(dense_rows), unique_ranks(lexical_rows)
            candidates = HybridCandidates(dense=list(dense), lexical=list(lexical))
            rows = []
            for hit in fuse(dense, lexical, self.hybrid_config)[:request.top_k]:
                rows.append(hit.row | {
                    "lexical_score": hit.lexical.row["lexical_score"] if hit.lexical else None,
                    "rrf": FusionScores(
                        dense_rank=hit.dense.rank if hit.dense else None,
                        lexical_rank=hit.lexical.rank if hit.lexical else None,
                        dense_contribution=float(hit.dense_contribution),
                        lexical_contribution=float(hit.lexical_contribution), score=float(hit.score),
                    ),
                })
        results = _evidence(rows, snapshot["limitations"])
        return RetrievalResult(
            snapshot_id=snapshot["snapshot_id"], configuration_id=configuration_id,
            limitations=snapshot["limitations"], strategy=request.strategy, filters=request.filters,
            mode=request.mode, top_k=request.top_k, results=results,
            lexical_config=LEXICAL_CONFIG if uses_lexical else None,
            hybrid_config=self.hybrid_config if hybrid else None, hybrid_candidates=candidates,
            timings=RetrievalTiming(
                query_embedding_ms=(embedded - start) * 1000 if uses_dense else 0.0, database_search_ms=search_ms,
                end_to_end_ms=(perf_counter() - start) * 1000,
            ),
        )


_default_service = RetrievalService(EmbeddingService())


def retrieval_service() -> RetrievalService:
    return _default_service
