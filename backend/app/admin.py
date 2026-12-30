"""Manage the PDFs the agent answers from, and review large refunds. Used by the /admin page.

Protected by ADMIN_API_KEY, a separate key from the agent's, sent as a Bearer header. With no
key set, every request is refused, so a fresh install has no open admin API.
"""

import secrets
import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, UploadFile, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.config import settings
from app.database import SessionDep
from app.knowledge.ingest import MAX_BYTES, IngestError, ingest
from app.models import (
    Document,
    DocumentChunk,
    DocumentSource,
    Order,
    OrderRequest,
    PaymentMethod,
    Refund,
    RefundStatus,
    RequestKind,
)

router = APIRouter(prefix="/admin", tags=["admin"])


# Declared as a security scheme so the Swagger page at /docs has an Authorize button for it.
admin_key = HTTPBearer(
    scheme_name="Admin key",
    description="The ADMIN_API_KEY value. Paste the key only: Swagger adds the Bearer prefix.",
    auto_error=False,
)


def require_admin(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(admin_key)],
) -> None:
    if not settings.admin_api_key:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "The admin API is turned off")
    if credentials is None or not secrets.compare_digest(
        credentials.credentials.encode(), settings.admin_api_key.encode()
    ):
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


class RefundOut(BaseModel):
    id: uuid.UUID
    order_number: str
    customer_name: str
    items: list[str]
    kind: RequestKind
    reason: str | None
    customer_reply: str | None
    amount_paise: int
    method: PaymentMethod
    status: RefundStatus
    created_at: datetime


async def refund_out(session: SessionDep, refund: Refund) -> RefundOut:
    request = await session.get(OrderRequest, refund.request_id)
    order = await session.scalar(
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.customer))
        .where(Order.id == refund.order_id)
    )
    assert request is not None and order is not None  # foreign keys
    return RefundOut(
        id=refund.id,
        order_number=order.order_number,
        customer_name=order.customer.name,
        items=[item.product_name for item in order.items],
        kind=request.kind,
        reason=request.reason,
        customer_reply=request.customer_reply,
        amount_paise=refund.amount_paise,
        method=refund.method,
        status=refund.status,
        created_at=refund.created_at,
    )


@router.get("/refunds", dependencies=[Depends(require_admin)])
async def list_refunds(
    session: SessionDep, refund_status: RefundStatus = RefundStatus.AWAITING_REVIEW
) -> list[RefundOut]:
    """Refunds in one state, oldest first: by default the ones waiting for a person."""
    refunds = await session.scalars(
        select(Refund).where(Refund.status == refund_status).order_by(Refund.created_at)
    )
    return [await refund_out(session, refund) for refund in refunds]


async def review(session: SessionDep, refund_id: uuid.UUID, decision: RefundStatus) -> RefundOut:
    refund = await session.scalar(select(Refund).where(Refund.id == refund_id).with_for_update())
    if refund is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such refund")
    if refund.status is not RefundStatus.AWAITING_REVIEW:
        raise HTTPException(status.HTTP_409_CONFLICT, "That refund has already been reviewed")
    refund.status, refund.reviewed_at = decision, datetime.now(UTC)
    await session.commit()
    return await refund_out(session, refund)


@router.post("/refunds/{refund_id}/approve", dependencies=[Depends(require_admin)])
async def approve_refund(refund_id: uuid.UUID, session: SessionDep) -> RefundOut:
    """Approve a refund that was waiting for a person, so it is paid out."""
    return await review(session, refund_id, RefundStatus.APPROVED)


@router.post("/refunds/{refund_id}/reject", dependencies=[Depends(require_admin)])
async def reject_refund(refund_id: uuid.UUID, session: SessionDep) -> RefundOut:
    """Reject a refund that was waiting for a person. No money is paid out."""
    return await review(session, refund_id, RefundStatus.REJECTED)
