from datetime import UTC, datetime, timedelta

from tests.helpers import log_in


async def test_customers_see_only_their_own_orders(client, demo):
    await log_in(client, "rahul@example.com")

    response = await client.get("/orders")

    assert response.status_code == 200
    # Newest first, and nothing of Priya's (451792) or Aisha's.
    assert [order["order_number"] for order in response.json()] == ["318547", "318460"]


async def test_switching_customer_switches_orders(client, demo):
    await log_in(client, "rahul@example.com")
    await client.post("/auth/logout")
    await log_in(client, "priya@example.com")

    numbers = [order["order_number"] for order in (await client.get("/orders")).json()]

    # Newest first: the earbuds were ordered yesterday.
    assert numbers == ["529104", "451792", "462038"]


async def test_orders_need_a_login(client, demo):
    assert (await client.get("/orders")).status_code == 401


async def test_order_details(client, demo):
    await log_in(client, "rahul@example.com")

    case = next(o for o in (await client.get("/orders")).json() if o["order_number"] == "318547")

    assert case["status"] == "placed"
    assert case["total_paise"] == 2 * 799_00
    assert case["payment_method"] == "cod"
    assert case["refunds"] == []
    assert case["items"] == [
        {
            "product_name": "Spigen phone case",
            "quantity": 2,
            "unit_price_paise": 799_00,
            "category": "general",
        }
    ]


async def test_milestone_laptop_was_ordered_last_week(client, demo):
    await log_in(client, "priya@example.com")

    orders = (await client.get("/orders")).json()
    laptop = next(order for order in orders if order["order_number"] == "451792")

    placed = datetime.fromisoformat(laptop["placed_at"])
    assert timedelta(days=5) < datetime.now(UTC) - placed < timedelta(days=7)
    assert laptop["status"] == "shipped"
    assert laptop["courier"] == "Blue Dart"


async def test_reset_restores_only_your_own_orders(client, demo):
    from tests.test_agent_tools import run_tool, start_call

    for email, number in (("priya@example.com", "529104"), ("rahul@example.com", "318547")):
        call_id = await start_call(client, email)
        requested = await run_tool(client, call_id, "request_cancellation", order_number=number)
        await run_tool(
            client,
            call_id,
            "confirm_request",
            request_id=requested.json()["result"]["request_id"],
            customer_words="yes",
        )
    await log_in(client, "priya@example.com")

    reset = await client.post("/orders/reset")
    priyas = {o["order_number"]: o["status"] for o in (await client.get("/orders")).json()}
    await client.post("/auth/logout")
    await log_in(client, "rahul@example.com")
    rahuls = {o["order_number"]: o["status"] for o in (await client.get("/orders")).json()}

    assert reset.status_code == 204
    assert priyas["529104"] == "placed"
    assert rahuls["318547"] == "cancelled"


async def test_reset_needs_a_login(client, demo):
    assert (await client.post("/orders/reset")).status_code == 401
