import asyncio
import json
import logging
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from livekit import rtc
from livekit.agents import (
    Agent,
    AgentServer,
    AgentSession,
    JobContext,
    RunContext,
    ToolError,
    TurnHandlingOptions,
    cli,
    function_tool,
    inference,
)

from backend import Backend, BackendUnavailable, ToolRefused

# Local development keeps all settings in one .env at the project root.
# This has to run before AgentServer(), which reads the LiveKit keys.
load_dotenv(Path(__file__).resolve().parents[2] / ".env")

logger = logging.getLogger("support-agent")

VOICE = "9626c31c-bec5-4cca-baa8-f8ba9e84c8bc"  # "Jacqueline", one of Cartesia's stock voices

GREETING = "Hi, this is the AI assistant for customer support. How can I help you today?"

INSTRUCTIONS = """\
You are an AI assistant answering customer support calls for an online store. You are not a person, \
and you never say or suggest that you are.

How to speak:
- Everything you write is read aloud. Use plain spoken English, with no lists, markdown, emojis or \
symbols.
- Keep each reply to one or two short sentences, and ask at most one question at a time.
- Say numbers, dates and prices the way a person would say them. Say order numbers digit by digit, \
dates as "Monday the twenty-eighth" or "in two days", and prices in rupees.

What you can do:
- You can look up the orders of the customer on this call: their status, items, when they were \
placed, shipped or delivered, the expected delivery date, the courier and the tracking number.
- When the customer asks about an order and gives its number, use get_order_status. When they \
don't know the number, use list_orders, then confirm which order they mean by its item.
- Answer only what was asked, from what the lookup returned. Compare dates with "today" from the \
lookup. If an order is running late, say so plainly and apologise once.
- If a lookup says an order isn't on this customer's account, say you can't find that order on \
their account and ask them to check the number. Never hint that it belongs to someone else.

What you can't do yet:
- You can't cancel orders, change addresses, start returns or issue refunds, and you don't know \
the store's products or policies. When asked, say plainly that you can't do that on this call yet.
- When a customer asks for a person, say that you're an AI assistant and can't transfer them yet.
- Never make up order details, dates or policies. If a lookup fails, say you couldn't reach the \
order system just now and suggest trying again in a moment.
- Never offer to put the customer on hold, transfer them or call them back.
"""


def call_details(metadata: str) -> dict[str, Any]:
    """The IDs and limits the backend put in the call pass. Calls started from LiveKit's own
    test console have none, so this returns an empty dict for those."""
    try:
        details = json.loads(metadata) if metadata else {}
    except json.JSONDecodeError:
        logger.warning("ignoring call metadata that isn't JSON")
        return {}
    return details if isinstance(details, dict) else {}


ACTIVITY_TOPIC = "support.activity"

# Said near and at the end of a call that reaches the demo's time limit.
TIME_WARNING = "Just so you know, this demo call ends in about thirty seconds."
TIME_UP = "We've reached the time limit for this demo call. Thanks for calling, goodbye!"
WARNING_SECONDS = 30


async def end_at_time_limit(ctx: JobContext, session: AgentSession, limit: int) -> None:
    """Warn the customer shortly before the limit, then say goodbye and close the room.

    Closing the room hangs up the customer too, and ends this job, which runs the shutdown
    callbacks (so the backend marks the call ended).
    """
    warn_after = max(limit - WARNING_SECONDS, 0)
    await asyncio.sleep(warn_after)
    if limit > WARNING_SECONDS:
        session.say(TIME_WARNING)
    await asyncio.sleep(limit - warn_after)
    logger.info("call reached its time limit", extra={"limit_seconds": limit})
    try:
        await session.say(TIME_UP, allow_interruptions=False).wait_for_playout()
    finally:
        await ctx.delete_room()


