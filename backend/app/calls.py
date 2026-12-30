"""Start a voice call: a new LiveKit room, a pass for that room only, and the agent sent to it."""

import json
import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, HTTPException, status
from livekit import api
from pydantic import BaseModel
from sqlalchemy import func, select, update

from app.auth import CurrentCustomer
from app.config import settings
from app.database import SessionDep
from app.models import Call, ToolCall

router = APIRouter(prefix="/calls", tags=["calls"])


class CallStarted(BaseModel):
    # LiveKit's web code (TokenSource.endpoint) reads these two names.
    server_url: str
    participant_token: str
    room_name: str
    call_id: uuid.UUID
    # The agent hangs up after this many seconds. The web app shows the time left.
    max_call_seconds: int


def call_token(customer_id: uuid.UUID, customer_name: str, call: Call) -> str:
    """Sign a pass that joins this one room, as this customer, and brings the agent along.

    The browser can read the pass but not change it, because only the backend has the
    secret. So the agent can trust the IDs in it. It holds IDs only, never personal details.
    """
    dispatch = api.RoomAgentDispatch(
        agent_name=settings.livekit_agent_name,
        deployment=settings.livekit_agent_deployment,
        metadata=json.dumps(
            {
                "call_id": str(call.id),
                "customer_id": str(customer_id),
                "max_call_seconds": settings.max_call_seconds,
            }
        ),
    )
    return (
        api.AccessToken(settings.livekit_api_key, settings.livekit_api_secret)
        .with_identity(f"customer-{customer_id}")
        .with_name(customer_name)
        .with_ttl(settings.call_token_lifetime)
        .with_grants(
            api.VideoGrants(
                room_join=True,
                room=call.room_name,
                can_publish=True,
                can_publish_sources=["microphone"],
                can_subscribe=True,
                can_publish_data=True,
            )
        )
        .with_room_config(api.RoomConfiguration(agents=[dispatch]))
        .to_jwt()
    )


async def calls_today(session: SessionDep, customer_id: uuid.UUID | None = None) -> int:
    """Calls started since midnight UTC, by one customer or by everyone."""
    midnight = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    query = select(func.count()).select_from(Call).where(Call.created_at >= midnight)
    if customer_id is not None:
        query = query.where(Call.customer_id == customer_id)
    return await session.scalar(query) or 0


@router.post("", status_code=status.HTTP_201_CREATED)
async def start_call(customer: CurrentCustomer, session: SessionDep) -> CallStarted:
    """Start a voice call: returns a pass for a new LiveKit room that only you can join, and sends
    the agent there. Anything the browser sends (room name, identity, agent) is ignored: the
    backend decides."""
    if await calls_today(session, customer.id) >= settings.calls_per_customer_per_day:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "You've used today's demo calls on this account. Try another demo account, "
            "or come back tomorrow.",
        )
    if await calls_today(session) >= settings.calls_per_day:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Today's demo calls are all used up. Please come back tomorrow.",
        )

    call = Call(id=uuid.uuid4(), customer_id=customer.id)
    # A new room every time, because LiveKit only sends the agent when a room is created.
    call.room_name = f"call-{call.id.hex}"
    session.add(call)
    await session.commit()
    return CallStarted(
        server_url=settings.livekit_url,
        participant_token=call_token(customer.id, customer.name, call),
        room_name=call.room_name,
        call_id=call.id,
        max_call_seconds=settings.max_call_seconds,
    )


class ToolCallOut(BaseModel):
    tool: str
    arguments: dict[str, Any]
    succeeded: bool
    summary: str
    error: str | None
    duration_ms: int
    created_at: datetime


@router.get("/{call_id}/tool-calls")
async def call_tool_calls(
    call_id: uuid.UUID, customer: CurrentCustomer, session: SessionDep
) -> list[ToolCallOut]:
    """What the agent did during one of your calls, oldest first."""
    call = await session.get(Call, call_id)
    if call is None or call.customer_id != customer.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such call")
    tool_calls = await session.scalars(
        select(ToolCall).where(ToolCall.call_id == call_id).order_by(ToolCall.created_at)
    )
    return [ToolCallOut.model_validate(row, from_attributes=True) for row in tool_calls]


class RecentCall(BaseModel):
    call_id: uuid.UUID
    started_at: datetime
    summary: str


@router.get("/recent")
async def recent_calls(customer: CurrentCustomer, session: SessionDep) -> list[RecentCall]:
    """Your last few calls that the agent remembers, newest first. These are the summaries it
    reads at the start of your next call."""
    calls = await session.scalars(
        select(Call)
        .where(Call.customer_id == customer.id, Call.summary.is_not(None))
        .order_by(Call.created_at.desc())
        .limit(5)
    )
    return [
        RecentCall(call_id=call.id, started_at=call.created_at, summary=call.summary or "")
        for call in calls
    ]


@router.delete("/summaries", status_code=status.HTTP_204_NO_CONTENT)
async def forget_calls(customer: CurrentCustomer, session: SessionDep) -> None:
    """Forget my past calls: the agent no longer remembers any of them. The calls themselves
    stay, because the daily call limit counts them."""
    await session.execute(update(Call).where(Call.customer_id == customer.id).values(summary=None))
    await session.commit()
