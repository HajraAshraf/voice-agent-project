"""Login with email and password, kept in a cookie that page scripts can't read."""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime
from typing import Annotated

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.orm import joinedload

from app.config import settings
from app.database import SessionDep
from app.models import Customer, LoginSession

COOKIE_NAME = "session"

_hasher = PasswordHasher()
# Checked against when the email is unknown, so a wrong email takes as long as a
# wrong password and response times don't reveal which emails have accounts.
_UNUSED_HASH = _hasher.hash(secrets.token_urlsafe(16))

router = APIRouter(prefix="/auth", tags=["login"])


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def password_matches(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class LoginRequest(BaseModel):
    email: str
    password: str


class CustomerOut(BaseModel):
    id: uuid.UUID
    name: str
    email: str


async def current_customer(
    session: SessionDep,
    token: Annotated[str | None, Cookie(alias=COOKIE_NAME)] = None,
) -> Customer:
    """The logged-in customer, or 401. Every page that shows customer data depends on this."""
    if token:
        login = await session.scalar(
            select(LoginSession)
            .options(joinedload(LoginSession.customer))
            .where(
                LoginSession.token_hash == _hash_token(token),
                LoginSession.expires_at > datetime.now(UTC),
            )
        )
        if login is not None:
            return login.customer
    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Please log in")


CurrentCustomer = Annotated[Customer, Depends(current_customer)]


@router.post("/login")
async def login(
    body: LoginRequest,
    response: Response,
    session: SessionDep,
) -> CustomerOut:
    """Sign in with email and password. Sets an HttpOnly `session` cookie, which the browser
    (and this Swagger page) sends with every later request."""
    customer = await session.scalar(
        select(Customer).where(Customer.email == body.email.strip().lower())
    )
    if not password_matches(customer.password_hash if customer else _UNUSED_HASH, body.password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong email or password")

    token = secrets.token_urlsafe(32)
    session.add(
        LoginSession(
            token_hash=_hash_token(token),
            customer_id=customer.id,
            expires_at=datetime.now(UTC) + settings.session_lifetime,
        )
    )
    await session.commit()
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=int(settings.session_lifetime.total_seconds()),
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
    )
    return CustomerOut(id=customer.id, name=customer.name, email=customer.email)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    response: Response,
    session: SessionDep,
    token: Annotated[str | None, Cookie(alias=COOKIE_NAME)] = None,
) -> None:
    """Sign out: ends the login session and clears the cookie."""
    if token:
        await session.execute(
            delete(LoginSession).where(LoginSession.token_hash == _hash_token(token))
        )
        await session.commit()
    response.delete_cookie(
        COOKIE_NAME, httponly=True, secure=settings.cookie_secure, samesite="lax"
    )


@router.get("/me")
async def me(customer: CurrentCustomer) -> CustomerOut:
    """The signed-in customer, or 401 if the session cookie is missing or expired."""
    return CustomerOut(id=customer.id, name=customer.name, email=customer.email)
