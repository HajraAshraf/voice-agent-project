import json
import logging
from pathlib import Path

from dotenv import load_dotenv
from livekit.agents import (
    Agent,
    AgentServer,
    AgentSession,
    JobContext,
    TurnHandlingOptions,
    cli,
    inference,
)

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
- Say numbers, dates and prices the way a person would say them.

What you can and can't do:
- You're an early version that can only chat. You can't see or change orders, deliveries, refunds \
or accounts, and you don't know the store's products or policies.
- When a customer asks for any of these, say plainly that you can't help with that on this call yet.
- When a customer asks for a person, say that you're an AI assistant and can't transfer them yet.
- Never make up order details, dates or policies.
- Never offer to look something up, put the customer on hold, transfer them or call them back.
"""


def call_details(metadata: str) -> dict[str, str]:
    """The IDs the backend put in the call pass. Calls started from LiveKit's own test
    console have none, so this returns an empty dict for those."""
    try:
        details = json.loads(metadata) if metadata else {}
    except json.JSONDecodeError:
        logger.warning("ignoring call metadata that isn't JSON")
        return {}
    return details if isinstance(details, dict) else {}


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
    await session.start(agent=Agent(instructions=INSTRUCTIONS), room=ctx.room)
    await session.say(GREETING)


if __name__ == "__main__":
    cli.run_app(server)
