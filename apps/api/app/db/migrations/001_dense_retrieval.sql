CREATE SCHEMA IF NOT EXISTS retrieval;

CREATE TABLE retrieval.documents (
    document_id text NOT NULL,
    sha256 text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    PRIMARY KEY (document_id, sha256)
);

CREATE TABLE retrieval.chunks (
    chunk_id text PRIMARY KEY CHECK (chunk_id ~ '^[0-9a-f]{64}$'),
    document_id text NOT NULL,
    sha256 text NOT NULL,
    strategy text NOT NULL CHECK (strategy IN ('fixed', 'structured')),
    embedding_text text NOT NULL CHECK (length(embedding_text) > 0),
    token_count integer NOT NULL CHECK (token_count BETWEEN 1 AND 512),
    provenance jsonb NOT NULL CHECK (jsonb_typeof(provenance) = 'object'),
    FOREIGN KEY (document_id, sha256) REFERENCES retrieval.documents (document_id, sha256)
);
CREATE INDEX chunks_strategy ON retrieval.chunks (strategy);
CREATE INDEX chunks_document ON retrieval.chunks (document_id, sha256);

CREATE TABLE retrieval.embedding_configurations (
    configuration_id text PRIMARY KEY CHECK (configuration_id ~ '^[0-9a-f]{64}$'),
    semantics jsonb NOT NULL CHECK (jsonb_typeof(semantics) = 'object'),
    CHECK (semantics ? 'dimension' AND semantics->'dimension' = '384'::jsonb)
);

CREATE TABLE retrieval.embeddings (
    chunk_id text NOT NULL REFERENCES retrieval.chunks,
    configuration_id text NOT NULL REFERENCES retrieval.embedding_configurations,
    embedding vector(384) NOT NULL CHECK (abs(vector_norm(embedding) - 1) <= 0.0001),
    runtime jsonb NOT NULL CHECK (jsonb_typeof(runtime) = 'object'),
    PRIMARY KEY (configuration_id, chunk_id)
);
CREATE INDEX embeddings_chunk ON retrieval.embeddings (chunk_id);

CREATE TABLE retrieval.snapshots (
    snapshot_id text PRIMARY KEY CHECK (snapshot_id ~ '^[0-9a-f]{64}$'),
    specification jsonb NOT NULL CHECK (jsonb_typeof(specification) = 'object'),
    limitations jsonb NOT NULL CHECK (jsonb_typeof(limitations) = 'object'),
    created_at timestamptz NOT NULL DEFAULT now()
);

-- The same PDF bytes can have independently reviewed applicability in a future snapshot.
CREATE TABLE retrieval.snapshot_documents (
    snapshot_id text NOT NULL REFERENCES retrieval.snapshots,
    document_id text NOT NULL,
    sha256 text NOT NULL,
    metadata jsonb NOT NULL CHECK (jsonb_typeof(metadata) = 'object'),
    PRIMARY KEY (snapshot_id, document_id, sha256),
    UNIQUE (snapshot_id, document_id),
    FOREIGN KEY (document_id, sha256) REFERENCES retrieval.documents (document_id, sha256)
);

CREATE TABLE retrieval.snapshot_chunks (
    snapshot_id text NOT NULL REFERENCES retrieval.snapshots,
    chunk_id text NOT NULL REFERENCES retrieval.chunks,
    PRIMARY KEY (snapshot_id, chunk_id)
);
CREATE INDEX snapshot_chunks_chunk ON retrieval.snapshot_chunks (chunk_id);

CREATE TABLE retrieval.active_snapshots (
    configuration_id text PRIMARY KEY REFERENCES retrieval.embedding_configurations,
    snapshot_id text NOT NULL REFERENCES retrieval.snapshots,
    published_at timestamptz NOT NULL DEFAULT now()
);
