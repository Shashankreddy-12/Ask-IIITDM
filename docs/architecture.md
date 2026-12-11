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

## Future boundaries

The planned ingestion path will retain document versions and source locations through extraction and chunking. The planned query path will combine vector and lexical rankings, rerank passages, and return cited answers or abstain. See the [specification](project-spec.md) for the intended behavior. Neither path is implemented in Phase 0B.
