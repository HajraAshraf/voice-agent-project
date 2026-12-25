from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from app import agent_tools, auth, calls, orders
from app.database import get_session

app = FastAPI(title="Voice support agent API")
app.include_router(auth.router)
app.include_router(orders.router)
app.include_router(calls.router)
app.include_router(agent_tools.router)


@app.get("/health")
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
