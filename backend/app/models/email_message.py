"""
EmailMessage model — stores Gmail email metadata (NOT the full body).

Privacy design:
  We only store metadata + snippet (the short preview text Gmail provides).
  Full email body analysis is out of scope for the MVP. This keeps the
  privacy surface small and avoids needing additional Gmail API scopes.

Each row represents one email message in Gmail, linked to a User and a Sender.
"""

import uuid

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    Index,
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship

from app.db.base import Base, TimestampMixin


class EmailMessage(Base, TimestampMixin):
    __tablename__ = "email_messages"

    # --- Primary Key ---
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    # --- Foreign Keys ---
    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    sender_id = Column(
        UUID(as_uuid=True),
        ForeignKey("senders.id", ondelete="CASCADE"),
        nullable=False,
    )

    # --- Gmail Identifiers ---
    # gmail_message_id: Gmail's unique message ID (used for API calls)
    gmail_message_id = Column(String(64), nullable=False)
    # thread_id: Gmail's thread grouping (not used in MVP but stored for future)
    thread_id = Column(String(64), nullable=True)

    # --- Email Content (metadata only) ---
    subject = Column(String(998), nullable=True)  # RFC 2822 max subject length
    snippet = Column(Text, nullable=True)          # Gmail's short preview text
    # sender_raw: the original "From" header value, e.g. "John Doe <john@example.com>"
    # Kept for display name frequency resolution
    sender_raw = Column(String(512), nullable=False)

    # --- State ---
    is_read = Column(Boolean, nullable=False, default=False)
    # Soft delete: when user does "delete all", we mark is_deleted=True
    # and also trash the message in Gmail
    is_deleted = Column(Boolean, nullable=False, default=False)

    # --- Gmail Labels ---
    # Stored as JSON array, e.g.: ["INBOX", "IMPORTANT", "CATEGORY_SOCIAL"]
    label_ids = Column(JSONB, nullable=True)

    # --- Unsubscribe Detection ---
    # has_list_unsubscribe: True if the email had a List-Unsubscribe header
    has_list_unsubscribe = Column(Boolean, nullable=False, default=False)
    # list_unsubscribe_url: the extracted HTTP URL (if any) from the header
    list_unsubscribe_url = Column(Text, nullable=True)

    # --- Importance Scoring ---
    # importance_score: 0.0 (low) to 1.0 (high), set by the scorer
    importance_score = Column(Float, nullable=True)
    # importance_signals: JSON with scoring details, e.g.:
    # {"signals": ["keyword:urgent", "label:IMPORTANT"], "reason": "Contains urgency keywords"}
    importance_signals = Column(JSONB, nullable=True)

    # --- Timestamp ---
    # received_at: when Gmail received the email (from internalDate)
    received_at = Column(DateTime(timezone=True), nullable=False)

    # --- Relationships ---
    user = relationship("User", back_populates="emails")
    sender = relationship("Sender", back_populates="emails")

    # --- Constraints & Indexes ---
    __table_args__ = (
        # Each Gmail message ID is unique per user
        UniqueConstraint("user_id", "gmail_message_id", name="uq_email_user_gmail_id"),
        # Speed up sender detail page queries (lookup by sender_id)
        Index("ix_email_sender_id", "sender_id"),
    )
