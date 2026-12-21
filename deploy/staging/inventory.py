"""Read-only comparison for the pinned snapshot and the logical backup."""

from hashlib import sha256
import json
from pathlib import Path

from apps.api.app.retrieval.corpus import load_frozen_corpus
from apps.api.app.retrieval.embeddings import EmbeddingService
from apps.api.app.retrieval.ingestion import _verify_publication

SNAPSHOT = "36bacfde4ae495d28bff35a55cdb73c60f354b384807ec04f607927b845a4fd9"
CONFIGURATION = "48f748620b41c3db9b6a4dec548473001a750cb1ab965cf70bef7a8e8c60a490"
HISTORICAL = "e4d1c9ed32416de681581bd6c41a19df01fab1b96b8661d94baab018012ee4ec"

# Sort by bytewise identity and include pgvector's binary send representation.
# The digest definition is separate from the historical aggregate receipt.
CONTENT_SQL = """
SELECT payload::text FROM (
    SELECT 'active' AS kind, configuration_id AS id, to_jsonb(a) AS payload
      FROM retrieval.active_snapshots a
    UNION ALL
    SELECT 'configuration', configuration_id, to_jsonb(e)
      FROM retrieval.embedding_configurations e
    UNION ALL
    SELECT 'snapshot', snapshot_id, jsonb_build_object('snapshot_id', snapshot_id,
        'specification', specification, 'limitations', limitations)
      FROM retrieval.snapshots
    UNION ALL
    SELECT 'document', snapshot_id || '/' || document_id, to_jsonb(d)
      FROM retrieval.snapshot_documents d
    UNION ALL
    SELECT 'chunk', m.snapshot_id || '/' || c.chunk_id, jsonb_build_object(
        'snapshot_id', m.snapshot_id, 'chunk', to_jsonb(c), 'configuration', e.configuration_id,
        'embedding_be', encode(vector_send(e.embedding), 'hex'))
      FROM retrieval.snapshot_chunks m JOIN retrieval.chunks c USING (chunk_id)
      JOIN retrieval.embeddings e USING (chunk_id)
) inventory ORDER BY kind COLLATE "C", id COLLATE "C", (payload->>'configuration') COLLATE "C"
"""

AGGREGATES_SQL = f"""
SELECT jsonb_build_object(
    'active', (SELECT to_jsonb(a) FROM (
       SELECT snapshot_id FROM retrieval.active_snapshots WHERE configuration_id = '{CONFIGURATION}') a),
    'counts', (SELECT jsonb_object_agg(strategy, n) FROM (
       SELECT strategy, count(*) AS n FROM retrieval.snapshot_chunks JOIN retrieval.chunks USING (chunk_id)
       WHERE snapshot_id = '{SNAPSHOT}' GROUP BY strategy) c),
    'vectors', (SELECT to_jsonb(v) FROM (
       SELECT count(*) AS count, min(vector_dims(embedding)) AS min_dimension,
              max(vector_dims(embedding)) AS max_dimension, min(vector_norm(embedding)) AS min_norm,
              max(vector_norm(embedding)) AS max_norm, sum(pg_column_size(embedding)) AS vector_bytes
       FROM retrieval.snapshot_chunks JOIN retrieval.embeddings USING (chunk_id)
       WHERE snapshot_id = '{SNAPSHOT}' AND configuration_id = '{CONFIGURATION}') v),
    'configuration_id', '{CONFIGURATION}')
"""

VERSIONS_SQL = """
SELECT current_setting('server_version') AS postgres,
       (SELECT extversion FROM pg_extension WHERE extname = 'vector') AS pgvector,
       (SELECT system_identifier::text FROM pg_control_system()) AS system_id,
       current_database() AS database, current_user AS role
"""


def historical_inventory():
    archive = Path("data/processed/phase6a1-inventory.json").read_bytes()
    if sha256(archive).hexdigest() != HISTORICAL:
        raise ValueError("Historical inventory receipt mismatch.")
    return json.loads(archive)


def source_inventory(connection):
    corpus = load_frozen_corpus()
    config = EmbeddingService()
    if corpus.snapshot_id != SNAPSHOT or config.configuration_id != CONFIGURATION:
        raise ValueError("Frozen snapshot or configuration differs from the approved pin.")
    with connection.transaction():
        connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        versions = connection.execute(VERSIONS_SQL).fetchone()
        active = connection.execute("SELECT snapshot_id FROM retrieval.active_snapshots WHERE configuration_id = %s", (CONFIGURATION,)).fetchone()
        stored = connection.execute("SELECT specification, limitations FROM retrieval.snapshots WHERE snapshot_id = %s", (SNAPSHOT,)).fetchone()
        semantics = connection.execute("SELECT semantics FROM retrieval.embedding_configurations WHERE configuration_id = %s", (CONFIGURATION,)).fetchone()
        if (active != {"snapshot_id": SNAPSHOT} or
                stored != {"specification": corpus.specification, "limitations": corpus.limitations} or
                semantics != {"semantics": config.configuration}):
            raise ValueError("Active corpus metadata differs from the frozen snapshot.")
        counts, vectors = _verify_publication(connection, corpus, SNAPSHOT, CONFIGURATION)
        aggregates = {"active": active, "counts": counts, "vectors": vectors, "configuration_id": CONFIGURATION}
        if aggregates != historical_inventory():
            raise ValueError("Source differs from the historical vector inventory.")
        content = sha256()
        for row in connection.execute(CONTENT_SQL):
            content.update(row["payload"].encode("utf-8") + b"\n")
    return {"versions": versions, "aggregates": aggregates, "historical_sha256": HISTORICAL,
            "vector_and_provenance_sha256": content.hexdigest()}
