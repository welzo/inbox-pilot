"""
User model — stores Google account info and OAuth tokens.

Each row represents one authenticated user with a connected Gmail account.
The access_token and refresh_token are used to make Gmail API calls on
behalf of the user.

Security note: In a production app, tokens should be encrypted at rest
(e.g., using Fernet symmetric encryption). For this MVP, they're stored
as plain text.
"""

import uuid

from sqlalchemy import Boolean, Column, DateTime, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.db.base import Base, TimestampMixin


class User(Base, TimestampMixin):
    __tablename__ = "users"

    # --- Primary Key ---
    # UUID generated in Python (not by the database) for portability
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    # --- Google Account Info ---
    # email: the user's Gmail address (unique identifier for display)
    email = Column(String(320), unique=True, nullable=False, index=True)
    # google_id: Google's "sub" claim from the ID token (stable unique ID)
    google_id = Column(String(255), unique=True, nullable=False, index=True)
    # display_name: user's name from Google profile
    display_name = Column(String(255), nullable=True)

    # --- OAuth Tokens ---
    # access_token: short-lived token for API calls (~1 hour)
    access_token = Column(String, nullable=False)
    # refresh_token: long-lived token to get new access tokens
    refresh_token = Column(String, nullable=False)
    # token_expiry: when the access_token expires
    token_expiry = Column(DateTime(timezone=True), nullable=False)

    # --- Privacy consent ---
    # True once the user explicitly allows full email body access for scoring.
    # When False (default), sync only uses metadata + snippet.
    body_access_granted = Column(Boolean, nullable=False, default=False, server_default="false")

    # --- Sync state ---
    # last_synced_at: received_at of the newest email we have (updated after each sync)
    last_synced_at = Column(DateTime(timezone=True), nullable=True)
    # oldest_synced_at: received_at of the oldest email we have (updated after load_more)
    oldest_synced_at = Column(DateTime(timezone=True), nullable=True)

    # --- Relationships ---
    # One user has many senders and many emails.
    # cascade="all, delete-orphan" means deleting a user deletes their data.
    senders = relationship(
        "Sender", back_populates="user", cascade="all, delete-orphan"
    )
    emails = relationship(
        "EmailMessage", back_populates="user", cascade="all, delete-orphan"
    )
