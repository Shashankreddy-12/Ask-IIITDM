"""Capture PostgreSQL lexical parser and production-query plan diagnostics."""

from argparse import ArgumentParser
from pathlib import Path

from apps.api.app.retrieval.database import connect
from apps.api.app.retrieval.embeddings import EmbeddingService
from apps.api.app.retrieval.service import LEXICAL_CONFIG, LEXICAL_SQL, MetadataFilters
from scripts.evaluate import output_path, save


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    path = output_path(args.output)
    configuration_id = EmbeddingService().configuration_id
    cases = (
        ("exact_code", "25CS3001", MetadataFilters()),
        ("scoped_code", "25CS3005?", MetadataFilters(document_id="bt-cse-ai-2025")),
        ("broad_or", "What is the course structure and registration process?", MetadataFilters()),
    )
    with connect() as connection:
        snapshot = connection.execute(
            "SELECT snapshot_id FROM retrieval.active_snapshots WHERE configuration_id = %s", (configuration_id,)
        ).fetchone()
        if snapshot is None:
            parser.exit(2, "No active snapshot for the pinned configuration.\n")
        tokens = connection.execute("""
            SELECT alias, token, dictionary::text, lexemes
            FROM ts_debug('pg_catalog.english', %s)
        """, ("25CS3001, 25CS3005; R.26.5, NSS, IIITDM, B.Tech, credit-transfer, on-duty",)).fetchall()
        catalog = connection.execute("""
            SELECT pg_get_indexdef(indexrelid) AS definition, indisvalid AS valid
            FROM pg_index WHERE indexrelid = 'retrieval.chunks_search_vector_gin'::regclass
        """).fetchone()
        plans = {}
        for name, query, filters in cases:
            params = filters.model_dump() | snapshot | {
                "query": query, "strategy": "fixed", "top_k": 20,
                "weights": list(LEXICAL_CONFIG.weights_d_c_b_a), "normalization": LEXICAL_CONFIG.normalization,
            }
            report = connection.execute("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + LEXICAL_SQL, params).fetchone()
            plans[name] = {"query": query, "filters": filters.model_dump(exclude_none=True),
                           "plan": report["QUERY PLAN"][0]}
    save(path, snapshot | {"configuration_id": configuration_id, "index": catalog, "tokens": tokens, "plans": plans})
    print(f"Saved {path}")


if __name__ == "__main__":
    main()
