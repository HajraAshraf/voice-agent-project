"""The actions the voice agent can take during a call, and a log of every one.

The agent never touches the database. It sends each tool request here with the call's ID,
and the backend works out the customer from the call, so the language model can only ever
see that customer's own orders, whatever order number it asks for. Every request is written
to the tool_calls table, whether it worked or not.
"""

import logging
import re
import secrets
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import settings
from app.database import SessionDep
from app.models import Call, Order, OrderStatus, ToolCall

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/agent", tags=["agent"])

# What the agent is told each status means, in words it can say to the customer.
STATUS_WORDS = {
    OrderStatus.PLACED: "placed, not shipped yet",
    OrderStatus.SHIPPED: "shipped and on its way",
    OrderStatus.OUT_FOR_DELIVERY: "out for delivery today",
    OrderStatus.DELIVERED: "delivered",
    OrderStatus.CANCELLED: "cancelled",
}


def require_agent(authorization: Annotated[str | None, Header()] = None) -> None:
    expected = f"Bearer {settings.agent_api_key}".encode()
    if authorization is None or not secrets.compare_digest(authorization.encode(), expected):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Agent key missing or wrong")


class ToolFailed(Exception):
    """A tool that ran but couldn't do what was asked. The message is for the agent."""

    def __init__(self, message: str, summary: str) -> None:
        super().__init__(message)
        self.summary = summary


@dataclass
class ToolOutcome:
    result: dict[str, Any]
    summary: str


def _day(moment: datetime | None) -> str | None:
    return moment.date().isoformat() if moment else None


def describe_order(order: Order, today: date) -> dict[str, Any]:
    """The order as the agent should see it: plain words, whole rupees, ISO dates.
    Empty fields are left out, so the model isn't tempted to talk about them."""
    late = (
        order.status in (OrderStatus.PLACED, OrderStatus.SHIPPED, OrderStatus.OUT_FOR_DELIVERY)
        and order.expected_delivery is not None
        and order.expected_delivery < today
    )
    details: dict[str, Any] = {
        "order_number": order.order_number,
        "status": STATUS_WORDS[order.status],
        "items": [f"{item.quantity} x {item.product_name}" for item in order.items],
        "total_rupees": order.total_paise // 100,
        "placed_on": _day(order.placed_at),
        "shipped_on": _day(order.shipped_at),
        "delivered_on": _day(order.delivered_at),
        "cancelled_on": _day(order.cancelled_at),
        "expected_delivery": (
            order.expected_delivery.isoformat()
            if order.expected_delivery
            and order.status
            not in (
                OrderStatus.DELIVERED,
                OrderStatus.CANCELLED,
            )
            else None
        ),
        "courier": order.courier,
        "tracking_number": order.tracking_number,
        "running_late": late or None,
    }
    return {key: value for key, value in details.items() if value is not None}


class NoArguments(BaseModel):
    pass


class OrderNumberArguments(BaseModel):
    order_number: str


async def list_orders(session: AsyncSession, customer_id: uuid.UUID, _: NoArguments) -> ToolOutcome:
    orders = list(
        await session.scalars(
            select(Order)
            .options(selectinload(Order.items))
            .where(Order.customer_id == customer_id)
            .order_by(Order.placed_at.desc())
            .limit(10)
        )
    )
    today = datetime.now(UTC).date()
    brief_fields = ("order_number", "status", "items", "placed_on")
    return ToolOutcome(
        result={
            "today": today.isoformat(),
            "orders": [
                {key: describe_order(order, today)[key] for key in brief_fields} for order in orders
            ],
        },
        summary=f"Looked up your orders ({len(orders)} found)",
    )


async def get_order(
    session: AsyncSession, customer_id: uuid.UUID, args: OrderNumberArguments
) -> ToolOutcome:
    # Speech-to-text writes "451 792" or "4-5-1-7-9-2" as often as "451792".
    number = re.sub(r"\D", "", args.order_number)
    if len(number) != 6:
        raise ToolFailed(
            "Order numbers have six digits. Ask the customer to read theirs out again.",
            summary=f"Order “{args.order_number}”: not a valid order number",
        )
    # Filtered by the call's customer, so another customer's order is simply not found.
    order = await session.scalar(
        select(Order)
        .options(selectinload(Order.items))
        .where(Order.customer_id == customer_id, Order.order_number == number)
    )
    if order is None:
        raise ToolFailed(
            f"There is no order {number} on this customer's account.",
            summary=f"Order {number}: not found on your account",
        )
    today = datetime.now(UTC).date()
    return ToolOutcome(
        result={"today": today.isoformat(), "order": describe_order(order, today)},
        summary=f"Order {number}: {STATUS_WORDS[order.status]}",
    )


@dataclass
class Tool:
    arguments: type[BaseModel]
    run: Callable[[AsyncSession, uuid.UUID, Any], Awaitable[ToolOutcome]]


TOOLS: dict[str, Tool] = {
    "list_orders": Tool(NoArguments, list_orders),
    "get_order": Tool(OrderNumberArguments, get_order),
}


class ToolRequest(BaseModel):
    call_id: uuid.UUID
    arguments: dict[str, Any] = {}


class ToolResponse(BaseModel):
    ok: bool
    result: dict[str, Any] | None = None
    error: str | None = None
    summary: str


@router.post("/tools/{tool}", dependencies=[Depends(require_agent)])
async def run_tool(tool: str, body: ToolRequest, session: SessionDep) -> ToolResponse:
    """Run one tool for one call. A tool that can't do what was asked still answers 200,
    with ok false and a reason the agent can pass on."""
    spec = TOOLS.get(tool)
    if spec is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"No tool called {tool}")
    call = await session.get(Call, body.call_id)
    if call is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such call")
    if call.ended_at is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "That call has ended")
    customer_id = call.customer_id

    started = time.perf_counter()
    try:
        outcome = await spec.run(
            session, customer_id, spec.arguments.model_validate(body.arguments)
        )
        response = ToolResponse(ok=True, result=outcome.result, summary=outcome.summary)
    except ValidationError as error:
        fields = ", ".join(str(part) for problem in error.errors() for part in problem["loc"])
        response = ToolResponse(
            ok=False,
            error=f"The request was missing or had a wrong value for: {fields}.",
            summary=f"{tool}: bad request",
        )
    except ToolFailed as failure:
        response = ToolResponse(ok=False, error=str(failure), summary=failure.summary)
    except Exception:
        logger.exception("tool %s failed", tool)
        await session.rollback()
        response = ToolResponse(
            ok=False, error="Something went wrong on our side.", summary=f"{tool}: failed"
        )

    session.add(
        ToolCall(
            call_id=body.call_id,
            tool=tool,
            arguments=body.arguments,
            succeeded=response.ok,
            result=response.result,
            error=response.error,
            summary=response.summary,
            duration_ms=round((time.perf_counter() - started) * 1000),
        )
    )
    await session.commit()
    return response


@router.post(
    "/calls/{call_id}/ended",
    dependencies=[Depends(require_agent)],
    status_code=status.HTTP_204_NO_CONTENT,
)
async def call_ended(call_id: uuid.UUID, session: SessionDep) -> None:
    """The agent says the call is over. No tool can be used on it after this."""
    call = await session.get(Call, call_id)
    if call is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such call")
    if call.ended_at is None:
        call.ended_at = datetime.now(UTC)
        await session.commit()
