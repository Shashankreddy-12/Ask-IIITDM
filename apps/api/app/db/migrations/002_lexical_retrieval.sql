-- Generated for both existing and newly ingested chunks from the original eligible text.
ALTER TABLE retrieval.chunks
    ADD COLUMN search_vector tsvector GENERATED ALWAYS AS
        (to_tsvector('pg_catalog.english'::regconfig, embedding_text)) STORED;

CREATE INDEX chunks_search_vector_gin ON retrieval.chunks USING gin (search_vector);
ANALYZE retrieval.chunks;
