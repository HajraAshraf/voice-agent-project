"""The actions the voice agent can take during a call, and a log of every one.

The agent never touches the database. It sends each tool request here with the call's ID,
and the backend works out the customer from the call, so the language model can only ever
see that customer's own orders, whatever order number it asks for. Every request is written
to the tool_calls table, whether it worked or not.

Changing an order takes two steps. The agent asks for a change (request_cancellation,
request_return), and the backend checks the store's rules, works out the refund itself and
returns a sentence to read back. Nothing changes until confirm_request arrives with the
customer's own reply, which the agent's code copies from the transcript, and that reply is
a clear yes. See app/order_rules.py for the rules.

The agent also reads its memory of the customer here at the start of a call, and leaves a
short summary at the end.
"""

import logging
import re
import secrets
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Path, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import settings
from app.database import SessionDep
from app.knowledge.search import search
from app.models import (
    Call,
    Customer,
    Order,
    OrderRequest,
    OrderStatus,
    PaymentMethod,
    Refund,
    RefundStatus,
    RequestKind,
    RequestStatus,
    ToolCall,
)
from app.order_rules import (
    REFUND_TIME,
    cancel_blocker,
    cancel_refund,
    is_clear_yes,
    refund_words,
    return_blocker,
    return_deadline,
    return_refund,
    rupees,
    spoken_number,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/agent", tags=["agent"])

# What the agent is told each status means, in words it can say to the customer.
STATUS_WORDS = {
    OrderStatus.PLACED: "placed, not shipped yet",
    OrderStatus.SHIPPED: "shipped and on its way",
    OrderStatus.OUT_FOR_DELIVERY: "out for delivery today",
    OrderStatus.DELIVERED: "delivered",
    OrderStatus.CANCELLED: "cancelled",
    OrderStatus.RETURN_REQUESTED: "delivered, and a return has been started",
}
PAYMENT_WORDS = {
    PaymentMethod.CARD: "card",
    PaymentMethod.UPI: "UPI",
    PaymentMethod.COD: "cash on delivery",
    PaymentMethod.WALLET: "Meridian Wallet",
}
REFUND_STATUS_WORDS = {
    RefundStatus.SCHEDULED: "on its way",
    RefundStatus.AWAITING_REVIEW: "waiting for our team to approve it",
    RefundStatus.APPROVED: "approved and on its way",
    RefundStatus.REJECTED: "not approved by our team",
}


# Declared as a security scheme so the Swagger page at /docs has an Authorize button for it.
agent_key = HTTPBearer(
    scheme_name="Agent key",
    description="The AGENT_API_KEY value. Paste the key only: Swagger adds the Bearer prefix.",
    auto_error=False,
)


def require_agent(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(agent_key)],
) -> None:
    if credentials is None or not secrets.compare_digest(
        credentials.credentials.encode(), settings.agent_api_key.encode()
    ):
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
        "paid_by": PAYMENT_WORDS[order.payment_method],
        "can_cancel": cancel_blocker(order) is None or None,
        "return_open_until": (
            deadline.isoformat()
            if (deadline := return_deadline(order)) and deadline >= today
            else None
        ),
        "refunds": [
            f"{rupees(refund.amount_paise)}, {REFUND_STATUS_WORDS[refund.status]}"
            for refund in order.refunds
        ]
        or None,
    }
    return {key: value for key, value in details.items() if value is not None}


class NoArguments(BaseModel):
    pass


class OrderNumberArguments(BaseModel):
    order_number: str


ORDER_DETAILS = (selectinload(Order.items), selectinload(Order.refunds))


