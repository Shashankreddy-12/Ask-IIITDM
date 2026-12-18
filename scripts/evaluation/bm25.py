"""Experiment-only BM25 over the verified Phase 5 PostgreSQL lexical corpus."""

from collections import Counter
from dataclasses import dataclass
from math import fsum, log1p
from time import perf_counter

from pydantic import BaseModel, ConfigDict, Field

from apps.api.app.retrieval.corpus import Corpus, identity
from apps.api.app.retrieval.database import NoActiveSnapshot, connect, retrieval_connection
from apps.api.app.retrieval.ingestion import _chunk_payload
from apps.api.app.retrieval.service import (
    EVIDENCE_COLUMNS, LEXICAL_CONFIG, MEMBERSHIP_SQL, SCOPE_SQL, MetadataFilters,
    RetrievalRequest, RetrievalResult, Strategy, _evidence,
)

ACTIVE_SQL = """
    SELECT s.snapshot_id, s.specification, s.limitations
    FROM retrieval.active_snapshots AS a JOIN retrieval.snapshots AS s USING (snapshot_id)
    WHERE a.configuration_id = %s
"""
SCOPE_IDS_SQL = f"SELECT c.chunk_id {MEMBERSHIP_SQL} {SCOPE_SQL}"
NORMALIZE_SQL = "SELECT tsvector_to_array(to_tsvector(%s::regconfig, %s)) AS terms"

# Compare dictionary emissions on the original text to the counts represented by
# the stored vector. This detects positional clipping and unexpected parser differences.
OCCURRENCES_SQL = f"""
    SELECT {EVIDENCE_COLUMNS}, parsed.counts AS parsed_counts, indexed.counts AS indexed_counts
    {MEMBERSHIP_SQL}
    CROSS JOIN LATERAL (
        SELECT coalesce(jsonb_object_agg(lexeme, frequency), '{{}}'::jsonb) AS counts
        FROM (
            SELECT lexeme, count(*) AS frequency
            FROM ts_debug(%(text_config)s::regconfig, c.embedding_text) AS token
            CROSS JOIN LATERAL unnest(token.lexemes) AS terms(lexeme)
            GROUP BY lexeme
        ) AS occurrences
    ) AS parsed
    CROSS JOIN LATERAL (
        SELECT coalesce(jsonb_object_agg(lexeme, cardinality(positions)), '{{}}'::jsonb) AS counts
        FROM unnest(c.search_vector)
    ) AS indexed
    WHERE m.snapshot_id = %(snapshot_id)s AND c.strategy = %(strategy)s
"""


