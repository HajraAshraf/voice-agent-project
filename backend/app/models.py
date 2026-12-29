"""Database tables. Money is stored in paise (1 rupee = 100 paise) so sums stay exact."""

import enum
import uuid
from datetime import date, datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    Computed,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


def text_enum(cls: type[enum.Enum]) -> Enum:
    """Store an enum as plain text with a CHECK constraint, which is easy to extend later."""
    return Enum(
        cls,
        native_enum=False,
        create_constraint=True,
        length=20,
        values_callable=lambda members: [m.value for m in members],
    )


class OrderStatus(enum.StrEnum):
    PLACED = "placed"
    SHIPPED = "shipped"
    OUT_FOR_DELIVERY = "out_for_delivery"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"
    RETURN_REQUESTED = "return_requested"


class PaymentMethod(enum.StrEnum):
    CARD = "card"
    UPI = "upi"
    COD = "cod"  # cash on delivery: nothing to refund until it's paid
    WALLET = "wallet"  # Meridian Wallet, refunded instantly


class ItemCategory(enum.StrEnum):
    """Decides how long an item can be returned for. See app/order_rules.py."""

    ELECTRONICS = "electronics"
    LARGE_APPLIANCE = "large_appliance"
    GENERAL = "general"
    NON_RETURNABLE = "non_returnable"


class RequestKind(enum.StrEnum):
    CANCEL = "cancel"
    RETURN = "return"


class RequestStatus(enum.StrEnum):
    PENDING = "pending"  # read back to the customer, waiting for their yes
    CONFIRMED = "confirmed"
    DECLINED = "declined"
    EXPIRED = "expired"


class RefundStatus(enum.StrEnum):
    SCHEDULED = "scheduled"  # on its way to the customer
    AWAITING_REVIEW = "awaiting_review"  # over the limit: a person has to approve it
    APPROVED = "approved"
    REJECTED = "rejected"


class Customer(Base):
    __tablename__ = "customers"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(255), unique=True)  # always stored lower-case
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    orders: Mapped[list["Order"]] = relationship(back_populates="customer")


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # Six digits that are easy to read out on a call.
    order_number: Mapped[str] = mapped_column(String(6), unique=True)
    customer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("customers.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[OrderStatus] = mapped_column(text_enum(OrderStatus))
    total_paise: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    placed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    shipped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expected_delivery: Mapped[date | None] = mapped_column(Date)
    courier: Mapped[str | None] = mapped_column(String(50))
    tracking_number: Mapped[str | None] = mapped_column(String(50))
    payment_method: Mapped[PaymentMethod] = mapped_column(text_enum(PaymentMethod))

    customer: Mapped[Customer] = relationship(back_populates="orders")
    items: Mapped[list["OrderItem"]] = relationship(
        back_populates="order", cascade="all, delete-orphan", order_by="OrderItem.position"
    )
    refunds: Mapped[list["Refund"]] = relationship(
        back_populates="order", passive_deletes=True, order_by="Refund.created_at"
    )


class OrderItem(Base):
    __tablename__ = "order_items"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(Integer)
    product_name: Mapped[str] = mapped_column(String(200))
    quantity: Mapped[int] = mapped_column(Integer)
    unit_price_paise: Mapped[int] = mapped_column(Integer)
    category: Mapped[ItemCategory] = mapped_column(text_enum(ItemCategory))

    order: Mapped[Order] = relationship(back_populates="items")


class LoginSession(Base):
    """A logged-in browser. Only a hash of the cookie is stored, so a leaked table can't log anyone in."""

    __tablename__ = "login_sessions"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    customer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("customers.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    customer: Mapped[Customer] = relationship()


class Call(Base):
    """One voice call. Each gets its own LiveKit room, because LiveKit only sends the agent
    when a room is first created."""

    __tablename__ = "calls"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    customer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("customers.id", ondelete="CASCADE"), index=True
    )
    room_name: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # A two-sentence note the agent writes when the call ends, read back at the start of the
    # customer's next calls. The customer can clear it from the home page.
    summary: Mapped[str | None] = mapped_column(Text)


class ToolCall(Base):
    """One action the agent took during a call, such as looking up an order. Every tool the
    agent can use goes through the backend, which writes one of these for each use, whether
    it worked or not."""

    __tablename__ = "tool_calls"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    call_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("calls.id", ondelete="CASCADE"), index=True
    )
    tool: Mapped[str] = mapped_column(String(50))
    arguments: Mapped[dict] = mapped_column(JSONB)
    succeeded: Mapped[bool] = mapped_column(Boolean)
    # What the agent was told: the data when it worked, the reason when it didn't.
    result: Mapped[dict | None] = mapped_column(JSONB)
    error: Mapped[str | None] = mapped_column(Text)
    # A short line for people, such as "Order 451792: shipped".
    summary: Mapped[str] = mapped_column(String(200))
    duration_ms: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DocumentSource(enum.StrEnum):
    SAMPLE = "sample"  # one of the store policies that ship with the project
    UPLOAD = "upload"  # added on the admin page


