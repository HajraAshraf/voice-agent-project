"""order actions: payment methods, item categories, change requests and refunds

Revision ID: 0005
Revises: 0004
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | Sequence[str] | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_STATUSES = ("placed", "shipped", "out_for_delivery", "delivered", "cancelled")
NEW_STATUSES = (*OLD_STATUSES, "return_requested")
PAYMENT_METHODS = ("card", "upi", "cod", "wallet")


def text_enum(name: str, *values: str) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=20)


def status_check(values: Sequence[str]) -> str:
    return "status IN (" + ", ".join(f"'{value}'" for value in values) + ")"


def upgrade() -> None:
    op.drop_constraint("orderstatus", "orders", type_="check")
    op.create_check_constraint("orderstatus", "orders", status_check(NEW_STATUSES))

    # Existing orders get a default so the column can be NOT NULL; the seed sets real values.
    op.add_column(
        "orders",
        sa.Column(
            "payment_method",
            text_enum("paymentmethod", *PAYMENT_METHODS),
            server_default="card",
            nullable=False,
        ),
    )
    op.alter_column("orders", "payment_method", server_default=None)
    op.add_column(
        "order_items",
        sa.Column(
            "category",
            text_enum(
                "itemcategory", "electronics", "large_appliance", "general", "non_returnable"
            ),
            server_default="general",
            nullable=False,
        ),
    )
    op.alter_column("order_items", "category", server_default=None)

    op.create_table(
        "order_requests",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("call_id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("kind", text_enum("requestkind", "cancel", "return"), nullable=False),
        sa.Column("reason", sa.String(length=200), nullable=True),
        sa.Column("refund_paise", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            text_enum("requeststatus", "pending", "confirmed", "declined", "expired"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("customer_reply", sa.String(length=300), nullable=True),
        sa.ForeignKeyConstraint(["call_id"], ["calls.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_order_requests_call_id"), "order_requests", ["call_id"], unique=False)
    op.create_index(
        op.f("ix_order_requests_order_id"), "order_requests", ["order_id"], unique=False
    )
    op.create_index(
        "ix_order_requests_one_pending",
        "order_requests",
        ["order_id"],
        unique=True,
        postgresql_where=sa.text("status = 'pending'"),
    )

    op.create_table(
        "refunds",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("amount_paise", sa.Integer(), nullable=False),
        sa.Column("method", text_enum("paymentmethod", *PAYMENT_METHODS), nullable=False),
        sa.Column(
            "status",
            text_enum("refundstatus", "scheduled", "awaiting_review", "approved", "rejected"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["request_id"], ["order_requests.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("request_id"),
    )
    op.create_index(op.f("ix_refunds_order_id"), "refunds", ["order_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_refunds_order_id"), table_name="refunds")
    op.drop_table("refunds")
    op.drop_index("ix_order_requests_one_pending", table_name="order_requests")
    op.drop_index(op.f("ix_order_requests_order_id"), table_name="order_requests")
    op.drop_index(op.f("ix_order_requests_call_id"), table_name="order_requests")
    op.drop_table("order_requests")
    op.drop_column("order_items", "category")
    op.drop_column("orders", "payment_method")
    # Orders with a return in progress go back to delivered, which the old check allows.
    op.execute("UPDATE orders SET status = 'delivered' WHERE status = 'return_requested'")
    op.drop_constraint("orderstatus", "orders", type_="check")
    op.create_check_constraint("orderstatus", "orders", status_check(OLD_STATUSES))
