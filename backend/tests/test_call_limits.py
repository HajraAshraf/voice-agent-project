"""The public demo limits how many calls start each day, so it can't run up the model bill."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.config import settings
from app.database import SessionLocal
from app.models import Call
from tests.helpers import log_in


@pytest.fixture
def limits(monkeypatch):
    def set_limits(per_customer: int = 3, total: int = 10) -> None:
        monkeypatch.setattr(settings, "calls_per_customer_per_day", per_customer)
        monkeypatch.setattr(settings, "calls_per_day", total)

    return set_limits


async def start_call(client) -> int:
    return (await client.post("/calls", json={})).status_code


async def test_each_account_has_a_daily_limit(client, demo, limits):
    limits(per_customer=2)
    await log_in(client, "priya@example.com")

    assert [await start_call(client) for _ in range(3)] == [201, 201, 429]
    response = await client.post("/calls", json={})
    assert "today's demo calls on this account" in response.json()["detail"]

    # Another demo account still has its own calls.
    await log_in(client, "rahul@example.com")
    assert await start_call(client) == 201


async def test_the_whole_site_has_a_daily_limit(client, demo, limits):
    limits(per_customer=5, total=2)
    await log_in(client, "priya@example.com")
    assert [await start_call(client) for _ in range(2)] == [201, 201]

    await log_in(client, "rahul@example.com")
    response = await client.post("/calls", json={})

    assert response.status_code == 429
    assert "all used up" in response.json()["detail"]


async def test_yesterdays_calls_do_not_count(client, demo, limits):
    limits(per_customer=1, total=1)
    yesterday = datetime.now(UTC) - timedelta(days=1)
    async with SessionLocal() as session:
        session.add(
            Call(
                id=uuid.uuid4(),
                customer_id=demo["priya"].id,
                room_name="call-yesterday",
                created_at=yesterday.replace(hour=12),
            )
        )
        await session.commit()
    await log_in(client, "priya@example.com")

    assert await start_call(client) == 201
