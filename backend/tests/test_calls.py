import json

import jwt
from sqlalchemy import func, select

from app.database import SessionLocal
from app.models import Call
from tests.helpers import TEST_SECRET, log_in


def read_pass(token: str) -> dict:
    """Checks the signature too, so this also proves the backend signed it."""
    return jwt.decode(token, TEST_SECRET, algorithms=["HS256"])


async def count_calls() -> int:
    async with SessionLocal() as session:
        return await session.scalar(select(func.count()).select_from(Call))


async def test_no_call_without_a_login(client, demo):
    response = await client.post("/calls", json={})

    assert response.status_code == 401
    assert await count_calls() == 0


async def test_pass_is_for_this_customer_and_this_room_only(client, demo):
    priya = demo["priya"]
    await log_in(client, "priya@example.com")

    response = await client.post("/calls", json={})

    assert response.status_code == 201
    body = response.json()
    assert body["server_url"] == "wss://test.livekit.invalid"
    claims = read_pass(body["participant_token"])
    assert claims["sub"] == f"customer-{priya.id}"
    assert claims["video"] == {
        "roomJoin": True,
        "room": body["room_name"],
        "canPublish": True,
        "canSubscribe": True,
        "canPublishData": True,
        "canPublishSources": ["microphone"],
    }
    assert claims["exp"] - claims["nbf"] == 15 * 60


async def test_pass_sends_the_agent_with_the_call_id(client, demo):
    priya = demo["priya"]
    await log_in(client, "priya@example.com")

    body = (await client.post("/calls", json={})).json()

    [dispatch] = read_pass(body["participant_token"])["roomConfig"]["agents"]
    assert dispatch["agentName"] == "support-agent"
    assert dispatch["deployment"] == "test-deployment"
    assert json.loads(dispatch["metadata"]) == {
        "call_id": body["call_id"],
        "customer_id": str(priya.id),
        "max_call_seconds": 180,
    }
    assert body["max_call_seconds"] == 180


async def test_call_is_recorded_for_the_customer(client, demo):
    await log_in(client, "priya@example.com")

    body = (await client.post("/calls", json={})).json()

    async with SessionLocal() as session:
        call = await session.get(Call, body["call_id"])
    assert call.customer_id == demo["priya"].id
    assert call.room_name == body["room_name"]


async def test_every_call_gets_a_new_room(client, demo):
    await log_in(client, "priya@example.com")

    first = (await client.post("/calls", json={})).json()
    second = (await client.post("/calls", json={})).json()

    assert first["room_name"] != second["room_name"]
    assert first["call_id"] != second["call_id"]


async def test_browser_cannot_choose_the_room_identity_or_agent(client, demo):
    """LiveKit's web code sends these fields. The backend must ignore all of them."""
    rahul = demo["rahul"]
    await log_in(client, "priya@example.com")

    body = (
        await client.post(
            "/calls",
            json={
                "room_name": "someone-elses-room",
                "participant_identity": f"customer-{rahul.id}",
                "room_config": {"agents": [{"agent_name": "other", "metadata": "{}"}]},
            },
        )
    ).json()

    claims = read_pass(body["participant_token"])
    assert claims["sub"] == f"customer-{demo['priya'].id}"
    assert claims["video"]["room"] == body["room_name"] != "someone-elses-room"
    assert claims["roomConfig"]["agents"][0]["agentName"] == "support-agent"
