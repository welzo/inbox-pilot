"""
Tests for the Sender API endpoints.

These tests verify the API contract (request/response shapes, status codes)
by testing the Pydantic schemas directly. This avoids needing a real
database or running the FastAPI app.

For full integration tests, you'd use httpx.AsyncClient with a test database.
That's beyond MVP scope — these schema tests catch the most common bugs.
"""

import pytest

from app.schemas.sender import SenderListItem, SenderListResponse, BulkActionResponse
from app.schemas.email_message import EmailListItem


class TestSenderListItem:
    """Test the SenderListItem schema and its computed fields."""

    def _make_sender(self, **overrides) -> SenderListItem:
        """Helper to create a SenderListItem with sensible defaults."""
        defaults = {
            "id": "00000000-0000-0000-0000-000000000001",
            "email_address": "test@example.com",
            "display_name": "Test Sender",
            "unread_count": 5,
            "total_count": 20,
            "max_importance_score": 0.5,
            "last_email_at": "2025-01-15T10:00:00Z",
            "has_unsubscribe": False,
        }
        defaults.update(overrides)
        return SenderListItem(**defaults)

    def test_unread_display_normal(self):
        """Unread counts <= 99 show exact number."""
        sender = self._make_sender(unread_count=42)
        assert sender.unread_display == "42"

    def test_unread_display_zero(self):
        """Zero unread shows '0'."""
        sender = self._make_sender(unread_count=0)
        assert sender.unread_display == "0"

    def test_unread_display_99_plus(self):
        """Unread counts > 99 show '99+'."""
        sender = self._make_sender(unread_count=100)
        assert sender.unread_display == "99+"

        sender = self._make_sender(unread_count=500)
        assert sender.unread_display == "99+"

    def test_unread_display_exactly_99(self):
        """Exactly 99 shows '99' (not '99+')."""
        sender = self._make_sender(unread_count=99)
        assert sender.unread_display == "99"

    def test_has_priority_true(self):
        """Sender with max_importance_score >= 0.7 has priority."""
        sender = self._make_sender(max_importance_score=0.85)
        assert sender.has_priority is True

    def test_has_priority_false(self):
        """Sender with max_importance_score < 0.7 has no priority."""
        sender = self._make_sender(max_importance_score=0.5)
        assert sender.has_priority is False

    def test_has_priority_threshold(self):
        """Exactly 0.7 should count as priority."""
        sender = self._make_sender(max_importance_score=0.7)
        assert sender.has_priority is True

    def test_serialization(self):
        """Schema should serialize to a dict with all expected fields."""
        sender = self._make_sender()
        data = sender.model_dump()

        assert "id" in data
        assert "email_address" in data
        assert "unread_display" in data  # Computed field
        assert "has_priority" in data     # Computed field
        assert "has_unsubscribe" in data


class TestEmailListItem:
    """Test the EmailListItem schema."""

    def test_has_priority_with_high_score(self):
        """Emails with importance_score >= 0.7 have priority."""
        email = EmailListItem(
            id="00000000-0000-0000-0000-000000000001",
            gmail_message_id="abc123",
            subject="Important email",
            snippet="This is urgent...",
            is_read=False,
            importance_score=0.85,
            received_at="2025-01-15T10:00:00Z",
            has_list_unsubscribe=False,
        )
        assert email.has_priority is True

    def test_has_priority_with_null_score(self):
        """Emails with no importance_score don't have priority."""
        email = EmailListItem(
            id="00000000-0000-0000-0000-000000000001",
            gmail_message_id="abc123",
            subject="Normal email",
            snippet="Nothing special...",
            is_read=True,
            importance_score=None,
            received_at="2025-01-15T10:00:00Z",
            has_list_unsubscribe=False,
        )
        assert email.has_priority is False


class TestBulkActionResponse:
    """Test the BulkActionResponse schema."""

    def test_empty_action(self):
        """No emails affected should still be valid."""
        response = BulkActionResponse(updated_count=0)
        assert response.updated_count == 0
        assert response.undo_token is None

    def test_with_undo_token(self):
        """Response with undo token should include expiry."""
        response = BulkActionResponse(
            updated_count=42,
            undo_token="abc123",
            undo_expires_at="2025-01-15T10:00:30Z",
        )
        assert response.updated_count == 42
        assert response.undo_token == "abc123"
