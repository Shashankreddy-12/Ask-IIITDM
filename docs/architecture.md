# Local backend architecture

## Runtime boundary

A local client calls Uvicorn and FastAPI on `127.0.0.1:8000`. The host Python process uses psycopg to reach PostgreSQL through the Compose port on `127.0.0.1:5432` by default. Only the database runs in Docker. The host process loads the local Sentence Transformers model on first retrieval.

| Component | Responsibility |
| --- | --- |
| [main.py](../apps/api/app/main.py) | Map liveness and readiness results to small HTTP responses. |
| [config.py](../apps/api/app/core/config.py) | Locate the root `.env` from the module path and load the secret URL with Pydantic Settings. |
| [readiness.py](../apps/api/app/db/readiness.py) | Open a bounded connection, query the extension catalog and close the connection. |
| [Compose](../docker-compose.yml) | Supply the database environment, loopback port, named volume, initialization script and health check. |
| [Retrieval service](../apps/api/app/retrieval/service.py) | Serve the Python, CLI and HTTP entry points with shared validation, scope filters and evidence ranking. |

## Probe behavior

`/health` makes no external calls. A database outage leaves this endpoint available. The synchronous `/ready` dependency runs in FastAPI's worker thread pool. It opens one connection per probe with a three-second connection timeout and sets a three-second PostgreSQL statement timeout. These are separate limits. The context manager closes the connection on normal return and on exceptions.

A row for `vector` in `pg_extension` proves the configured database accepted a query and has the extension installed. A missing row, configuration validation failure or driver error produces a generic 503 response. The application does not log exception details or the connection string. The independent smoke script also exercises the distance operator.

## Database lifecycle

The [pgvector project's image](https://github.com/pgvector/pgvector#docker) supplies the extension binaries. `CREATE EXTENSION IF NOT EXISTS vector` enables them in the initialized database. Compose checks TCP readiness with `pg_isready`. The named volume retains the PostgreSQL data directory across container recreation. The `pg16` tag follows PostgreSQL 16 image updates, so exact patch and extension versions may change on a new pull.

The development bootstrap role is local to this setup. A deployed service will require a separate least-privilege application role. Phase 2 applies [its migration](../apps/api/app/db/migrations/001_dense_retrieval.sql) explicitly to the existing database using `python -m scripts.retrieval migrate`. The runner records the migration version under a transaction lock and works with an initialized volume.

## Offline preprocessing

Phase 1 is frozen and approved for limited development use. The [coverage limitations registry](../data/coverage_limitations.json) and [frozen baseline](../data/preprocessing_baseline.json) define the available evidence and its reproducibility record. Future answers must respect source scope, quarantine, and the safe answering behaviour recorded for each limitation. Unrestricted release readiness remains incomplete.

The preprocessing CLI checks each source against the Phase 0C audit, then reads physical pages with PyMuPDF. It retains native text, geometry, structured table groups and OCR evidence. A PDF hash protects every reviewed exception. Publishing reviewed OCR also requires a match on the OCR transcript hash. Calendar dates are reconstructed from grid coordinates, month headers and printed weekdays. The three original calendar grids and their term labels remain the citation sources.

Cleaning preserves source spelling and academic identifiers. Chunk spans are half-open character offsets into the numbered segments in the cleaned page JSONL. Fixed windows use BGE token offsets and can span adjacent pages of one document. The structured strategy uses clause and table boundaries, repeats the available table header, and records any row it must withhold because the row exceeds 512 tokens. Both strategies count the final text with special tokens and any prefix.

Each strategy uses the same quality gate before chunking. Review pages, blank pages and photo pages keep their page records. The misconduct policy has a reviewed opening passage and a separate record of the unresolved sanction grids. The structured strategy uses the overlap setting only as part of the recorded configuration. Fixed windows use it to select the next token offset.

## Phase 2 dense retrieval

```mermaid
flowchart LR
    F[Frozen PDFs, JSONL and manifest] --> V[Verify hashes, eligibility and provenance]
    V --> B[Validate model inputs and encode missing chunks]
    B --> P[Validate and publish complete snapshot]
    P --> DB[(PostgreSQL and pgvector)]
    C[Python, CLI or POST /retrieve] --> Q[Encode query with BGE instruction]
    Q --> DB
    DB --> R[Ranked evidence and snapshot limitations]
```

Documents identify PDF bytes by original document ID and SHA-256. Snapshot document metadata preserves each frozen manifest record, including unknown scope, dates, verification notes and calendar naming discrepancies. Chunks reference the PDF identity and retain their original IDs and exact text. Source spans, section paths, tokenization settings, page lists and warnings round-trip as typed JSON data. The embedding table keys a `vector(384)` and its generating runtime by chunk and semantic configuration. A different output dimension needs a deliberate schema migration.

The snapshot ID hashes the baseline, preprocessing settings, artifact bytes, PDFs and coverage registry. Snapshot membership is independent of embeddings. A session advisory lock serializes ingestion while the model runs with autocommit. One transaction inserts missing rows, verifies complete round-trip membership and provenance, and updates the active pointer for the selected embedding configuration. A reader uses the same immutable snapshot ID for scope and evidence even if another ingestion publishes during its search. Previously published chunks can remain stored and are searchable only through the active membership for the requested configuration.

The dense model is `BAAI/bge-small-en-v1.5` at revision `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a`. It produces 384-dimensional float32 vectors with checkpoint CLS pooling and L2 normalization on CPU. The verified runtime used batch size 32 and four threads. The service verifies the actual unpadded IDs including special tokens, rejects input over 512 tokens and sends the verified features into the model. Query text receives one BGE instruction. Document text is passed verbatim. Inference loads the local cache, checks the pinned artifact hashes and disables remote code. [Pinned model files](https://huggingface.co/BAAI/bge-small-en-v1.5/tree/5c38ec7c405ec4b44b94cc5a9bb96e735b38267a) · [Runtime package pins](../apps/api/requirements-retrieval.txt)

### Scope and result contract

- Both interfaces require `fixed` or `structured` and use the same Python service. The optional configuration ID must match the current model. Query input is bounded at 8,192 characters and 512 model tokens including special tokens and the instruction.
- Filters are ANDed, exact and case-sensitive after removing surrounding whitespace. Document ID and type match the recorded identity. Programme and version label match literal manifest fields. Curriculum year does not infer a cohort.
- A cohort must match an entire `applicable_batches` entry. A shared label such as `All UG, DD and PG batches` is selectable as written. A specific label such as `UG/DD 2026` has no implicit expansion to shared or unknown scopes. A filtered field with unknown scope is excluded. Without programme or cohort filters, shared and unknown scopes remain discoverable with their original metadata.
- PostgreSQL ranks only eligible active rows with `<=>` and breaks ties by ascending chunk ID in C collation. Similarity is one minus cosine distance. The development schema contains relational indexes for exact search.
- Each result preserves its official URL, exact chunk text and one-based physical pages. Its half-open source offsets address cleaned segments. `limitation_ids` link to entries in the complete snapshot `limitations` registry returned on every response, including empty results. Downstream answer generation should evaluate that full registry alongside chunk warnings and manifest notes, since held evidence can never produce a result to carry its own warning.

## Later retrieval and answering

The next phase requires an agreed answer model, a citation contract based on source IDs and physical spans, and policies for unresolved scope, conflicting evidence, and abstention. Lexical and hybrid search and reranking remain later experiments. Keep the exact dense run available as a comparison baseline. [Phase 3 prerequisites](PROJECT_STATE.md#9-phase-3-prerequisites) · [Controlled experiments](phase2-retrieval.md#future-controlled-experiments)
