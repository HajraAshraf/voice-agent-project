"""The logged-in customer's own orders. Every query filters by the customer, never by input alone."""

import uuid
from datetime import date, datetime

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.auth import CurrentCustomer
from app.database import SessionDep
from app.models import Order, OrderStatus

router = APIRouter(prefix="/orders", tags=["orders"])


class OrderItemOut(BaseModel):
    product_name: str
    quantity: int
    unit_price_paise: int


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
    items: list[OrderItemOut]


@router.get("")
async def my_orders(customer: CurrentCustomer, session: SessionDep) -> list[OrderOut]:
    """Newest first."""
    orders = await session.scalars(
        select(Order)
        .options(selectinload(Order.items))
        .where(Order.customer_id == customer.id)
        .order_by(Order.placed_at.desc())
    )
    return [OrderOut.model_validate(order, from_attributes=True) for order in orders]
