"""
Test configuration and shared fixtures.

These fixtures provide:
- A mock user for testing (no real Google account needed)
- A helper to create JWT session tokens for authenticated requests
"""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from jose import jwt

from app.config import settings


@pytest.fixture
def mock_user_data():
    """
    Returns a dict representing a test user.
    Use this when you need user data without a real database.
    """
    return {
        "id": uuid4(),
        "email": "test@gmail.com",
        "google_id": "google-123",
        "display_name": "Test User",
        "access_token": "fake-access-token",
        "refresh_token": "fake-refresh-token",
        "token_expiry": datetime.now(timezone.utc) + timedelta(hours=1),
    }


@pytest.fixture
def make_session_token():
    """
    Factory fixture that creates valid JWT session tokens for testing.

    Usage:
        token = make_session_token(user_id)
        response = client.get("/api/v1/auth/me", cookies={"session": token})
    """

    def _make_token(user_id) -> str:
        return jwt.encode(
            {
                "sub": str(user_id),
                "exp": datetime.now(timezone.utc) + timedelta(hours=1),
            },
            settings.secret_key,
            algorithm=settings.jwt_algorithm,
        )

    return _make_token
