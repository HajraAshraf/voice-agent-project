"""Manage the PDFs the agent answers from. Used by the /admin page.

Protected by ADMIN_API_KEY, a separate key from the agent's, sent as a Bearer header. With no
key set, every request is refused, so a fresh install has no open admin API.
"""

import secrets
import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, UploadFile, status
from pydantic import BaseModel
from sqlalchemy import func, select

from app.config import settings
from app.database import SessionDep
from app.knowledge.ingest import MAX_BYTES, IngestError, ingest
from app.models import Document, DocumentChunk, DocumentSource

router = APIRouter(prefix="/admin", tags=["admin"])


def require_admin(authorization: Annotated[str | None, Header()] = None) -> None:
    if not settings.admin_api_key:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "The admin API is turned off")
    expected = f"Bearer {settings.admin_api_key}".encode()
    if authorization is None or not secrets.compare_digest(authorization.encode(), expected):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Admin key missing or wrong")


class DocumentOut(BaseModel):
    id: uuid.UUID
    title: str
    filename: str
    pages: int
    passages: int
    source: DocumentSource
    created_at: datetime


async def describe(session: SessionDep, document: Document) -> DocumentOut:
    passages = await session.scalar(
        select(func.count()).where(DocumentChunk.document_id == document.id)
    )
    return DocumentOut(
        id=document.id,
        title=document.title,
        filename=document.filename,
        pages=document.pages,
        passages=passages or 0,
        source=document.source,
        created_at=document.created_at,
    )


@router.get("/documents", dependencies=[Depends(require_admin)])
async def list_documents(session: SessionDep) -> list[DocumentOut]:
    """Every document the agent can answer from: the samples first, then uploads, newest first."""
    rows = await session.execute(
        select(Document, func.count(DocumentChunk.id))
        .outerjoin(DocumentChunk)
        .group_by(Document.id)
        .order_by(Document.source, Document.created_at.desc(), Document.title)
    )
    return [
        DocumentOut(
            id=document.id,
            title=document.title,
            filename=document.filename,
            pages=document.pages,
            passages=passages,
            source=document.source,
            created_at=document.created_at,
        )
        for document, passages in rows
    ]


@router.post(
    "/documents", dependencies=[Depends(require_admin)], status_code=status.HTTP_201_CREATED
)
async def upload_document(file: UploadFile, session: SessionDep) -> DocumentOut:
    """Add a PDF. The agent can answer from it on the next question, no restart needed.
    The same file twice is stored once."""
    # Read one byte past the limit, so an oversized file is refused without reading it all.
    data = await file.read(MAX_BYTES + 1)
    try:
        document, _ = await ingest(
            session, data, file.filename or "document.pdf", DocumentSource.UPLOAD
        )
    except IngestError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from error
    await session.commit()
    return await describe(session, document)


@router.delete(
    "/documents/{document_id}",
    dependencies=[Depends(require_admin)],
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_document(document_id: uuid.UUID, session: SessionDep) -> None:
    """Remove an uploaded document and its passages. The sample policies can't be removed,
    so the demo always has something to answer from."""
    document = await session.get(Document, document_id)
    if document is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such document")
    if document.source == DocumentSource.SAMPLE:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "The sample policies can't be removed")
    await session.delete(document)
    await session.commit()
