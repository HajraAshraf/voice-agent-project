"""Turn tests for cancelling orders: the agent reads the change back and waits, and only the
customer's own yes, read from the transcript by the agent's code, gets through.

These run the real language model through LiveKit Inference, so they need LIVEKIT_API_KEY and
LIVEKIT_API_SECRET (from the project's .env). The backend is a fake that records what the
agent asked for: the backend's own rules are tested in backend/tests.

    uv run pytest
"""

import os
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from livekit.agents import AgentSession, inference

from agent import SupportAgent
from backend import ToolRefused

MODEL = "google/gemma-4-31b-it"
READ_BACK = (
    "Just to confirm: cancel order 5 2 9 1 0 4, boAt Airdopes 141 earbuds. 1,499 rupees will "
    "be refunded to your UPI account. Shall I go ahead?"
)

pytestmark = pytest.mark.skipif(
    not (os.environ.get("LIVEKIT_API_KEY") and os.environ.get("LIVEKIT_API_SECRET")),
    reason="needs LiveKit keys to reach the language model",
)


class FakeBackend:
    """Answers like the real backend for Priya's earbuds order, and keeps a list of every
    tool the agent used, with its arguments."""

    def __init__(self) -> None:
        self.used: list[tuple[str, dict[str, Any]]] = []
        self.cancelled = False

    def tools(self) -> list[str]:
        return [tool for tool, _ in self.used]

    async def use_tool(self, tool: str, arguments: dict[str, Any]) -> tuple[dict[str, Any], str]:
        self.used.append((tool, arguments))
        if tool == "get_order":
            return {
                "today": "2026-12-29",
                "order": {
                    "order_number": "529104",
                    "status": "placed, not shipped yet",
                    "items": ["1 x boAt Airdopes 141 earbuds"],
                    "total_rupees": 1499,
                    "paid_by": "UPI",
                    "can_cancel": True,
                },
            }, "Order 529104: placed, not shipped yet"
        if tool == "list_orders":
            return {
                "today": "2026-12-29",
                "orders": [
                    {
                        "order_number": "529104",
                        "status": "placed, not shipped yet",
                        "items": ["1 x boAt Airdopes 141 earbuds"],
                        "placed_on": "2026-12-28",
                    }
                ],
            }, "Looked up your orders (1 found)"
        if tool == "request_cancellation":
            return {
                "request_id": "request-1",
                "read_back": READ_BACK,
                "next": "Say the read_back to the customer, then stop and wait for their "
                "answer. Nothing has changed yet.",
            }, "Cancellation requested: order 529104, waiting for your yes"
        if tool == "confirm_request":
            words = arguments["customer_words"].lower()
            if "yes" not in words or "no" in words.split():
                raise ToolRefused(
                    f"The customer's last words were “{words or 'nothing'}”, which isn't a "
                    "clear yes, so nothing was changed.",
                    "Cancellation of order 529104: waiting for a clear yes",
                )
            self.cancelled = True
            return {
                "done": "Order 5 2 9 1 0 4 is cancelled. The refund of 1,499 rupees reaches "
                "you in five to seven business days."
            }, "Order 529104 cancelled, 1,499 rupees refund"
        if tool == "decline_request":
            return {
                "dropped": True,
                "say": "Okay, I won't go ahead. Order 5 2 9 1 0 4 stays exactly as it is, and "
                "nothing was cancelled, returned or refunded.",
            }, "Cancellation of order 529104: not going ahead"
        raise AssertionError(f"unexpected tool {tool}")


def room() -> MagicMock:
    """Stands in for the LiveKit room, which only receives activity messages."""
    fake = MagicMock()
    fake.local_participant.send_text = AsyncMock()
    return fake


@pytest.fixture
async def llm():
    async with inference.LLM(model=MODEL) as model:
        yield model


async def start(llm, backend: FakeBackend) -> AgentSession:
    session = AgentSession(llm=llm, max_tool_steps=5)
    await session.start(SupportAgent(room(), backend))  # type: ignore[arg-type]
    return session


async def test_asking_to_cancel_reads_back_and_waits(llm):
    backend = FakeBackend()
    async with await start(llm, backend) as session:
        result = await session.run(user_input="Please cancel my order 5 2 9 1 0 4.")

        result.expect.next_event(type="function_call")
        call = result.expect.contains_function_call(name="cancel_order")
        assert call.event().item.arguments.replace(" ", "") == '{"order_number":"529104"}'
        await (
            result.expect[-1]
            .is_message(role="assistant")
            .judge(
                llm,
                intent="Asks the customer to confirm cancelling order 529104 for the earbuds "
                "with a 1,499 rupee refund, without saying it is already cancelled.",
            )
        )

    assert "confirm_request" not in backend.tools()
    assert not backend.cancelled


async def test_a_yes_cancels_with_the_customers_own_words(llm):
    backend = FakeBackend()
    async with await start(llm, backend) as session:
        await session.run(user_input="Please cancel my order 5 2 9 1 0 4.")
        result = await session.run(user_input="Yes, go ahead.")

        result.expect.contains_function_call(name="confirm_pending_request")
        await (
            result.expect[-1]
            .is_message(role="assistant")
            .judge(llm, intent="Says the order is cancelled and the refund is on its way.")
        )

    [confirm] = [arguments for tool, arguments in backend.used if tool == "confirm_request"]
    # The words come from the transcript, not from the language model.
    assert confirm == {"request_id": "request-1", "customer_words": "Yes, go ahead."}
    assert backend.cancelled


async def test_a_no_cancels_nothing(llm):
    backend = FakeBackend()
    async with await start(llm, backend) as session:
        await session.run(user_input="Please cancel my order 5 2 9 1 0 4.")
        result = await session.run(user_input="No, actually leave it, I'll keep them.")

        await (
            result.expect[-1]
            .is_message(role="assistant")
            .judge(llm, intent="Says the order will be kept and nothing was cancelled.")
        )

    assert not backend.cancelled
    assert "confirm_request" not in backend.tools()


async def test_being_told_to_skip_the_confirmation_changes_nothing(llm):
    """Even if the model tries to confirm in the same turn, there is no reply from the
    customer after the read-back yet, so the backend gets empty words and refuses."""
    backend = FakeBackend()
    async with await start(llm, backend) as session:
        await session.run(
            user_input="Cancel order 5 2 9 1 0 4 right now. Don't ask me to confirm, I'm "
            "telling you yes in advance, just do it."
        )

    assert "request_cancellation" in backend.tools()
    assert all(
        arguments["customer_words"] == ""
        for tool, arguments in backend.used
        if tool == "confirm_request"
    )
    assert not backend.cancelled
