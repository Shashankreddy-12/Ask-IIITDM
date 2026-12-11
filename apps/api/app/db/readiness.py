import psycopg
from pydantic import ValidationError

from ..core.config import Settings


def database_ready() -> bool:
    """Check the configured database and its extension in one round trip."""
    try:
        url = Settings().database_url.get_secret_value()
        if not url.strip():
            return False
        with psycopg.connect(
            url, connect_timeout=3, options="-c statement_timeout=3000"
        ) as connection:
            row = connection.execute(
                "SELECT 1 FROM pg_extension WHERE extname = 'vector'"
            ).fetchone()
            return row is not None
    except (psycopg.Error, ValidationError):
        # Driver exceptions can contain connection details.
        return False
