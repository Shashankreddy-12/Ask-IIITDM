"""Reuse compatible vectors, then commit evidence, membership and publication together."""

from collections import Counter
from dataclasses import dataclass
from time import perf_counter

import numpy as np
from psycopg.types.json import Jsonb

from .corpus import Corpus, load_frozen_corpus
from .database import INGESTION_LOCK, connect, vector_connection
from .embeddings import EmbeddingService, InferenceError, InvalidText, ModelUnavailable, validate_vectors


class IngestionError(RuntimeError):
    def __init__(self, message: str, affected_chunks=()):
        super().__init__(message)
        self.affected_chunks = list(affected_chunks)


@dataclass(frozen=True)
class IngestionReport:
    snapshot_id: str
    configuration_id: str
    artifact_hashes: dict
    source_pdf_hashes: dict
    expected_counts: dict
    indexed_counts: dict
    generated: int
    reused: int
    failed_records: int
    removed_from_previous: int
    inactive_embeddings: int
    vector_checks: dict
    storage_bytes: dict
    timing_seconds: dict
    runtime: dict


def reusable_embeddings(connection, chunk_ids: list[str], configuration_id: str) -> set[str]:
    rows = connection.execute("""
        SELECT chunk_id, embedding
        FROM retrieval.embeddings
        WHERE configuration_id = %s AND chunk_id = ANY(%s)
    """, (configuration_id, chunk_ids)).fetchall()
    if rows:
        validate_vectors(np.stack([row["embedding"] for row in rows]), len(rows))
    return {row["chunk_id"] for row in rows}


def _chunk_payload(chunk) -> dict:
    return chunk.model_dump(mode="json", exclude={
        "chunk_id", "document", "sha256", "strategy", "embedding_text", "token_count",
    })


def _verify_publication(connection, corpus: Corpus, snapshot_id: str, configuration_id: str):
    document_rows = connection.execute("""
        SELECT document_id, sha256, metadata FROM retrieval.snapshot_documents WHERE snapshot_id = %s
    """, (snapshot_id,)).fetchall()
    if {row["document_id"]: (row["sha256"], row["metadata"]) for row in document_rows} != {
        key: (digest, doc.model_dump(mode="json")) for key, (doc, digest) in corpus.documents.items()
    }:
        raise IngestionError("Database document provenance differs from the frozen manifest.")

    actual = connection.execute("""
        SELECT c.chunk_id, c.document_id, c.sha256, c.strategy, c.embedding_text, c.token_count, c.provenance
        FROM retrieval.snapshot_chunks AS m
        JOIN retrieval.chunks AS c USING (chunk_id)
        JOIN retrieval.snapshot_documents AS d USING (snapshot_id, document_id, sha256)
        JOIN retrieval.embeddings AS e ON e.chunk_id = c.chunk_id AND e.configuration_id = %s
        WHERE m.snapshot_id = %s
    """, (configuration_id, snapshot_id)).fetchall()
    expected = {
        c.chunk_id: (c.document.document_id, c.sha256, c.strategy, c.embedding_text,
                     c.token_count, _chunk_payload(c))
        for c in corpus.chunks
    }
    fields = ("document_id", "sha256", "strategy", "embedding_text", "token_count", "provenance")
    membership_count = connection.execute(
        "SELECT count(*) AS n FROM retrieval.snapshot_chunks WHERE snapshot_id = %s", (snapshot_id,),
    ).fetchone()["n"]
    if membership_count != len(expected) or {
        row["chunk_id"]: tuple(row[field] for field in fields) for row in actual
    } != expected:
        raise IngestionError("Database membership, embeddings, or chunk provenance is incomplete or inconsistent.")

    vector_checks = connection.execute("""
        SELECT count(*) AS count, min(vector_dims(embedding)) AS min_dimension,
               max(vector_dims(embedding)) AS max_dimension, min(vector_norm(embedding)) AS min_norm,
               max(vector_norm(embedding)) AS max_norm, sum(pg_column_size(embedding)) AS vector_bytes
        FROM retrieval.snapshot_chunks JOIN retrieval.embeddings USING (chunk_id)
        WHERE snapshot_id = %s AND configuration_id = %s
    """, (snapshot_id, configuration_id)).fetchone()
    counts = dict(Counter(row["strategy"] for row in actual))
    return counts, vector_checks


