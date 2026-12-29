"""Tests run against their own database, voice_agent_test, so your demo data is never touched.

It lives in the same local PostgreSQL, so run `docker compose up -d --wait` first. LiveKit
settings are fake: nothing here talks to LiveKit. Search tests use the real embedding model,
which downloads once (about 70 MB).
"""

import os
from pathlib import Path

import psycopg
from dotenv import dotenv_values

from tests.helpers import TEST_ADMIN_KEY, TEST_AGENT_KEY, TEST_SECRET

BACKEND = Path(__file__).resolve().parents[1]
TEST_DATABASE = "voice_agent_test"


def _use_test_settings() -> None:
    """Must run before anything imports app.config."""
    main_url = os.environ.get("DATABASE_URL") or dotenv_values(BACKEND.parent / ".env").get(
        "DATABASE_URL"
    )
    if not main_url:
        raise RuntimeError("Set DATABASE_URL (or copy .env.example to .env) to run the tests")
    os.environ["DATABASE_URL"] = main_url.rsplit("/", 1)[0] + f"/{TEST_DATABASE}"
    os.environ.update(
        LIVEKIT_URL="wss://test.livekit.invalid",
        LIVEKIT_API_KEY="test-key",
        LIVEKIT_API_SECRET=TEST_SECRET,
        LIVEKIT_AGENT_DEPLOYMENT="test-deployment",
        AGENT_API_KEY=TEST_AGENT_KEY,
        ADMIN_API_KEY=TEST_ADMIN_KEY,
    )

    # Start from an empty database each run, built by the same migrations as the real one.
    with psycopg.connect(main_url.replace("+psycopg", ""), autocommit=True) as connection:
        connection.execute(f"DROP DATABASE IF EXISTS {TEST_DATABASE} WITH (FORCE)")
        connection.execute(f"CREATE DATABASE {TEST_DATABASE}")

    from alembic import command
    from alembic.config import Config

    command.upgrade(Config(BACKEND / "alembic.ini"), "head")


_use_test_settings()

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.database import SessionLocal, engine
from app.main import app
from app.models import Customer
from app.seed import seed


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client
    app.dependency_overrides.clear()


@pytest.fixture
async def demo() -> dict[str, Customer]:
    """Fresh demo customers and orders for each test, keyed by first name in lower case."""
    async with engine.begin() as connection:
        await connection.execute(text("TRUNCATE customers CASCADE"))
    async with SessionLocal() as session:
        customers = await seed(session)
    return {customer.name.split()[0].lower(): customer for customer in customers}


@pytest.fixture(scope="session")
async def policies() -> None:
    """The four sample store policies, loaded once for the whole run."""
    from app.knowledge.load_samples import load_samples

    await load_samples()