class BM25Settings(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid", allow_inf_nan=False)

    k1: float = Field(default=1.2, gt=0)
    b: float = Field(default=0.75, ge=0, le=1)


class BM25Index:
    def __init__(self, frequencies: dict[str, dict[str, int]], settings: BM25Settings):
        self.settings = settings
        self.frequencies = frequencies
        self.lengths = {chunk_id: sum(counts.values()) for chunk_id, counts in frequencies.items()}
        self.dfs = Counter(term for counts in frequencies.values() for term in counts)
        self.n = len(frequencies)
        self.avgdl = sum(self.lengths.values()) / self.n if self.n else 0.0

    def term_statistics(self, term: str) -> dict:
        df = self.dfs[term]
        return {"df": df, "idf": log1p((self.n - df + 0.5) / (df + 0.5))}

    def _normalization(self, chunk_id: str) -> float:
        k1, b = self.settings.k1, self.settings.b
        return k1 * (1 - b + b * self.lengths[chunk_id] / self.avgdl) if self.avgdl else k1

    def _contribution(self, tf: int, idf: float, norm: float) -> float:
        return idf * (tf * (self.settings.k1 + 1) / (tf + norm)) if tf else 0.0

    def explain(self, chunk_id: str, terms) -> dict:
        counts = self.frequencies[chunk_id]
        norm = self._normalization(chunk_id)
        details = {}
        for term in sorted(set(terms)):
            stats = self.term_statistics(term)
            tf = counts.get(term, 0)
            details[term] = stats | {"tf": tf, "contribution": self._contribution(tf, stats["idf"], norm)}
        return {"length": self.lengths[chunk_id], "terms": details,
                "score": fsum(row["contribution"] for row in details.values())}

    def rank(self, terms, eligible_ids) -> list[tuple[str, float]]:
        idfs = {term: self.term_statistics(term)["idf"] for term in sorted(set(terms)) if term in self.dfs}
        if not idfs:
            return []
        ranked = []
        for chunk_id in eligible_ids:
            counts = self.frequencies[chunk_id]
            norm = self._normalization(chunk_id)
            score = fsum(self._contribution(counts[term], idf, norm) for term, idf in idfs.items() if term in counts)
            if score > 0:
                ranked.append((chunk_id, score))
        return sorted(ranked, key=lambda hit: (-hit[1], hit[0]))


def require_active(connection, configuration_id: str, snapshot_id: str) -> dict:
    row = connection.execute(ACTIVE_SQL, (configuration_id,)).fetchone()
    if row is None or row["snapshot_id"] != snapshot_id:
        raise NoActiveSnapshot("The active pointer differs from the Phase 5.1 snapshot.")
    return row


@dataclass(frozen=True)
class RankedBM25:
    terms: list[str]
    ranking: list[tuple[str, float]]
    eligible_count: int
    sql_ms: float
    rank_ms: float


class SnapshotBM25:
    @classmethod
    def load(cls, corpus: Corpus, strategy: Strategy, configuration_id: str,
             settings: BM25Settings, connection_factory=connect):
        with retrieval_connection(connection_factory) as connection, connection.transaction():
            connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            snapshot = require_active(connection, configuration_id, corpus.snapshot_id)
            if (snapshot["specification"], snapshot["limitations"]) != (corpus.specification, corpus.limitations):
                raise ValueError("The published snapshot metadata differs from the freeze.")
            records = connection.execute(OCCURRENCES_SQL, {
                "snapshot_id": corpus.snapshot_id, "strategy": strategy,
                "text_config": LEXICAL_CONFIG.text_search_configuration,
            }).fetchall()
        chunks = {chunk.chunk_id: chunk for chunk in corpus.chunks if chunk.strategy == strategy}
        if len(records) != len(chunks) or {row["chunk_id"] for row in records} != chunks.keys():
            raise ValueError("BM25 statistics require the complete frozen strategy membership.")
        rows, counts = {}, {}
        for record in records:
            chunk = chunks[record["chunk_id"]]
            expected = {
                "chunk_id": chunk.chunk_id, "sha256": chunk.sha256, "strategy": chunk.strategy,
                "embedding_text": chunk.embedding_text, "token_count": chunk.token_count,
                "provenance": _chunk_payload(chunk), "metadata": chunk.document.model_dump(mode="json"),
            }
            if any(record[key] != value for key, value in expected.items()):
                raise ValueError(f"Indexed text or provenance differs from the freeze for {chunk.chunk_id}.")
            if record["parsed_counts"] != record["indexed_counts"]:
                raise ValueError(f"Normalized occurrence counts differ from the stored vector for {chunk.chunk_id}.")
            rows[chunk.chunk_id] = expected
            counts[chunk.chunk_id] = record["parsed_counts"]
        return cls(snapshot, configuration_id, strategy, rows, BM25Index(counts, settings), connection_factory)

    def __init__(self, snapshot, configuration_id, strategy, rows, index, connection_factory):
        self.snapshot = snapshot
        self.configuration_id = configuration_id
        self.strategy = strategy
        self.rows = rows
        self.index = index
        self.connection_factory = connection_factory

    def audit(self) -> dict:
        lengths = list(self.index.lengths.values())
        return {
            "documents": self.index.n, "vocabulary": len(self.index.dfs), "total_occurrences": sum(lengths),
            "avgdl": self.index.avgdl, "min_dl": min(lengths, default=0), "max_dl": max(lengths, default=0),
            "zero_length_documents": lengths.count(0), "occurrence_verified_documents": len(self.rows),
            "occurrence_sha256": identity(self.index.frequencies),
        }

    def scope_params(self, filters: MetadataFilters) -> dict:
        return filters.model_dump() | {"snapshot_id": self.snapshot["snapshot_id"], "strategy": self.strategy}

    def search(self, request: RetrievalRequest) -> RankedBM25:
        if request.strategy != self.strategy or request.configuration_id not in (None, self.configuration_id):
            raise NoActiveSnapshot("The strategy or embedding configuration differs from the BM25 statistics.")
        started = perf_counter()
        with retrieval_connection(self.connection_factory) as connection, connection.transaction():
            connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            require_active(connection, self.configuration_id, self.snapshot["snapshot_id"])
            terms = connection.execute(
                NORMALIZE_SQL, (LEXICAL_CONFIG.text_search_configuration, request.query),
            ).fetchone()["terms"]
            eligible = [row["chunk_id"] for row in connection.execute(SCOPE_IDS_SQL, self.scope_params(request.filters))]
        if any(chunk_id not in self.rows for chunk_id in eligible):
            raise NoActiveSnapshot("The SQL scope contains chunks outside the loaded snapshot.")
        sql_done = perf_counter()
        ranking = self.index.rank(terms, eligible)
        return RankedBM25(terms, ranking, len(eligible), (sql_done - started) * 1000,
                          (perf_counter() - sql_done) * 1000)

    def result(self, request: RetrievalRequest, rows: list[dict], timings: dict) -> RetrievalResult:
        registry = self.snapshot["limitations"]
        return RetrievalResult(
            snapshot_id=self.snapshot["snapshot_id"], configuration_id=self.configuration_id,
            strategy=request.strategy, filters=request.filters, limitations=registry,
            mode=request.mode, top_k=request.top_k, results=_evidence(rows, registry), timings=timings,
        )
