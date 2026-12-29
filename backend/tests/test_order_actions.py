"""Cancelling and returning orders through the agent's tools: nothing changes without the
customer's clear yes, and nothing can be refunded twice."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update

from app.database import SessionLocal
from app.models import Order, OrderRequest, Refund, ToolCall
from tests.test_agent_tools import run_tool, start_call


async def ask(client, call_id, tool, **arguments) -> dict:
    return (await run_tool(client, call_id, tool, **arguments)).json()


async def order_status(number: str) -> str:
    async with SessionLocal() as session:
        return (
            await session.scalar(select(Order.status).where(Order.order_number == number))
        ).value


async def refunds() -> list[Refund]:
    async with SessionLocal() as session:
        return list(await session.scalars(select(Refund)))


async def test_cancel_after_a_clear_yes(client, demo):
    call_id = await start_call(client, "priya@example.com")

    requested = await ask(client, call_id, "request_cancellation", order_number="529104")

    assert requested["ok"] is True
    assert requested["summary"] == (
        "Cancellation requested: order 529104 (1,499 rupees refund), waiting for your yes"
    )
    read_back = requested["result"]["read_back"]
    assert "5 2 9 1 0 4" in read_back and "1,499 rupees" in read_back
    assert read_back.endswith("Shall I go ahead?")
    assert await order_status("529104") == "placed"  # nothing has changed yet

    confirmed = await ask(
        client,
        call_id,
        "confirm_request",
        request_id=requested["result"]["request_id"],
        customer_words="Yes, go ahead.",
    )

    assert confirmed["ok"] is True
    assert confirmed["summary"] == "Order 529104 cancelled, 1,499 rupees refund"
    assert "five to seven business days" in confirmed["result"]["done"]
    assert await order_status("529104") == "cancelled"
    [refund] = await refunds()
    assert (refund.amount_paise, refund.method.value, refund.status.value) == (
        1499_00,
        "upi",
        "scheduled",
    )


async def test_confirming_twice_refunds_once(client, demo):
    call_id = await start_call(client, "priya@example.com")
    request_id = (await ask(client, call_id, "request_cancellation", order_number="529104"))[
        "result"
    ]["request_id"]

    first = await ask(
        client, call_id, "confirm_request", request_id=request_id, customer_words="yes"
    )
    second = await ask(
        client, call_id, "confirm_request", request_id=request_id, customer_words="yes"
    )

    assert first["ok"] and second["ok"]
    assert second["result"]["already_done"] is True
    assert len(await refunds()) == 1


async def test_nothing_changes_without_a_clear_yes(client, demo):
    call_id = await start_call(client, "priya@example.com")
    request_id = (await ask(client, call_id, "request_cancellation", order_number="529104"))[
        "result"
    ]["request_id"]

    for words in ("", "hmm, what about the other order?", "yes but wait"):
        refused = await ask(
            client, call_id, "confirm_request", request_id=request_id, customer_words=words
        )
        assert refused["ok"] is False
        assert "isn't a clear yes" in refused["error"]

    assert await order_status("529104") == "placed"
    assert await refunds() == []
    # Still waiting, so a plain yes afterwards works.
    later = await ask(
        client, call_id, "confirm_request", request_id=request_id, customer_words="yes"
    )
    assert later["ok"] is True


async def test_a_request_lapses(client, demo):
    call_id = await start_call(client, "priya@example.com")
    request_id = (await ask(client, call_id, "request_cancellation", order_number="529104"))[
        "result"
    ]["request_id"]
    async with SessionLocal() as session:
        await session.execute(
            update(OrderRequest).values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )
        await session.commit()

    refused = await ask(
        client, call_id, "confirm_request", request_id=request_id, customer_words="yes"
    )

    assert refused["ok"] is False
    assert "didn't answer in time" in refused["error"]
    assert await order_status("529104") == "placed"


async def test_another_call_cant_confirm(client, demo):
    first_call = await start_call(client, "priya@example.com")
    request_id = (await ask(client, first_call, "request_cancellation", order_number="529104"))[
        "result"
    ]["request_id"]
    second_call = await start_call(client, "priya@example.com")

    refused = await ask(
        client, second_call, "confirm_request", request_id=request_id, customer_words="yes"
    )

    assert refused["ok"] is False
    assert refused["error"] == "There is no change waiting for an answer on this call."
    assert await order_status("529104") == "placed"


async def test_another_customers_order_is_not_found(client, demo):
    call_id = await start_call(client, "rahul@example.com")

    refused = await ask(client, call_id, "request_cancellation", order_number="529104")

    assert refused["error"] == "There is no order 529104 on this customer's account."


async def test_shipped_orders_cant_be_cancelled(client, demo):
    call_id = await start_call(client, "priya@example.com")

    refused = await ask(client, call_id, "request_cancellation", order_number="451792")

    assert refused["ok"] is False
    assert "already shipped" in refused["error"]
    assert refused["summary"] == "Order 451792: can't be cancelled"


async def test_one_waiting_change_per_order(client, demo):
    first_call = await start_call(client, "priya@example.com")
    await ask(client, first_call, "request_cancellation", order_number="529104")
    second_call = await start_call(client, "priya@example.com")

    refused = await ask(client, second_call, "request_cancellation", order_number="529104")

    assert "already waiting" in refused["error"]


async def test_a_new_request_replaces_the_last_one_on_the_call(client, demo):
    """A misheard order number can be corrected: only the latest request can be confirmed."""
    call_id = await start_call(client, "priya@example.com")
    old = (await ask(client, call_id, "request_return", order_number="462038", reason="leaks"))[
        "result"
    ]["request_id"]
    new = (await ask(client, call_id, "request_cancellation", order_number="529104"))["result"][
        "request_id"
    ]

    stale = await ask(client, call_id, "confirm_request", request_id=old, customer_words="yes")
    fresh = await ask(client, call_id, "confirm_request", request_id=new, customer_words="yes")

    assert stale["ok"] is False and "was dropped" in stale["error"]
    assert fresh["ok"] is True
    assert await order_status("462038") == "delivered"


async def test_declining_drops_the_request(client, demo):
    call_id = await start_call(client, "priya@example.com")
    request_id = (await ask(client, call_id, "request_cancellation", order_number="529104"))[
        "result"
    ]["request_id"]

    dropped = await ask(client, call_id, "decline_request", request_id=request_id)
    after = await ask(
        client, call_id, "confirm_request", request_id=request_id, customer_words="yes"
    )

    assert dropped["summary"] == "Cancellation of order 529104: not going ahead"
    assert after["ok"] is False
    assert await order_status("529104") == "placed"


async def test_return_and_the_monthly_pickup_charge(client, demo):
    call_id = await start_call(client, "priya@example.com")

    requested = await ask(client, call_id, "request_return", order_number="462038", reason="leaks")
    read_back = requested["result"]["read_back"]
    confirmed = await ask(
        client,
        call_id,
        "confirm_request",
        request_id=requested["result"]["request_id"],
        customer_words="haan, go ahead",
    )

    assert "pick it up" in read_back and "1,098 rupees" in read_back
    assert confirmed["summary"] == "Order 462038 return booked, 1,098 rupees refund"
    assert await order_status("462038") == "return_requested"
    async with SessionLocal() as session:
        request = await session.scalar(select(OrderRequest))
    assert (request.reason, request.customer_reply) == ("leaks", "haan, go ahead")


async def test_large_refunds_wait_for_review(client, demo):
    call_id = await start_call(client, "rahul@example.com")

    requested = await ask(
        client, call_id, "request_return", order_number="318460", reason="too tight"
    )
    confirmed = await ask(
        client,
        call_id,
        "confirm_request",
        request_id=requested["result"]["request_id"],
        customer_words="yes",
    )

    assert "our team approves it first" in requested["result"]["read_back"]
    assert confirmed["summary"] == (
        "Order 318460 return booked, 26,990 rupees refund waiting for approval"
    )
    [refund] = await refunds()
    assert refund.status.value == "awaiting_review"


async def test_cash_on_delivery_has_nothing_to_refund(client, demo):
    call_id = await start_call(client, "rahul@example.com")

    requested = await ask(client, call_id, "request_cancellation", order_number="318547")
    confirmed = await ask(
        client,
        call_id,
        "confirm_request",
        request_id=requested["result"]["request_id"],
        customer_words="yes",
    )

    assert "nothing to refund" in requested["result"]["read_back"]
    assert confirmed["summary"] == "Order 318547 cancelled"
    assert await refunds() == []


async def test_closed_return_window(client, demo):
    call_id = await start_call(client, "aisha@example.com")

    refused = await ask(client, call_id, "request_return", order_number="207315", reason="broke")

    assert "30 days from delivery" in refused["error"]


async def test_changes_per_call_are_limited(client, demo, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "actions_per_call", 1)
    call_id = await start_call(client, "priya@example.com")
    request_id = (await ask(client, call_id, "request_cancellation", order_number="529104"))[
        "result"
    ]["request_id"]
    await ask(client, call_id, "confirm_request", request_id=request_id, customer_words="yes")

    refused = await ask(client, call_id, "request_return", order_number="462038", reason="leaks")

    assert "the most one call can make" in refused["error"]


async def test_order_lookups_show_what_can_be_done(client, demo):
    call_id = await start_call(client, "priya@example.com")

    earbuds = (await ask(client, call_id, "get_order", order_number="529104"))["result"]["order"]
    bottle = (await ask(client, call_id, "get_order", order_number="462038"))["result"]["order"]
    laptop = (await ask(client, call_id, "get_order", order_number="451792"))["result"]["order"]

    assert earbuds["can_cancel"] is True and earbuds["paid_by"] == "UPI"
    assert "return_open_until" in bottle and "can_cancel" not in bottle
    assert "can_cancel" not in laptop and "return_open_until" not in laptop


async def test_every_step_is_logged(client, demo):
    call_id = await start_call(client, "priya@example.com")
    request_id = (await ask(client, call_id, "request_cancellation", order_number="529104"))[
        "result"
    ]["request_id"]
    await ask(client, call_id, "confirm_request", request_id=request_id, customer_words="no")
    await ask(client, call_id, "confirm_request", request_id=request_id, customer_words="yes")

    async with SessionLocal() as session:
        logged = list(await session.scalars(select(ToolCall).order_by(ToolCall.created_at)))
        pending = await session.scalar(
            select(func.count()).select_from(OrderRequest).where(OrderRequest.status == "pending")
        )

    assert [(entry.tool, entry.succeeded) for entry in logged] == [
        ("request_cancellation", True),
        ("confirm_request", False),
        ("confirm_request", True),
    ]
    assert logged[1].arguments["customer_words"] == "no"
    assert pending == 0
