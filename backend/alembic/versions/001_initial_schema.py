"""Initial schema — users, senders, email_messages tables.

Revision ID: 001
Revises: None
Create Date: 2025-01-01 00:00:00.000000

This migration creates the three core tables for Inbox Pilot:
1. users       — authenticated Gmail accounts
2. senders     — aggregated sender identities (one per unique email per user)
3. email_messages — email metadata (subject, snippet, labels, importance score)
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSONB

# Alembic revision identifiers
revision: str = "001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ===========================================
    # Table: users
    # ===========================================
    op.create_table(
        "users",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("email", sa.String(320), unique=True, nullable=False),
        sa.Column("google_id", sa.String(255), unique=True, nullable=False),
        sa.Column("display_name", sa.String(255), nullable=True),
        sa.Column("access_token", sa.String, nullable=False),
        sa.Column("refresh_token", sa.String, nullable=False),
        sa.Column("token_expiry", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    # Index for lookups by email and google_id
    op.create_index("ix_users_email", "users", ["email"])
    op.create_index("ix_users_google_id", "users", ["google_id"])

    # ===========================================
    # Table: senders
    # ===========================================
    op.create_table(
        "senders",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("email_address", sa.String(320), nullable=False),
        sa.Column("display_name", sa.String(255), nullable=True),
        sa.Column("unread_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("total_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column(
            "max_importance_score", sa.Float, nullable=False, server_default="0.0"
        ),
        sa.Column("last_email_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    # Each sender email is unique per user
    op.create_unique_constraint(
        "uq_sender_user_email", "senders", ["user_id", "email_address"]
    )

    # ===========================================
    # Table: email_messages
    # ===========================================
    op.create_table(
        "email_messages",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "sender_id",
            UUID(as_uuid=True),
            sa.ForeignKey("senders.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("gmail_message_id", sa.String(64), nullable=False),
        sa.Column("thread_id", sa.String(64), nullable=True),
        sa.Column("subject", sa.String(998), nullable=True),
        sa.Column("snippet", sa.Text, nullable=True),
        sa.Column("sender_raw", sa.String(512), nullable=False),
        sa.Column("is_read", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("is_deleted", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("label_ids", JSONB, nullable=True),
        sa.Column(
            "has_list_unsubscribe", sa.Boolean, nullable=False, server_default="false"
        ),
        sa.Column("list_unsubscribe_url", sa.Text, nullable=True),
        sa.Column("importance_score", sa.Float, nullable=True),
        sa.Column("importance_signals", JSONB, nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    # Each Gmail message ID is unique per user
    op.create_unique_constraint(
        "uq_email_user_gmail_id", "email_messages", ["user_id", "gmail_message_id"]
    )
    # Speed up sender detail page queries
    op.create_index("ix_email_sender_id", "email_messages", ["sender_id"])


def downgrade() -> None:
    """Drop all tables in reverse order (respecting foreign keys)."""
    op.drop_table("email_messages")
    op.drop_table("senders")
    op.drop_table("users")
