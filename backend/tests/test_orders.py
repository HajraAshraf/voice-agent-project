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

    assert numbers == ["451792"]


async def test_orders_need_a_login(client, demo):
    assert (await client.get("/orders")).status_code == 401


async def test_order_details(client, demo):
    await log_in(client, "rahul@example.com")

    case = next(o for o in (await client.get("/orders")).json() if o["order_number"] == "318547")

    assert case["status"] == "placed"
    assert case["total_paise"] == 2 * 799_00
    assert case["items"] == [
        {"product_name": "Spigen phone case", "quantity": 2, "unit_price_paise": 799_00}
    ]


async def test_milestone_laptop_was_ordered_last_week(client, demo):
    await log_in(client, "priya@example.com")

    [laptop] = (await client.get("/orders")).json()

    placed = datetime.fromisoformat(laptop["placed_at"])
    assert timedelta(days=5) < datetime.now(UTC) - placed < timedelta(days=7)
    assert laptop["status"] == "shipped"
    assert laptop["courier"] == "Blue Dart"
