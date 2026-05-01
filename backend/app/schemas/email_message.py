"""
Pydantic schemas for Email-related API responses.
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, computed_field

from app.config import settings


class EmailListItem(BaseModel):
    """One email in the sender detail page or important emails list."""

    id: UUID
    sender_id: UUID
    gmail_message_id: str
    thread_id: str | None  # used to build Gmail open link
    subject: str | None
    snippet: str | None
    is_read: bool
    label_ids: list[str] = []
    importance_score: float | None
    received_at: datetime
    has_list_unsubscribe: bool

    @computed_field
    @property
    def has_priority(self) -> bool:
        """True if this specific email has a high importance score."""
        return (self.importance_score or 0) >= settings.importance_threshold

    @computed_field
    @property
    def is_starred(self) -> bool:
        """True if the email has the Gmail STARRED label."""
        return "STARRED" in self.label_ids

    model_config = {"from_attributes": True}


class EmailActionResponse(BaseModel):
    """Response for per-email action endpoints."""
    success: bool = True
    undo_token: str | None = None
    undo_expires_at: datetime | None = None


class EmailListResponse(BaseModel):
    """Paginated list of emails."""

    items: list[EmailListItem]
    total: int
    page: int
    page_size: int
    total_pages: int


class SenderWithEmailsResponse(BaseModel):
    """Response for GET /senders/{id}/emails — sender info + their emails."""

    sender: "SenderListItem"
    emails: EmailListResponse


# Resolve the forward reference to SenderListItem
from app.schemas.sender import SenderListItem  # noqa: E402

SenderWithEmailsResponse.model_rebuild()
