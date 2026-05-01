"""
Pydantic schemas for Sender-related API requests and responses.

The SenderListItem uses Pydantic computed_field to derive display values
(unread_display and has_priority) from the raw data. This keeps the
computation logic in one place rather than spreading it across the API layer.
"""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, computed_field

from app.config import settings


class SenderListItem(BaseModel):
    """One sender in the sender list page."""

    id: UUID
    email_address: str
    display_name: str | None
    unread_count: int
    total_count: int
    max_importance_score: float
    last_email_at: datetime | None
    importance_bias: float = 0.0
    # Whether any email from this sender has a List-Unsubscribe header
    has_unsubscribe: bool = False

    @computed_field
    @property
    def unread_display(self) -> str:
        """
        Format unread count for display.
        Exact number up to 99, then "99+" to avoid visual overflow.
        """
        return "99+" if self.unread_count > 99 else str(self.unread_count)

    @computed_field
    @property
    def has_priority(self) -> bool:
        """True if this sender has any high-importance emails (bias-adjusted)."""
        return (self.max_importance_score + self.importance_bias) >= settings.importance_threshold

    model_config = {"from_attributes": True}


class BiasRequest(BaseModel):
    """Request body for POST /senders/{id}/bias."""
    direction: Literal["up", "down"]


class BiasResponse(BaseModel):
    """Response for POST /senders/{id}/bias."""
    importance_bias: float


class SenderListResponse(BaseModel):
    """Paginated response for GET /senders."""

    items: list[SenderListItem]
    total: int
    page: int
    page_size: int
    total_pages: int


class UnsubscribeInfoResponse(BaseModel):
    """Response for GET /senders/{id}/unsubscribe-info."""

    has_unsubscribe: bool
    unsubscribe_url: str | None = None
    # Where we found the unsubscribe info
    source: str | None = None  # "list_unsubscribe_header"


class BulkActionResponse(BaseModel):
    """Response for bulk actions (mark-all-read, delete-all)."""

    updated_count: int = 0
    deleted_count: int = 0
    undo_token: str | None = None
    undo_expires_at: datetime | None = None


class UndoResponse(BaseModel):
    """Response for POST /undo/{token}."""

    status: str  # "reverted" or "expired"
    affected_count: int = 0
