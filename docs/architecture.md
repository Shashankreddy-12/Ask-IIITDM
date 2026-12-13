# Phase 0B architecture

## Runtime boundary

A local client calls Uvicorn and FastAPI on `127.0.0.1:8000`. The host Python process uses psycopg to reach PostgreSQL through the Compose port on `127.0.0.1:5432` by default. Only the database runs in Docker. No model services or third-party APIs are involved.

| Component | Responsibility |
| --- | --- |
| [main.py](../apps/api/app/main.py) | Map liveness and readiness results to small HTTP responses. |
| [config.py](../apps/api/app/core/config.py) | Locate the root `.env` from the module path and load the secret URL with Pydantic Settings. |
| [readiness.py](../apps/api/app/db/readiness.py) | Open a bounded connection, query the extension catalog and close the connection. |
| [Compose](../docker-compose.yml) | Supply the database environment, loopback port, named volume, initialization script and health check. |

## Probe behavior

`/health` makes no external calls. A database outage leaves this endpoint available. The synchronous `/ready` dependency runs in FastAPI's worker thread pool. It opens one connection per probe with a three-second connection timeout and sets a three-second PostgreSQL statement timeout. These are separate limits. The context manager closes the connection on normal return and on exceptions.

A row for `vector` in `pg_extension` proves the configured database accepted a query and has the extension installed. A missing row, configuration validation failure or driver error produces a generic 503 response. The application does not log exception details or the connection string. The independent smoke script also exercises the distance operator.

## Database lifecycle

The [pgvector project's image](https://github.com/pgvector/pgvector#docker) supplies the extension binaries. `CREATE EXTENSION IF NOT EXISTS vector` enables them in the initialized database. Compose checks TCP readiness with `pg_isready`. The named volume retains the PostgreSQL data directory across container recreation. The `pg16` tag follows PostgreSQL 16 image updates, so exact patch and extension versions may change on a new pull.

The development bootstrap role is local to this setup. A deployed service will require a separate least-privilege application role. No application tables, vector columns or indexes are defined here.

## Offline preprocessing

Phase 1 is frozen and approved for limited development use. The [coverage limitations registry](../data/coverage_limitations.json) and [frozen baseline](../data/preprocessing_baseline.json) define the available evidence and its reproducibility record. Future answers must respect source scope, quarantine, and the safe answering behaviour recorded for each limitation. Unrestricted release readiness remains incomplete.

The preprocessing CLI checks each source against the Phase 0C audit, then reads physical pages with PyMuPDF. It retains native text, geometry, structured table groups and OCR evidence. A PDF hash protects every reviewed exception. Publishing reviewed OCR also requires a match on the OCR transcript hash. Calendar dates are reconstructed from grid coordinates, month headers and printed weekdays. The three original calendar grids and their term labels remain the citation sources.

Cleaning preserves source spelling and academic identifiers. Chunk spans are half-open character offsets into the numbered segments in the cleaned page JSONL. Fixed windows use BGE token offsets and can span adjacent pages of one document. The structured strategy uses clause and table boundaries, repeats the available table header, and records any row it must withhold because the row exceeds 512 tokens. Both strategies count the final text with special tokens and any prefix.

Each strategy uses the same quality gate before chunking. Review pages, blank pages and photo pages keep their page records. The misconduct policy has a reviewed opening passage and a separate record of the unresolved sanction grids. The structured strategy uses the overlap setting only as part of the recorded configuration. Fixed windows use it to select the next token offset.

## Future boundaries

The planned query path will combine vector and lexical rankings, rerank passages, and return cited answers or abstain. See the [specification](project-spec.md) for the intended behavior.
