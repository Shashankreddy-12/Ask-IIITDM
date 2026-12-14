"""Database connection and repeatable Phase 2 schema migration."""

from contextlib import contextmanager
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from pydantic import ValidationError

from ..core.config import Settings

MIGRATION = Path(__file__).resolve().parents[1] / "db/migrations/001_dense_retrieval.sql"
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
def vector_connection(connection_factory=connect):
    try:
        from pgvector.psycopg import register_vector

        with connection_factory() as connection:
            register_vector(connection)
            yield connection
    except (psycopg.Error, ImportError) as exc:
        raise DatabaseUnavailable(f"Retrieval database operation failed ({type(exc).__name__}).") from exc


def migrate(connection) -> dict:
    """Apply version 1 once under a transaction lock. Preserve any existing local data."""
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
        applied = connection.execute(
            "SELECT 1 FROM retrieval.schema_migrations WHERE version = 1"
        ).fetchone() is None
        if applied:
            connection.execute(MIGRATION.read_text(encoding="utf-8"))
            connection.execute("INSERT INTO retrieval.schema_migrations (version) VALUES (1)")
    return installed | {"version": 1, "applied": applied}
