from datetime import UTC, datetime, timedelta

from sqlalchemy import update

from app.database import SessionLocal
from app.models import Call
from tests.helpers import log_in
from tests.test_agent_tools import AGENT, start_call


async def end_call(client, call_id: str, summary: str | None = None):
    body = {"summary": summary} if summary is not None else None
    return await client.post(f"/agent/calls/{call_id}/ended", json=body, headers=AGENT)


async def context(client, call_id: str) -> dict:
    response = await client.get(f"/agent/calls/{call_id}/context", headers=AGENT)
    assert response.status_code == 200
    return response.json()


async def started_days_ago(call_id: str, days: int) -> None:
    async with SessionLocal() as session:
        await session.execute(
            update(Call)
            .where(Call.id == call_id)
            .values(created_at=datetime.now(UTC) - timedelta(days=days))
        )
        await session.commit()


async def test_the_context_needs_the_agent_key(client, demo):
    call_id = await start_call(client, "priya@example.com")

    response = await client.get(f"/agent/calls/{call_id}/context")

    assert response.status_code == 401


async def test_ending_a_call_without_a_summary_still_works(client, demo):
    call_id = await start_call(client, "priya@example.com")

    assert (await end_call(client, call_id)).status_code == 204
    assert (await end_call(client, call_id)).status_code == 204


async def test_the_next_call_remembers_the_last_ones(client, demo):
    summaries = [f"Asked about order 45179{number}." for number in range(4)]
    for days_ago, summary in zip((4, 3, 2, 1), summaries, strict=True):
        call_id = await start_call(client, "priya@example.com")
        await end_call(client, call_id, "  " + summary + "  ")
        await started_days_ago(call_id, days_ago)
    too_old = await start_call(client, "priya@example.com")
    await end_call(client, too_old, "Asked about a refund.")
    await started_days_ago(too_old, 45)
    rahuls = await start_call(client, "rahul@example.com")
    await end_call(client, rahuls, "Rahul's call.")

    today = await start_call(client, "priya@example.com")
    known = await context(client, today)

    assert known["first_name"] == "Priya"
    # The three newest, newest first; older than 30 days and other customers' calls are left out.
    assert [call["summary"] for call in known["earlier_calls"]] == summaries[3:0:-1]


async def test_summaries_are_cut_to_500_characters(client, demo):
    call_id = await start_call(client, "priya@example.com")
    await end_call(client, call_id, "x" * 900)

    known = await context(client, await start_call(client, "priya@example.com"))

    assert len(known["earlier_calls"][0]["summary"]) == 500


async def test_customers_see_and_forget_their_own_calls(client, demo):
    priyas = await start_call(client, "priya@example.com")
    await end_call(client, priyas, "Asked where order 451792 is.")
    rahuls = await start_call(client, "rahul@example.com")
    await end_call(client, rahuls, "Asked about a refund.")

    await log_in(client, "priya@example.com")
    recent = (await client.get("/calls/recent")).json()
    assert [call["summary"] for call in recent] == ["Asked where order 451792 is."]

    assert (await client.delete("/calls/summaries")).status_code == 204
    assert (await client.get("/calls/recent")).json() == []
    await client.post("/auth/logout")

    # Rahul's memory is untouched, and Priya's next call starts with no memory.
    await log_in(client, "rahul@example.com")
    assert len((await client.get("/calls/recent")).json()) == 1
    await client.post("/auth/logout")
    assert (await context(client, await start_call(client, "priya@example.com")))[
        "earlier_calls"
    ] == []


async def test_recent_calls_need_a_login(client, demo):
    assert (await client.get("/calls/recent")).status_code == 401
    assert (await client.delete("/calls/summaries")).status_code == 401
