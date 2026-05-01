"""
Sender model — aggregated view of a unique sender email address.

Each row represents one sender (e.g., "noreply@github.com") for one user.
Denormalized counts (unread_count, total_count, max_importance_score) are
stored directly on this table for fast list page queries. These are refreshed
after sync and after bulk actions.

Why denormalize?
  Without denormalization, loading the sender list would require a COUNT(*)
  subquery per sender — slow with hundreds of senders. By keeping the counts
  here, the sender list is a simple SELECT with ORDER BY.
"""

import uuid

from sqlalchemy import (
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.db.base import Base, TimestampMixin


class Sender(Base, TimestampMixin):
    __tablename__ = "senders"

    # --- Primary Key ---
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    # --- Foreign Key: which user owns this sender record ---
    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )

    # --- Sender Identity ---
    # email_address: normalized to lowercase (e.g., "noreply@github.com")
    email_address = Column(String(320), nullable=False)
    # display_name: most frequent name seen in From headers (e.g., "GitHub")
    display_name = Column(String(255), nullable=True)

    # --- Denormalized Stats (refreshed after sync / bulk actions) ---
    # How many unread emails from this sender
    unread_count = Column(Integer, nullable=False, default=0)
    # Total emails from this sender (non-deleted)
    total_count = Column(Integer, nullable=False, default=0)
    # Highest importance_score among this sender's emails
    max_importance_score = Column(Float, nullable=False, default=0.0)
    # When the most recent email from this sender arrived
    last_email_at = Column(DateTime(timezone=True), nullable=True)

    # --- User Feedback ---
    # importance_bias: user-adjusted importance offset, range [-0.3, +0.3]
    # Each ↑/↓ click changes by ±0.05. Applied on top of base importance_score.
    importance_bias = Column(Float, nullable=False, default=0.0)

    # --- Relationships ---
    user = relationship("User", back_populates="senders")
    emails = relationship(
        "EmailMessage", back_populates="sender", cascade="all, delete-orphan"
    )

    # --- Constraints ---
    __table_args__ = (
        # Each sender email address is unique per user
        UniqueConstraint("user_id", "email_address", name="uq_sender_user_email"),
    )
