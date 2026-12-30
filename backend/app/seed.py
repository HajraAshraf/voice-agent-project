"""Fill the database with demo customers and orders: `uv run python -m app.seed`.

Safe to run again. It resets the demo customers' orders, with dates counted back from
today, so "I ordered a laptop last week" is true whenever you give the demo.
"""

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import hash_password
from app.database import SessionLocal
from app.models import Customer, ItemCategory, Order, OrderItem, OrderStatus, PaymentMethod

DEMO_PASSWORD = "voice-demo"


@dataclass
class DemoOrder:
    number: str
    status: OrderStatus
    days_ago: int  # when it was placed
    items: list[tuple[str, int, int, ItemCategory]]  # product, quantity, rupees each, category
    paid_by: PaymentMethod = PaymentMethod.CARD
    courier: str | None = None
    shipped_after: int | None = None  # days after it was placed
    delivered_after: int | None = None
    cancelled_after: int | None = None
    delivery_days: int | None = None  # expected delivery, days after it was placed


ELECTRONICS = ItemCategory.ELECTRONICS
GENERAL = ItemCategory.GENERAL

# Each customer shows something different on a call:
# Priya: a shipped laptop that can't be cancelled, earbuds that can, a bottle that can be
#   returned. Rahul: headphones whose return refund is large enough to need a person's
#   approval, and a cash on delivery case with nothing to refund. Aisha: a return window
#   that has closed.
DEMO_CUSTOMERS: dict[tuple[str, str], list[DemoOrder]] = {
    ("Priya Sharma", "priya@example.com"): [
        DemoOrder(
            "451792",
            OrderStatus.SHIPPED,
            days_ago=6,
            items=[("Lenovo IdeaPad Slim 5 laptop", 1, 62990, ELECTRONICS)],
            courier="Blue Dart",
            shipped_after=2,
            delivery_days=8,
        ),
        DemoOrder(
            "529104",
            OrderStatus.PLACED,
            days_ago=1,
            items=[("boAt Airdopes 141 earbuds", 1, 1499, ELECTRONICS)],
            paid_by=PaymentMethod.UPI,
            delivery_days=5,
        ),
        DemoOrder(
            "462038",
            OrderStatus.DELIVERED,
            days_ago=7,
            items=[("Milton steel water bottle", 2, 549, GENERAL)],
            paid_by=PaymentMethod.UPI,
            courier="Delhivery",
            shipped_after=1,
            delivered_after=4,
            delivery_days=5,
        ),
    ],
    ("Rahul Verma", "rahul@example.com"): [
        DemoOrder(
            "318460",
            OrderStatus.DELIVERED,
            days_ago=12,
            items=[("Sony WH-1000XM5 headphones", 1, 26990, ELECTRONICS)],
            courier="Delhivery",
            shipped_after=1,
            delivered_after=4,
            delivery_days=5,
        ),
        DemoOrder(
            "318547",
            OrderStatus.PLACED,
            days_ago=1,
            items=[("Spigen phone case", 2, 799, GENERAL)],
            paid_by=PaymentMethod.COD,
            delivery_days=6,
        ),
    ],
    ("Aisha Khan", "aisha@example.com"): [
        DemoOrder(
            "207315",
            OrderStatus.DELIVERED,
            days_ago=50,
            items=[("Prestige induction cooktop", 1, 3299, GENERAL)],
            courier="Ekart",
            shipped_after=1,
            delivered_after=5,
            delivery_days=6,
        ),
        DemoOrder(
            "207388",
            OrderStatus.CANCELLED,
            days_ago=9,
            items=[("Philips air fryer", 1, 7499, GENERAL)],
            cancelled_after=1,
            delivery_days=7,
        ),
    ],
}


def build_order(customer: Customer, demo: DemoOrder, now: datetime) -> Order:
    placed = now - timedelta(days=demo.days_ago)

    def after(days: int | None) -> datetime | None:
        return None if days is None else placed + timedelta(days=days)

    return Order(
        order_number=demo.number,
        customer=customer,
        status=demo.status,
        total_paise=sum(qty * price * 100 for _, qty, price, _ in demo.items),
        currency="INR",
        payment_method=demo.paid_by,
        placed_at=placed,
        shipped_at=after(demo.shipped_after),
        delivered_at=after(demo.delivered_after),
        cancelled_at=after(demo.cancelled_after),
        expected_delivery=None if demo.delivery_days is None else after(demo.delivery_days).date(),
        courier=demo.courier,
        tracking_number=f"{demo.courier[:2].upper()}{demo.number}IN" if demo.courier else None,
        items=[
            OrderItem(
                position=i,
                product_name=name,
                quantity=qty,
                unit_price_paise=price * 100,
                category=category,
            )
            for i, (name, qty, price, category) in enumerate(demo.items)
        ],
    )


async def seed(session: AsyncSession, now: datetime | None = None) -> list[Customer]:
    now = now or datetime.now(UTC)
    password_hash = hash_password(DEMO_PASSWORD)
    customers = []
    for (name, email), orders in DEMO_CUSTOMERS.items():
        customer = await session.scalar(select(Customer).where(Customer.email == email))
        if customer is None:
            customer = Customer(email=email)
            session.add(customer)
        customer.name = name
        customer.password_hash = password_hash
        await session.flush()
        await session.execute(delete(Order).where(Order.customer_id == customer.id))
        session.add_all(build_order(customer, demo, now) for demo in orders)
        customers.append(customer)
    await session.commit()
    return customers


async def main() -> None:
    async with SessionLocal() as session:
        customers = await seed(session)
    print(f"Demo data ready. Log in with password {DEMO_PASSWORD!r} as:")
    for customer in customers:
        print(f"  {customer.email}")


if __name__ == "__main__":
    asyncio.run(main())
