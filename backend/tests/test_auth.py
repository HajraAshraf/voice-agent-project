from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update

from app.database import SessionLocal
from app.models import Customer, LoginSession
from tests.helpers import log_in


async def test_right_password_logs_in(client, demo):
    response = await log_in(client, "priya@example.com")

    assert response.status_code == 200
    assert response.json()["name"] == "Priya Sharma"
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie

    me = await client.get("/auth/me")
    assert me.status_code == 200
    assert me.json()["email"] == "priya@example.com"


async def test_email_ignores_case_and_spaces(client, demo):
    response = await log_in(client, "  Priya@Example.COM ")

    assert response.status_code == 200


async def test_wrong_password_and_unknown_email_get_the_same_answer(client, demo):
    wrong_password = await log_in(client, "priya@example.com", "not-the-password")
    unknown_email = await log_in(client, "nobody@example.com")

    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json() == {"detail": "Wrong email or password"}
    assert "set-cookie" not in wrong_password.headers


async def test_pages_need_a_login(client, demo):
    assert (await client.get("/auth/me")).status_code == 401

    client.cookies.set("session", "made-up-token")
    assert (await client.get("/auth/me")).status_code == 401


async def test_logout_ends_the_session_for_good(client, demo):
    await log_in(client, "priya@example.com")
    token = client.cookies["session"]

    response = await client.post("/auth/logout")

    assert response.status_code == 204
    # Even a copy of the old cookie no longer works.
    client.cookies.set("session", token)
    assert (await client.get("/auth/me")).status_code == 401


async def test_expired_session_is_refused(client, demo):
    await log_in(client, "priya@example.com")
    async with SessionLocal() as session:
        await session.execute(
            update(LoginSession).values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )
        await session.commit()

    assert (await client.get("/auth/me")).status_code == 401


async def test_passwords_and_cookies_are_not_stored_as_text(client, demo):
    await log_in(client, "priya@example.com")
    token = client.cookies["session"]

    async with SessionLocal() as session:
        customer = await session.scalar(
            select(Customer).where(Customer.email == "priya@example.com")
        )
        stored = await session.scalar(select(LoginSession.token_hash))

    assert customer.password_hash.startswith("$argon2")
    assert stored != token and len(stored) == 64
