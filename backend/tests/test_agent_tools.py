from datetime import UTC, datetime

from sqlalchemy import select, update

from app.database import SessionLocal
from app.models import Call, ToolCall
from tests.helpers import TEST_AGENT_KEY, log_in

AGENT = {"Authorization": f"Bearer {TEST_AGENT_KEY}"}


async def start_call(client, email: str) -> str:
    await log_in(client, email)
    call_id = (await client.post("/calls", json={})).json()["call_id"]
    await client.post("/auth/logout")
    return call_id


async def run_tool(client, call_id: str, tool: str, **arguments):
    return await client.post(
        f"/agent/tools/{tool}", json={"call_id": call_id, "arguments": arguments}, headers=AGENT
    )


async def logged_tool_calls() -> list[ToolCall]:
    async with SessionLocal() as session:
        return list(await session.scalars(select(ToolCall).order_by(ToolCall.created_at)))


async def test_tools_need_the_agent_key(client, demo):
    call_id = await start_call(client, "priya@example.com")

    missing = await client.post("/agent/tools/list_orders", json={"call_id": call_id})
    wrong = await client.post(
        "/agent/tools/list_orders",
        json={"call_id": call_id},
        headers={"Authorization": "Bearer guess"},
    )

    assert missing.status_code == wrong.status_code == 401
    assert await logged_tool_calls() == []


async def test_a_logged_in_customer_cannot_call_tools(client, demo):
    call_id = await start_call(client, "priya@example.com")
    await log_in(client, "priya@example.com")

    response = await client.post("/agent/tools/list_orders", json={"call_id": call_id})

    assert response.status_code == 401


async def test_order_status(client, demo):
    call_id = await start_call(client, "priya@example.com")

    response = await run_tool(client, call_id, "get_order", order_number="451792")

    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["summary"] == "Order 451792: shipped and on its way"
    order = body["result"]["order"]
    assert order["status"] == "shipped and on its way"
    assert order["courier"] == "Blue Dart"
    assert order["items"] == ["1 x Lenovo IdeaPad Slim 5 laptop"]
    assert order["total_rupees"] == 62990
    assert "delivered_on" not in order


async def test_spoken_order_numbers_are_understood(client, demo):
    call_id = await start_call(client, "priya@example.com")

    body = (await run_tool(client, call_id, "get_order", order_number="451 792")).json()

    assert body["ok"] is True
    assert body["result"]["order"]["order_number"] == "451792"


async def test_another_customers_order_is_not_found(client, demo):
    """Priya's call asks for Rahul's order. The backend answers as if it didn't exist."""
    call_id = await start_call(client, "priya@example.com")

    body = (await run_tool(client, call_id, "get_order", order_number="318460")).json()

    assert body == {
        "ok": False,
        "result": None,
        "error": "There is no order 318460 on this customer's account.",
        "summary": "Order 318460: not found on your account",
    }


async def test_short_order_number_is_rejected(client, demo):
    call_id = await start_call(client, "priya@example.com")

    body = (await run_tool(client, call_id, "get_order", order_number="4517")).json()

    assert body["ok"] is False
    assert "six digits" in body["error"]


async def test_missing_argument_is_explained(client, demo):
    call_id = await start_call(client, "priya@example.com")

    body = (await run_tool(client, call_id, "get_order")).json()

    assert body["ok"] is False
    assert "order_number" in body["error"]


async def test_list_orders_shows_only_this_customers_orders(client, demo):
    call_id = await start_call(client, "rahul@example.com")

    body = (await run_tool(client, call_id, "list_orders")).json()

    assert body["ok"] is True
    assert [o["order_number"] for o in body["result"]["orders"]] == ["318547", "318460"]
    assert body["result"]["orders"][0]["status"] == "placed, not shipped yet"
    assert body["summary"] == "Looked up your orders (2 found)"


async def test_unknown_tool_and_unknown_call(client, demo):
    call_id = await start_call(client, "priya@example.com")

    assert (await run_tool(client, call_id, "refund_everything")).status_code == 404
    unknown_call = "00000000-0000-0000-0000-000000000000"
    assert (await run_tool(client, unknown_call, "list_orders")).status_code == 404


async def test_ended_call_cannot_use_tools(client, demo):
    call_id = await start_call(client, "priya@example.com")
    async with SessionLocal() as session:
        await session.execute(
            update(Call).where(Call.id == call_id).values(ended_at=datetime.now(UTC))
        )
        await session.commit()

    assert (await run_tool(client, call_id, "list_orders")).status_code == 409


async def test_every_tool_call_is_logged(client, demo):
    call_id = await start_call(client, "priya@example.com")

    await run_tool(client, call_id, "get_order", order_number="451792")
    await run_tool(client, call_id, "get_order", order_number="318460")

    first, second = await logged_tool_calls()
    assert str(first.call_id) == call_id
    assert (first.tool, first.arguments, first.succeeded) == (
        "get_order",
        {"order_number": "451792"},
        True,
    )
    assert first.result["order"]["order_number"] == "451792"
    assert first.duration_ms >= 0
    assert (second.succeeded, second.result) == (False, None)
    assert second.error == "There is no order 318460 on this customer's account."


async def test_customer_can_read_their_own_call_log(client, demo):
    call_id = await start_call(client, "priya@example.com")
    await run_tool(client, call_id, "get_order", order_number="451792")

    await log_in(client, "priya@example.com")
    [entry] = (await client.get(f"/calls/{call_id}/tool-calls")).json()

    assert entry["tool"] == "get_order"
    assert entry["summary"] == "Order 451792: shipped and on its way"
    assert "result" not in entry


async def test_customer_cannot_read_someone_elses_call_log(client, demo):
    call_id = await start_call(client, "priya@example.com")

    await log_in(client, "rahul@example.com")

    assert (await client.get(f"/calls/{call_id}/tool-calls")).status_code == 404


async def test_agent_ends_the_call_and_tools_stop(client, demo):
    call_id = await start_call(client, "priya@example.com")

    response = await client.post(f"/agent/calls/{call_id}/ended", headers=AGENT)

    assert response.status_code == 204
    async with SessionLocal() as session:
        assert (await session.get(Call, call_id)).ended_at is not None
    assert (await run_tool(client, call_id, "list_orders")).status_code == 409


async def test_only_the_agent_can_end_a_call(client, demo):
    call_id = await start_call(client, "priya@example.com")

    assert (await client.post(f"/agent/calls/{call_id}/ended")).status_code == 401


async def test_search_help_answers_with_sources(client, demo, policies):
    call_id = await start_call(client, "priya@example.com")

    body = (
        await run_tool(client, call_id, "search_help", question="can i send back my head phones")
    ).json()

    assert body["ok"] is True
    sources = [passage["source"] for passage in body["result"]["passages"]]
    assert "Returns and refunds policy, page 1" in sources
    assert body["summary"].startswith("Searched store policies: “can i send back my head phones”")
    assert "Returns and refunds policy" in body["summary"]
    [logged] = await logged_tool_calls()
    assert (logged.tool, logged.succeeded) == ("search_help", True)


async def test_search_help_says_when_nothing_is_relevant(client, demo, policies):
    call_id = await start_call(client, "priya@example.com")

    body = (await run_tool(client, call_id, "search_help", question="Tell me a joke")).json()

    assert body["ok"] is True
    assert body["result"]["passages"] == []
    assert "don't know" in body["result"]["note"]
    assert body["summary"] == "Searched store policies: “Tell me a joke” (nothing relevant)"
