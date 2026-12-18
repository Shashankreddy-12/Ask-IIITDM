"""Database connections and repeatable retrieval schema migrations."""

from contextlib import contextmanager
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from pydantic import ValidationError

from ..core.config import Settings

MIGRATIONS = Path(__file__).resolve().parents[1] / "db/migrations"
MIGRATION_LOCK = 2126220301
INGESTION_LOCK = 2126220302


class DatabaseUnavailable(RuntimeError):
    """Database is unreachable or its retrieval schema is unavailable."""


class NoActiveSnapshot(RuntimeError):
    """There is no published corpus for the requested embedding configuration."""


def connect():
    try:
        url = Settings().database_url.get_secret_value()
        if not url.strip():
            raise DatabaseUnavailable("Database settings are missing.")
        return psycopg.connect(url, connect_timeout=3, options="-c statement_timeout=30000",
                               autocommit=True, row_factory=dict_row)
    except (psycopg.Error, ValidationError) as exc:
        raise DatabaseUnavailable("Database connection is unavailable.") from exc


@contextmanager
def retrieval_connection(connection_factory=connect, *, vector=False):
    try:
        with connection_factory() as connection:
            if vector:
                from pgvector.psycopg import register_vector

                register_vector(connection)
            yield connection
    except (psycopg.Error, ImportError) as exc:
        raise DatabaseUnavailable(f"Retrieval database operation failed ({type(exc).__name__}).") from exc


def vector_connection(connection_factory=connect):
    return retrieval_connection(connection_factory, vector=True)


def migrate(connection) -> dict:
    """Apply pending migrations in order under one transaction lock."""
    with connection.transaction():
        connection.execute("SELECT pg_advisory_xact_lock(%s)", (MIGRATION_LOCK,))
        installed = connection.execute(
            "SELECT current_setting('server_version') AS postgres, "
            "(SELECT extversion FROM pg_extension WHERE extname = 'vector') AS pgvector"
        ).fetchone()
        if installed["pgvector"] is None:
            raise DatabaseUnavailable("Install pgvector in the configured database before migration.")
        connection.execute("CREATE SCHEMA IF NOT EXISTS retrieval")
        connection.execute("""
            CREATE TABLE IF NOT EXISTS retrieval.schema_migrations (
                version integer PRIMARY KEY,
                applied_at timestamptz NOT NULL DEFAULT now()
            )
        """)
        installed_versions = {row["version"] for row in connection.execute(
            "SELECT version FROM retrieval.schema_migrations"
        )}
        applied = []
        for version, filename in ((1, "001_dense_retrieval.sql"), (2, "002_lexical_retrieval.sql")):
            if version in installed_versions:
                continue
            connection.execute((MIGRATIONS / filename).read_text(encoding="utf-8"))
            connection.execute("INSERT INTO retrieval.schema_migrations (version) VALUES (%s)", (version,))
            applied.append(version)
    return installed | {"version": 2, "applied": bool(applied), "applied_versions": applied}
