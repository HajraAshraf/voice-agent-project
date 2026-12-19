"""These tests use the real local database, so run `docker compose up -d --wait` first."""

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.database import get_session
from app.main import app


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client
    app.dependency_overrides.clear()


async def test_health_reports_pgvector(client):
    response = await client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["pgvector"]


async def test_health_fails_when_database_is_down(client):
    async def session_to_nowhere():
        engine = create_async_engine("postgresql+psycopg://nobody@127.0.0.1:1/nothing")
        async with AsyncSession(engine) as session:
            yield session

    app.dependency_overrides[get_session] = session_to_nowhere

    response = await client.get("/health")

    assert response.status_code == 503
    assert response.json()["detail"] == "Database is not reachable"
