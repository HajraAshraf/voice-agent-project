"""The store's cancel and return rules, on orders built in memory: no database needed."""

from datetime import UTC, date, datetime, timedelta

import pytest

from app.models import ItemCategory, Order, OrderItem, OrderStatus, PaymentMethod
from app.order_rules import (
    cancel_blocker,
    cancel_refund,
    is_clear_yes,
    return_blocker,
    return_deadline,
    return_refund,
)

TODAY = date(2026, 12, 29)


def order(
    status: OrderStatus = OrderStatus.DELIVERED,
    *categories: ItemCategory,
    delivered_days_ago: int | None = 3,
    paid_by: PaymentMethod = PaymentMethod.CARD,
) -> Order:
    delivered = (
        datetime(2026, 12, 29, 12, tzinfo=UTC) - timedelta(days=delivered_days_ago)
        if delivered_days_ago is not None and status is OrderStatus.DELIVERED
        else None
    )
    return Order(
        order_number="123456",
        status=status,
        total_paise=1499_00,
        payment_method=paid_by,
        delivered_at=delivered,
        items=[
            OrderItem(product_name="Thing", quantity=1, unit_price_paise=1499_00, category=c)
            for c in (categories or (ItemCategory.GENERAL,))
        ],
    )


def test_only_unshipped_orders_can_be_cancelled():
    assert cancel_blocker(order(OrderStatus.PLACED)) is None
    for status in (OrderStatus.SHIPPED, OrderStatus.OUT_FOR_DELIVERY):
        assert "already shipped" in cancel_blocker(order(status))
    assert "delivered" in cancel_blocker(order(OrderStatus.DELIVERED))
    assert "already cancelled" in cancel_blocker(order(OrderStatus.CANCELLED))


@pytest.mark.parametrize(
    ("category", "last_day"),
    [(ItemCategory.ELECTRONICS, 10), (ItemCategory.GENERAL, 30)],
)
def test_return_windows_include_their_last_day(category, last_day):
    assert (
        return_blocker(order(OrderStatus.DELIVERED, category, delivered_days_ago=last_day), TODAY)
        is None
    )
    late = return_blocker(
        order(OrderStatus.DELIVERED, category, delivered_days_ago=last_day + 1), TODAY
    )
    assert f"{last_day} days from delivery" in late


def test_the_strictest_item_sets_the_window():
    mixed = order(OrderStatus.DELIVERED, ItemCategory.GENERAL, ItemCategory.ELECTRONICS)
    assert return_deadline(mixed) == mixed.delivered_at.date() + timedelta(days=10)


def test_some_items_cant_be_returned_by_phone():
    assert "can't be returned" in return_blocker(
        order(OrderStatus.DELIVERED, ItemCategory.GENERAL, ItemCategory.NON_RETURNABLE), TODAY
    )
    assert "Large appliances" in return_blocker(
        order(OrderStatus.DELIVERED, ItemCategory.LARGE_APPLIANCE), TODAY
    )
    assert return_deadline(order(OrderStatus.DELIVERED, ItemCategory.NON_RETURNABLE)) is None


def test_only_delivered_orders_can_be_returned():
    assert "hasn't been delivered" in return_blocker(order(OrderStatus.SHIPPED), TODAY)
    assert "already in progress" in return_blocker(order(OrderStatus.RETURN_REQUESTED), TODAY)
    assert "cancelled" in return_blocker(order(OrderStatus.CANCELLED), TODAY)


def test_refunds():
    assert cancel_refund(order(OrderStatus.PLACED)) == 1499_00
    assert cancel_refund(order(OrderStatus.PLACED, paid_by=PaymentMethod.COD)) == 0
    # Pickup is free once a month, then 49 rupees.
    assert return_refund(order(), returns_this_month=0) == 1499_00
    assert return_refund(order(), returns_this_month=1) == 1450_00


@pytest.mark.parametrize(
    "words",
    ["yes", "Yes, go ahead.", "haan go ahead", "sure", "yeah please do", "okay", "that's right"],
)
def test_a_clear_yes(words):
    assert is_clear_yes(words)


@pytest.mark.parametrize(
    "words",
    [
        "",
        None,
        "no",
        "yes, but wait",
        "not that one",
        "the other one",
        "yes but actually the other order",
        "don't",
        "hmm let me think",
        "yes?",
        "what will it cost",
        "nahi",
    ],
)
def test_anything_unsure_is_not_a_yes(words):
    assert not is_clear_yes(words)
