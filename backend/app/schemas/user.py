"""
Pydantic schemas for User-related API responses.
"""

from uuid import UUID

from pydantic import BaseModel


class UserResponse(BaseModel):
    """Returned by GET /auth/me — current authenticated user info."""

    id: UUID
    email: str
    display_name: str | None
    body_access_granted: bool = False

    model_config = {"from_attributes": True}
