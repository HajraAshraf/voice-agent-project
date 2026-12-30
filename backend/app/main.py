import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import RedirectResponse
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from app import admin, agent_tools, auth, calls, orders
from app.database import get_session
from app.knowledge.embeddings import model


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    # Load the embedding model in the background, so the first policy question of the day
    # doesn't wait for it. The server answers requests meanwhile.
    asyncio.get_running_loop().run_in_executor(None, model)
    yield


DESCRIPTION = """
The backend of the voice support agent: sign-in, orders, calls, the agent's tools, and the admin
API for policy PDFs and large refunds.

**How to try it here**

- *Customer endpoints* (orders, calls): run **POST /auth/login** with a demo account. The
  backend sets a `session` cookie and this page sends it with every later request.
- *Agent and admin endpoints*: click **Authorize** and paste `AGENT_API_KEY` or `ADMIN_API_KEY`.
"""

TAGS = [
    {"name": "login", "description": "Sign in and out. The session lives in an HttpOnly cookie."},
    {"name": "orders", "description": "The signed-in customer's orders."},
    {"name": "calls", "description": "Start voice calls and see what the agent did in them."},
    {
        "name": "agent",
        "description": "Used by the LiveKit agent during a call. Needs the agent key. Every tool "
        "call is logged.",
    },
    {
        "name": "admin",
        "description": "Policy PDFs and refunds waiting for review. Needs the admin key.",
    },
    {"name": "health", "description": "Is the API up, and can it reach the database?"},
]

app = FastAPI(
    title="Voice support agent API",
    description=DESCRIPTION,
    version="0.1.0",
    openapi_tags=TAGS,
    # Remember the keys typed into Authorize across page reloads.
    swagger_ui_parameters={"persistAuthorization": True},
    lifespan=lifespan,
)
app.include_router(auth.router)
app.include_router(orders.router)
app.include_router(calls.router)
app.include_router(agent_tools.router)
app.include_router(admin.router)


@app.get("/", include_in_schema=False)
async def root() -> RedirectResponse:
    """The bare API address opens the Swagger docs."""
    return RedirectResponse("/docs")


@app.get("/health", tags=["health"])
async def health(session: Annotated[AsyncSession, Depends(get_session)]) -> dict[str, str]:
    """Check that the API can reach the database and that pgvector is enabled."""
    try:
        pgvector_version = await session.scalar(
            text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
        )
    except OperationalError as error:
        raise HTTPException(503, "Database is not reachable") from error

    if pgvector_version is None:
        raise HTTPException(503, "pgvector is not enabled. Run: uv run alembic upgrade head")

    return {"status": "ok", "pgvector": pgvector_version}