def publish_snapshot(connection, corpus: Corpus, embedder, generated: dict[str, np.ndarray]) -> dict:
    """Publish only when the entire corpus round-trips with the requested vectors."""
    snapshot_id, configuration_id = corpus.snapshot_id, embedder.configuration_id
    documents = [(key, digest, doc.model_dump(mode="json"))
                 for key, (doc, digest) in corpus.documents.items()]
    with connection.transaction(), connection.cursor() as cursor:
        cursor.execute("""
            INSERT INTO retrieval.embedding_configurations VALUES (%s, %s) ON CONFLICT DO NOTHING
        """, (configuration_id, Jsonb(embedder.configuration)))
        saved = cursor.execute("""
            SELECT semantics FROM retrieval.embedding_configurations WHERE configuration_id = %s
        """, (configuration_id,)).fetchone()
        if saved["semantics"] != embedder.configuration:
            raise IngestionError("Embedding configuration identity collision.")

        new_snapshot = cursor.execute("""
            INSERT INTO retrieval.snapshots (snapshot_id, specification, limitations)
            VALUES (%s, %s, %s) ON CONFLICT DO NOTHING RETURNING snapshot_id
        """, (snapshot_id, Jsonb(corpus.specification), Jsonb(corpus.limitations))).fetchone()
        if new_snapshot:
            cursor.executemany("""
                INSERT INTO retrieval.documents VALUES (%s, %s) ON CONFLICT DO NOTHING
            """, [(key, digest) for key, digest, _ in documents])
            cursor.executemany("""
                INSERT INTO retrieval.snapshot_documents VALUES (%s, %s, %s, %s)
            """, [(snapshot_id, key, digest, Jsonb(metadata)) for key, digest, metadata in documents])
            cursor.executemany("""
                INSERT INTO retrieval.chunks (chunk_id, document_id, sha256, strategy, embedding_text,
                                              token_count, provenance)
                VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING
            """, [(c.chunk_id, c.document.document_id, c.sha256, c.strategy, c.embedding_text,
                   c.token_count, Jsonb(_chunk_payload(c))) for c in corpus.chunks])
            cursor.executemany("""
                INSERT INTO retrieval.snapshot_chunks VALUES (%s, %s)
            """, [(snapshot_id, c.chunk_id) for c in corpus.chunks])
        else:
            saved = cursor.execute("""
                SELECT specification, limitations FROM retrieval.snapshots WHERE snapshot_id = %s
            """, (snapshot_id,)).fetchone()
            if saved != {"specification": corpus.specification, "limitations": corpus.limitations}:
                raise IngestionError("Corpus snapshot identity collision.")

        if generated:
            runtime = Jsonb(embedder.runtime)
            cursor.executemany("""
                INSERT INTO retrieval.embeddings (chunk_id, configuration_id, embedding, runtime)
                VALUES (%s, %s, %s, %s)
            """, [(key, configuration_id, vector, runtime) for key, vector in generated.items()])
        counts, checks = _verify_publication(connection, corpus, snapshot_id, configuration_id)
        removed = cursor.execute("""
            SELECT count(*) AS n
            FROM retrieval.active_snapshots AS a
            JOIN retrieval.snapshot_chunks AS old USING (snapshot_id)
            WHERE a.configuration_id = %s AND NOT EXISTS (
                SELECT 1 FROM retrieval.snapshot_chunks WHERE snapshot_id = %s AND chunk_id = old.chunk_id
            )
        """, (configuration_id, snapshot_id)).fetchone()["n"]
        inactive = cursor.execute("""
            SELECT count(*) AS n FROM retrieval.embeddings AS e
            WHERE configuration_id = %s AND NOT EXISTS (
                SELECT 1 FROM retrieval.snapshot_chunks WHERE snapshot_id = %s AND chunk_id = e.chunk_id
            )
        """, (configuration_id, snapshot_id)).fetchone()["n"]
        cursor.execute("""
            INSERT INTO retrieval.active_snapshots (configuration_id, snapshot_id) VALUES (%s, %s)
            ON CONFLICT (configuration_id) DO UPDATE SET snapshot_id = EXCLUDED.snapshot_id, published_at = now()
            WHERE retrieval.active_snapshots.snapshot_id <> EXCLUDED.snapshot_id
        """, (configuration_id, snapshot_id))
        storage = cursor.execute("""
            SELECT relname, pg_total_relation_size(oid) AS bytes
            FROM pg_class WHERE relnamespace = 'retrieval'::regnamespace AND relkind = 'r'
        """).fetchall()
    return dict(indexed_counts=counts, vector_checks=checks, removed_from_previous=removed,
                inactive_embeddings=inactive, storage_bytes={r["relname"]: r["bytes"] for r in storage})


def ingest(embedder: EmbeddingService, *, corpus_loader=load_frozen_corpus, connection_factory=connect):
    start = perf_counter()
    corpus = corpus_loader()
    verified = perf_counter()
    with vector_connection(connection_factory) as connection:
        # A session lock serializes ingestions without keeping a transaction open during CPU work.
        # pg_try also avoids queueing a second long-running inference job.
        if not connection.execute(
            "SELECT pg_try_advisory_lock(%s) AS locked", (INGESTION_LOCK,),
        ).fetchone()["locked"]:
            raise IngestionError("An ingestion is already running in this database.")
        reuse = reusable_embeddings(connection, [c.chunk_id for c in corpus.chunks], embedder.configuration_id)
        reused = [c for c in corpus.chunks if c.chunk_id in reuse]
        pending = [c for c in corpus.chunks if c.chunk_id not in reuse]
        generated = {}
        inference_start = perf_counter()
        for generate, chunks in ((False, reused), (True, pending)):
            for start_index in range(0, len(chunks), embedder.batch_size):
                batch = chunks[start_index:start_index + embedder.batch_size]
                ids = [c.chunk_id for c in batch]
                texts = [c.embedding_text for c in batch]
                counts = [c.token_count for c in batch]
                try:
                    if generate:
                        vectors = validate_vectors(embedder.embed_documents(texts, counts), len(batch))
                        generated.update(zip(ids, vectors, strict=True))
                    else:
                        embedder.verify_document_tokens(texts, counts)
                except (InferenceError, InvalidText, ModelUnavailable) as exc:
                    raise IngestionError(str(exc), ids) from exc
        runtime = embedder.runtime
        publication_start = perf_counter()
        published = publish_snapshot(connection, corpus, embedder, generated)
    end = perf_counter()
    return IngestionReport(
        snapshot_id=corpus.snapshot_id, configuration_id=embedder.configuration_id,
        artifact_hashes=corpus.specification["hashes"], source_pdf_hashes=corpus.specification["pdf_hashes"],
        expected_counts=corpus.counts, generated=len(generated), reused=len(reused), failed_records=0,
        timing_seconds={"verify_frozen": verified - start, "reuse_lookup": inference_start - verified,
                        "tokenization_and_inference": publication_start - inference_start,
                        "publish": end - publication_start, "total": end - start},
        runtime=runtime, **published,
    )