class Document(Base):
    """A PDF the agent can answer questions from, such as the returns policy."""

    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(200))
    filename: Mapped[str] = mapped_column(String(255))
    # The same file loaded twice is stored once.
    sha256: Mapped[str] = mapped_column(String(64), unique=True)
    pages: Mapped[int] = mapped_column(Integer)
    source: Mapped[DocumentSource] = mapped_column(text_enum(DocumentSource))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    chunks: Mapped[list["DocumentChunk"]] = relationship(
        back_populates="document", cascade="all, delete-orphan", passive_deletes=True
    )


class DocumentChunk(Base):
    """A passage of about 60 words from one page of a document, with two search indexes:
    a vector for meaning and a full-text index for exact words like "warranty"."""

    __tablename__ = "document_chunks"
    __table_args__ = (
        Index(
            "ix_document_chunks_embedding",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
        Index("ix_document_chunks_search", "search", postgresql_using="gin"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(Integer)
    page: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float]] = mapped_column(Vector(384))
    search: Mapped[str] = mapped_column(
        TSVECTOR, Computed("to_tsvector('english', text)", persisted=True)
    )

    document: Mapped[Document] = relationship(back_populates="chunks")


class OrderRequest(Base):
    """A change the agent asked for, such as cancelling an order, that waits for the
    customer's spoken yes. The backend fills in every detail, including the refund, so the
    language model can only point at an order, never set an amount."""

    __tablename__ = "order_requests"
    __table_args__ = (
        # One request at a time per order, so two can't race each other.
        Index(
            "ix_order_requests_one_pending",
            "order_id",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    call_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("calls.id", ondelete="CASCADE"), index=True
    )
    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[RequestKind] = mapped_column(text_enum(RequestKind))
    reason: Mapped[str | None] = mapped_column(String(200))
    refund_paise: Mapped[int] = mapped_column(Integer)
    status: Mapped[RequestStatus] = mapped_column(text_enum(RequestStatus))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The customer's own words that confirmed it, as the speech-to-text heard them.
    customer_reply: Mapped[str | None] = mapped_column(String(300))

    order: Mapped[Order] = relationship()


class Refund(Base):
    """Money owed back to a customer. At most one per confirmed request, so confirming
    the same request twice can't pay twice."""

    __tablename__ = "refunds"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), index=True
    )
    request_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("order_requests.id", ondelete="CASCADE"), unique=True
    )
    amount_paise: Mapped[int] = mapped_column(Integer)
    method: Mapped[PaymentMethod] = mapped_column(text_enum(PaymentMethod))
    status: Mapped[RefundStatus] = mapped_column(text_enum(RefundStatus))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    order: Mapped[Order] = relationship(back_populates="refunds")
