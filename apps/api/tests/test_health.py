from collections.abc import AsyncIterator, Iterator
from unittest.mock import MagicMock, patch

import httpx
import psycopg
import pytest

from apps.api.app.main import app

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as api:
        yield api


@pytest.fixture
def connect(monkeypatch: pytest.MonkeyPatch) -> Iterator[MagicMock]:
    monkeypatch.setenv("DATABASE_URL", "postgresql://localhost/test")
    with patch("apps.api.app.db.readiness.psycopg.connect") as mock_connect:
        yield mock_connect


async def test_health_does_not_use_database(
    client: httpx.AsyncClient, connect: MagicMock
) -> None:
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    connect.assert_not_called()


@pytest.mark.parametrize(
    ("row", "code", "status"),
    [((1,), 200, "ready"), (None, 503, "not_ready")],
    ids=["vector-installed", "vector-missing"],
)
async def test_ready_checks_vector(
    client: httpx.AsyncClient,
    connect: MagicMock,
    row: tuple[int] | None,
    code: int,
    status: str,
) -> None:
    context = connect.return_value
    connection = context.__enter__.return_value
    connection.execute.return_value.fetchone.return_value = row

    response = await client.get("/ready")

    assert response.status_code == code
    assert response.json() == {"status": status}
    assert connect.call_args.kwargs["connect_timeout"] == 3
    context.__exit__.assert_called_once()


async def test_ready_hides_connection_error(
    client: httpx.AsyncClient, connect: MagicMock, caplog: pytest.LogCaptureFixture
) -> None:
    connect.side_effect = psycopg.OperationalError("sensitive-connection-detail")
    response = await client.get("/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "not_ready"}
    assert "sensitive-connection-detail" not in caplog.text


async def test_ready_closes_connection_on_query_error(
    client: httpx.AsyncClient, connect: MagicMock
) -> None:
    context = connect.return_value
    context.__enter__.return_value.execute.side_effect = psycopg.DatabaseError()
    response = await client.get("/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "not_ready"}
    context.__exit__.assert_called_once()