async def list_orders(session: AsyncSession, call: Call, _: NoArguments) -> ToolOutcome:
    orders = list(
        await session.scalars(
            select(Order)
            .options(*ORDER_DETAILS)
            .where(Order.customer_id == call.customer_id)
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


async def find_order(
    session: AsyncSession, call: Call, order_number: str, lock: bool = False
) -> Order:
    """One of the caller's own orders, by the number they said."""
    # Speech-to-text writes "451 792" or "4-5-1-7-9-2" as often as "451792".
    number = re.sub(r"\D", "", order_number)
    if len(number) != 6:
        raise ToolFailed(
            "Order numbers have six digits. Ask the customer to read theirs out again.",
            summary=f"Order “{order_number}”: not a valid order number",
        )
    # Filtered by the call's customer, so another customer's order is simply not found.
    query = (
        select(Order)
        .options(*ORDER_DETAILS)
        .where(Order.customer_id == call.customer_id, Order.order_number == number)
    )
    order = await session.scalar(query.with_for_update(of=Order) if lock else query)
    if order is None:
        raise ToolFailed(
            f"There is no order {number} on this customer's account.",
            summary=f"Order {number}: not found on your account",
        )
    return order


async def get_order(session: AsyncSession, call: Call, args: OrderNumberArguments) -> ToolOutcome:
    order = await find_order(session, call, args.order_number)
    number = order.order_number
    today = datetime.now(UTC).date()
    return ToolOutcome(
        result={"today": today.isoformat(), "order": describe_order(order, today)},
        summary=f"Order {number}: {STATUS_WORDS[order.status]}",
    )


class QuestionArguments(BaseModel):
    question: str = Field(min_length=2, max_length=300)


async def search_help(session: AsyncSession, _call: Call, args: QuestionArguments) -> ToolOutcome:
    """Passages from the store's policy documents that answer the question, each with where
    it came from. The same for every customer: policies aren't personal."""
    found = await search(session, args.question)
    asked = args.question if len(args.question) <= 60 else args.question[:57] + "..."
    if not found:
        return ToolOutcome(
            result={
                "passages": [],
                "note": "Nothing in the store policies answers this. Say you don't know, "
                "and don't guess.",
            },
            summary=f"Searched store policies: “{asked}” (nothing relevant)",
        )
    titles = list(dict.fromkeys(passage.title for passage in found))
    return ToolOutcome(
        result={
            "passages": [{"source": passage.source, "text": passage.text} for passage in found]
        },
        summary=f"Searched store policies: “{asked}” ({', '.join(titles)})",
    )


class ReturnArguments(BaseModel):
    order_number: str
    reason: str = Field(min_length=2, max_length=200)


class RequestArguments(BaseModel):
    request_id: uuid.UUID


class ConfirmArguments(BaseModel):
    request_id: uuid.UUID
    # Filled in by the agent's code from the transcript, never by the language model.
    customer_words: str = Field(default="", max_length=300)


KIND_WORDS = {RequestKind.CANCEL: "Cancellation", RequestKind.RETURN: "Return"}


def needs_review(paise: int) -> bool:
    return paise > settings.refund_review_above_rupees * 100


def items_words(order: Order) -> str:
    names = [item.product_name for item in order.items]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


async def changes_made(session: AsyncSession, call: Call) -> int:
    count = await session.scalar(
        select(func.count())
        .select_from(OrderRequest)
        .where(OrderRequest.call_id == call.id, OrderRequest.status == RequestStatus.CONFIRMED)
    )
    return count or 0


async def check_change_limit(session: AsyncSession, call: Call) -> None:
    if await changes_made(session, call) >= settings.actions_per_call:
        raise ToolFailed(
            f"This call has already made {settings.actions_per_call} changes, the most one "
            "call can make. Ask the customer to use My Orders on the website for more.",
            summary="Change refused: the limit for one call was reached",
        )


async def clear_pending(session: AsyncSession, call: Call, order: Order) -> None:
    """Make way for a new request: this call's older requests are dropped, since the agent
    only follows its latest one, and lapsed ones on the order are marked so."""
    now = datetime.now(UTC)
    pending = await session.scalars(
        select(OrderRequest)
        .where(
            OrderRequest.status == RequestStatus.PENDING,
            (OrderRequest.call_id == call.id) | (OrderRequest.order_id == order.id),
        )
        .with_for_update()
    )
    for request in pending:
        if request.call_id == call.id:
            request.status, request.decided_at = RequestStatus.DECLINED, now
        elif request.expires_at <= now:
            request.status, request.decided_at = RequestStatus.EXPIRED, now
        else:
            raise ToolFailed(
                "Another change to this order is already waiting for an answer. "
                "Ask the customer to try again in a few minutes.",
                summary=f"Order {order.order_number}: another change is already waiting",
            )
    await session.flush()


async def open_request(
    session: AsyncSession,
    call: Call,
    order: Order,
    kind: RequestKind,
    refund_paise: int,
    read_back: str,
    reason: str | None = None,
) -> ToolOutcome:
    await clear_pending(session, call, order)
    request = OrderRequest(
        call_id=call.id,
        order_id=order.id,
        kind=kind,
        reason=reason,
        refund_paise=refund_paise,
        status=RequestStatus.PENDING,
        expires_at=datetime.now(UTC) + timedelta(minutes=settings.request_minutes),
    )
    session.add(request)
    await session.flush()
    amount = f" ({rupees(refund_paise)} refund)" if refund_paise else ""
    return ToolOutcome(
        result={
            "request_id": str(request.id),
            "read_back": read_back,
            "next": "Say the read_back to the customer, then stop and wait for their answer. "
            "Nothing has changed yet.",
        },
        summary=f"{KIND_WORDS[kind]} requested: order {order.order_number}{amount}, "
        "waiting for your yes",
    )


async def request_cancellation(
    session: AsyncSession, call: Call, args: OrderNumberArguments
) -> ToolOutcome:
    """Check that an order can be cancelled, and return what to read back. Changes nothing."""
    order = await find_order(session, call, args.order_number, lock=True)
    if blocker := cancel_blocker(order):
        raise ToolFailed(blocker, summary=f"Order {order.order_number}: can't be cancelled")
    await check_change_limit(session, call)
    refund = cancel_refund(order)
    review = needs_review(refund)
    read_back = (
        f"Just to confirm: cancel order {spoken_number(order.order_number)}, "
        f"{items_words(order)}. {refund_words(refund, order.payment_method)}"
        + (", once our team approves it" if review else "")
        + (". " if refund else " ")
        + "Shall I go ahead?"
    )
    return await open_request(session, call, order, RequestKind.CANCEL, refund, read_back)


async def returns_this_month(session: AsyncSession, call: Call) -> int:
    start = datetime.now(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    count = await session.scalar(
        select(func.count())
        .select_from(OrderRequest)
        .join(Order, OrderRequest.order_id == Order.id)
        .where(
            Order.customer_id == call.customer_id,
            OrderRequest.kind == RequestKind.RETURN,
            OrderRequest.status == RequestStatus.CONFIRMED,
            OrderRequest.decided_at >= start,
        )
    )
    return count or 0


async def request_return(session: AsyncSession, call: Call, args: ReturnArguments) -> ToolOutcome:
    """Check that an order can be returned, and return what to read back. Changes nothing."""
    order = await find_order(session, call, args.order_number, lock=True)
    if blocker := return_blocker(order, datetime.now(UTC).date()):
        raise ToolFailed(blocker, summary=f"Order {order.order_number}: can't be returned")
    await check_change_limit(session, call)
    earlier = await returns_this_month(session, call)
    refund = return_refund(order, earlier)
    charge = (
        " after the 49 rupee pickup charge, since it isn't your first return this month"
        if earlier
        else ""
    )
    review = needs_review(refund)
    read_back = (
        f"Just to confirm: return order {spoken_number(order.order_number)}, "
        f"{items_words(order)}. A courier will pick it up, usually within two business days, "
        f"and once it passes our check, {refund_words(refund, order.payment_method)}{charge}"
        + (". Because the refund is large, our team approves it first" if review else "")
        + ". Shall I go ahead?"
    )
    return await open_request(
        session, call, order, RequestKind.RETURN, refund, read_back, reason=args.reason
    )


async def pending_request(
    session: AsyncSession, call: Call, request_id: uuid.UUID
) -> tuple[OrderRequest, Order]:
    """A request made on this call, and its order, both locked until the transaction ends.
    A request from another call is simply not found. The order is locked first, in the
    same order as when a request is made, so the two can't deadlock."""
    order_id = await session.scalar(
        select(OrderRequest.order_id).where(
            OrderRequest.id == request_id, OrderRequest.call_id == call.id
        )
    )
    if order_id is None:
        raise ToolFailed(
            "There is no change waiting for an answer on this call.",
            summary="No change was waiting for an answer",
        )
    order = await session.scalar(
        select(Order).options(*ORDER_DETAILS).where(Order.id == order_id).with_for_update(of=Order)
    )
    request = await session.scalar(
        select(OrderRequest).where(OrderRequest.id == request_id).with_for_update()
    )
    assert order is not None and request is not None  # foreign keys, and nothing deletes them
    return request, order


def done_words(order: Order, request: OrderRequest, refund: Refund | None) -> str:
    action = "cancelled" if request.kind is RequestKind.CANCEL else "booked for return"
    words = f"Order {spoken_number(order.order_number)} is {action}."
    if refund is None:
        return words + " There is nothing to refund."
    if refund.status is RefundStatus.AWAITING_REVIEW:
        return (
            words + f" The refund of {rupees(refund.amount_paise)} is waiting for our team to "
            f"approve it, then reaches you {REFUND_TIME[refund.method]}."
        )
    when = "once the return passes our check, " if request.kind is RequestKind.RETURN else ""
    return words + (
        f" The refund of {rupees(refund.amount_paise)} reaches you {when}"
        f"{REFUND_TIME[refund.method]}."
    )


async def confirm_request(session: AsyncSession, call: Call, args: ConfirmArguments) -> ToolOutcome:
    """Make the change, if the customer's own words are a clear yes. Safe to send twice."""
    request, order = await pending_request(session, call, args.request_id)
    number = order.order_number
    kind = KIND_WORDS[request.kind]

    if request.status is RequestStatus.CONFIRMED:
        refund = await session.scalar(select(Refund).where(Refund.request_id == request.id))
        return ToolOutcome(
            result={"done": done_words(order, request, refund), "already_done": True},
            summary=f"{kind} of order {number} was already confirmed",
        )
    if request.status is not RequestStatus.PENDING:
        raise ToolFailed(
            "That change was dropped. If the customer still wants it, ask for it again "
            "and read the new details back.",
            summary=f"{kind} of order {number}: no longer waiting",
        )
    now = datetime.now(UTC)
    if request.expires_at <= now:
        request.status, request.decided_at = RequestStatus.EXPIRED, now
        raise ToolFailed(
            "The customer didn't answer in time, so nothing was changed. Ask for the change "
            "again and read the details back.",
            summary=f"{kind} of order {number}: not confirmed in time",
        )
    if not is_clear_yes(args.customer_words):
        heard = args.customer_words.strip() or "nothing"
        raise ToolFailed(
            f"The customer's last words were “{heard}”, which isn't a clear yes, so nothing "
            "was changed. Ask them plainly whether to go ahead. If they want something "
            "different, drop this change and ask for the new one.",
            summary=f"{kind} of order {number}: waiting for a clear yes",
        )
    await check_change_limit(session, call)
    today = now.date()
    blocker = (
        cancel_blocker(order)
        if request.kind is RequestKind.CANCEL
        else return_blocker(order, today)
    )
    if blocker:
        request.status, request.decided_at = RequestStatus.DECLINED, now
        raise ToolFailed(blocker, summary=f"{kind} of order {number}: no longer allowed")

    if request.kind is RequestKind.CANCEL:
        order.status, order.cancelled_at = OrderStatus.CANCELLED, now
    else:
        order.status = OrderStatus.RETURN_REQUESTED
    request.status, request.decided_at = RequestStatus.CONFIRMED, now
    request.customer_reply = args.customer_words.strip()
    refund = None
    if request.refund_paise:
        method = order.payment_method
        refund = Refund(
            order_id=order.id,
            request_id=request.id,
            amount_paise=request.refund_paise,
            # Cash on delivery is refunded to Meridian Wallet.
            method=PaymentMethod.WALLET if method is PaymentMethod.COD else method,
            status=(
                RefundStatus.AWAITING_REVIEW
                if needs_review(request.refund_paise)
                else RefundStatus.SCHEDULED
            ),
        )
        session.add(refund)
    await session.flush()

    done = "cancelled" if request.kind is RequestKind.CANCEL else "return booked"
    money = ""
    if refund is not None:
        money = f", {rupees(refund.amount_paise)} refund" + (
            " waiting for approval" if refund.status is RefundStatus.AWAITING_REVIEW else ""
        )
    return ToolOutcome(
        result={"done": done_words(order, request, refund)},
        summary=f"Order {number} {done}{money}",
    )


async def decline_request(session: AsyncSession, call: Call, args: RequestArguments) -> ToolOutcome:
    """The customer said no, or wants something else: drop the waiting change."""
    request, order = await pending_request(session, call, args.request_id)
    if request.status is RequestStatus.PENDING:
        request.status, request.decided_at = RequestStatus.DECLINED, datetime.now(UTC)
    return ToolOutcome(
        result={
            "dropped": True,
            # Said plainly, because "I've cancelled that request" sounds like the order went.
            "say": f"Okay, I won't go ahead. Order {spoken_number(order.order_number)} stays "
            "exactly as it is, and nothing was cancelled, returned or refunded.",
        },
        summary=f"{KIND_WORDS[request.kind]} of order {order.order_number}: not going ahead",
    )


@dataclass
class Tool:
    arguments: type[BaseModel]
    run: Callable[[AsyncSession, Call, Any], Awaitable[ToolOutcome]]


TOOLS: dict[str, Tool] = {
    "list_orders": Tool(NoArguments, list_orders),
    "get_order": Tool(OrderNumberArguments, get_order),
    "search_help": Tool(QuestionArguments, search_help),
    "request_cancellation": Tool(OrderNumberArguments, request_cancellation),
    "request_return": Tool(ReturnArguments, request_return),
    "confirm_request": Tool(ConfirmArguments, confirm_request),
    "decline_request": Tool(RequestArguments, decline_request),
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
async def run_tool(
    tool: Annotated[str, Path(description="One of: " + ", ".join(TOOLS))],
    body: ToolRequest,
    session: SessionDep,
) -> ToolResponse:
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

    started = time.perf_counter()
    try:
        outcome = await spec.run(session, call, spec.arguments.model_validate(body.arguments))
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


# How much of the past the agent is reminded of at the start of a call.
MEMORY_CALLS = 3
MEMORY_DAYS = 30
SUMMARY_CHARACTERS = 500


class EarlierCall(BaseModel):
    date: str
    summary: str


class CallContext(BaseModel):
    first_name: str
    earlier_calls: list[EarlierCall]


@router.get("/calls/{call_id}/context", dependencies=[Depends(require_agent)])
async def call_context(call_id: uuid.UUID, session: SessionDep) -> CallContext:
    """What the agent knows about the caller before they speak: their first name, and short
    summaries of their last few calls. Summaries the customer cleared are gone for good."""
    call = await session.get(Call, call_id)
    if call is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such call")
    customer = await session.get(Customer, call.customer_id)
    assert customer is not None  # calls.customer_id is a foreign key
    earlier = await session.scalars(
        select(Call)
        .where(
            Call.customer_id == call.customer_id,
            Call.id != call.id,
            Call.summary.is_not(None),
            Call.created_at >= datetime.now(UTC) - timedelta(days=MEMORY_DAYS),
        )
        .order_by(Call.created_at.desc())
        .limit(MEMORY_CALLS)
    )
    return CallContext(
        first_name=customer.name.split()[0],
        earlier_calls=[
            EarlierCall(date=past.created_at.date().isoformat(), summary=past.summary or "")
            for past in earlier
        ],
    )


class CallEnded(BaseModel):
    summary: str | None = None


@router.post(
    "/calls/{call_id}/ended",
    dependencies=[Depends(require_agent)],
    status_code=status.HTTP_204_NO_CONTENT,
)
async def call_ended(
    call_id: uuid.UUID, session: SessionDep, body: CallEnded | None = None
) -> None:
    """The agent says the call is over, with a short summary for next time if it has one.
    No tool can be used on the call after this."""
    call = await session.get(Call, call_id)
    if call is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such call")
    if call.ended_at is None:
        call.ended_at = datetime.now(UTC)
    if body is not None and body.summary and body.summary.strip():
        call.summary = body.summary.strip()[:SUMMARY_CHARACTERS]
    await session.commit()
