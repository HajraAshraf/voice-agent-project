"""The logged-in customer's own orders. Every query filters by the customer, never by input alone."""

import uuid
from datetime import UTC, date, datetime

from fastapi import APIRouter, status
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.orm import selectinload

from app.auth import CurrentCustomer
from app.database import SessionDep
from app.models import ItemCategory, Order, OrderStatus, PaymentMethod, RefundStatus
from app.seed import DEMO_CUSTOMERS, build_order

router = APIRouter(prefix="/orders", tags=["orders"])


class OrderItemOut(BaseModel):
    product_name: str
    quantity: int
    unit_price_paise: int
    category: ItemCategory


class RefundOut(BaseModel):
    amount_paise: int
    method: PaymentMethod
    status: RefundStatus


class OrderOut(BaseModel):
    id: uuid.UUID
    order_number: str
    status: OrderStatus
    total_paise: int
    currency: str
    placed_at: datetime
    shipped_at: datetime | None
    delivered_at: datetime | None
    cancelled_at: datetime | None
    expected_delivery: date | None
    courier: str | None
    tracking_number: str | None
    payment_method: PaymentMethod
    items: list[OrderItemOut]
    refunds: list[RefundOut]


@router.get("")
async def my_orders(customer: CurrentCustomer, session: SessionDep) -> list[OrderOut]:
    """Your orders, newest first."""
    orders = await session.scalars(
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.refunds))
        .where(Order.customer_id == customer.id)
        .order_by(Order.placed_at.desc())
    )
    return [OrderOut.model_validate(order, from_attributes=True) for order in orders]


@router.post("/reset", status_code=status.HTTP_204_NO_CONTENT)
async def reset_my_orders(customer: CurrentCustomer, session: SessionDep) -> None:
    """Put a demo customer's orders back as the seed made them, so the next visitor can try
    cancelling and returning too. Other customers' orders are never touched."""
    demo = next(
        (orders for (_, email), orders in DEMO_CUSTOMERS.items() if email == customer.email), None
    )
    if demo is None:
        return
    await session.execute(delete(Order).where(Order.customer_id == customer.id))
    now = datetime.now(UTC)
    session.add_all(build_order(customer, order, now) for order in demo)
    await session.commit()