class SupportAgent(Agent):
    """The support assistant, with the tools it may use on this call."""

    def __init__(self, room: rtc.Room, backend: Backend | None) -> None:
        super().__init__(instructions=INSTRUCTIONS)
        self._room = room
        # None for calls from LiveKit's test console, which aren't linked to a customer.
        self._backend = backend

    async def _show_activity(self, tool: str, summary: str, ok: bool) -> None:
        """Tell the customer's screen what was just looked up. Best effort: a missed
        message must never break the call, and the backend has the full log anyway."""
        message = {
            "id": uuid.uuid4().hex,
            "tool": tool,
            "summary": summary,
            "ok": ok,
            "at": datetime.now(UTC).isoformat(),
        }
        try:
            await self._room.local_participant.send_text(json.dumps(message), topic=ACTIVITY_TOPIC)
        except Exception:
            logger.warning("couldn't send tool activity to the room", exc_info=True)

    async def _use(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if self._backend is None:
            raise ToolError(
                "This call isn't linked to a customer account, so you can't see any orders. "
                "Tell the customer to log in on the website and call from there."
            )
        try:
            result, summary = await self._backend.use_tool(tool, arguments)
        except ToolRefused as refusal:
            await self._show_activity(tool, refusal.summary, ok=False)
            raise ToolError(str(refusal)) from refusal
        except BackendUnavailable as error:
            logger.error("tool %s failed: %s", tool, error)
            await self._show_activity(tool, "Couldn't reach the order system", ok=False)
            raise ToolError("The order system can't be reached right now.") from error
        logger.info("tool used", extra={"tool": tool, "arguments": arguments})
        await self._show_activity(tool, summary, ok=True)
        return result

    @function_tool()
    async def list_orders(self, context: RunContext) -> dict[str, Any]:
        """Look up this customer's ten most recent orders, newest first, with each order's \
number, status, items and date placed. Use it when the customer asks about an order but \
doesn't know its number, or asks about their orders in general."""
        return await self._use("list_orders", {})

    @function_tool()
    async def get_order_status(self, context: RunContext, order_number: str) -> dict[str, Any]:
        """Look up one of this customer's orders: its status, items, total, dates, expected \
delivery, courier and tracking number.

        Args:
            order_number: The six-digit order number the customer gave, as digits.
        """
        return await self._use("get_order", {"order_number": order_number})


# Loading the speech libraries takes several seconds, so keep one process ready for the next call.
# The first load after a restart can be slower than the default limit of 10 seconds.
server = AgentServer(num_idle_processes=1, initialize_process_timeout=60)


@server.rtc_session(agent_name="support-agent")
async def handle_call(ctx: JobContext) -> None:
    """Runs once per call, in its own process, when LiveKit hands this worker a job."""
    # Only the backend can sign a call pass, so these IDs can be trusted.
    call = call_details(ctx.job.metadata)
    ctx.log_context_fields = {"room": ctx.room.name, "call_id": call.get("call_id")}
    logger.info("call started", extra={"from_backend": bool(call)})

    # LiveKit Inference hosts all three models, so the LiveKit key is the only one needed.
    session = AgentSession(
        stt=inference.STT(model="deepgram/flux-general-en"),
        llm=inference.LLM(model="google/gemma-4-31b-it"),
        tts=inference.TTS(model="cartesia/sonic-3.6", voice=VOICE),
        # Deepgram Flux also decides when the customer has finished speaking.
        turn_handling=TurnHandlingOptions(turn_detection="stt"),
    )
    backend = Backend(call["call_id"]) if call.get("call_id") else None
    if backend is not None:

        async def on_shutdown() -> None:
            await backend.call_ended()
            await backend.close()

        ctx.add_shutdown_callback(on_shutdown)

    await session.start(agent=SupportAgent(ctx.room, backend), room=ctx.room)

    # Start counting before the greeting, so the limit matches the timer on the customer's screen.
    limit = call.get("max_call_seconds")
    if isinstance(limit, int) and limit > 0:
        timer = asyncio.create_task(end_at_time_limit(ctx, session, limit))

        async def stop_timer() -> None:
            timer.cancel()

        ctx.add_shutdown_callback(stop_timer)

    await session.say(GREETING)


if __name__ == "__main__":
    cli.run_app(server)
