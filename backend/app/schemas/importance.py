"""
Pydantic schemas for the importance scoring API.

These schemas define the request/response format for the scoring endpoint.
They mirror the ScoringInput/ScoringResult dataclasses from the scorer
interface, but as Pydantic models for API serialization.
"""

from pydantic import BaseModel


class ImportanceRequest(BaseModel):
    """Request body for POST /importance/score (testing endpoint)."""

    sender_email: str
    subject: str | None = None
    snippet: str | None = None
    label_ids: list[str] = []
    is_read: bool = False


class ImportanceResponse(BaseModel):
    """Response from the importance scorer."""

    importance_score: float  # 0.0 to 1.0
    signals: list[str]       # e.g. ["keyword:urgent", "label:IMPORTANT"]
    reason: str              # Human-readable explanation
