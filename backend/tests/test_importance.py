"""
Tests for the Stub Importance Scorer.

These tests verify the heuristic scoring logic without any external
dependencies (no database, no API calls, no Redis).

The scorer is a pure function: input → output, so it's easy to test.
"""

import pytest

from app.services.importance.interface import ScoringInput, ScoringResult
from app.services.importance.stub_scorer import StubImportanceScorer


@pytest.fixture
def scorer():
    """Create a fresh scorer instance for each test."""
    return StubImportanceScorer()


# --- Test: Base score for a normal email ---
@pytest.mark.asyncio
async def test_normal_email_gets_base_score(scorer):
    """A regular read email with no special signals should score ~0.5."""
    result = await scorer.score(
        ScoringInput(
            sender_email="colleague@company.com",
            subject="Meeting notes",
            snippet="Here are the notes from today's meeting...",
            label_ids=["INBOX"],
            is_read=True,
        )
    )
    # Base score is 0.5, no modifiers apply
    assert 0.4 <= result.importance_score <= 0.6
    assert isinstance(result.signals, list)
    assert isinstance(result.reason, str)
    assert len(result.reason) > 0


# --- Test: High score for urgent email ---
@pytest.mark.asyncio
async def test_urgent_email_scores_high(scorer):
    """An unread email with urgency keywords and IMPORTANT label should score high."""
    result = await scorer.score(
        ScoringInput(
            sender_email="boss@company.com",
            subject="URGENT: Action required before deadline",
            snippet="Please complete this by end of day...",
            label_ids=["INBOX", "IMPORTANT"],
            is_read=False,
        )
    )
    # Should get: base(0.5) + IMPORTANT(0.2) + keywords(0.15) + unread(0.05) = 0.9
    assert result.importance_score >= 0.7
    assert "label:IMPORTANT" in result.signals
    assert any("keyword:" in s for s in result.signals)
    assert "status:unread" in result.signals


# --- Test: Low score for newsletter ---
@pytest.mark.asyncio
async def test_newsletter_scores_low(scorer):
    """A newsletter from a noreply address should score low."""
    result = await scorer.score(
        ScoringInput(
            sender_email="noreply@marketing-company.com",
            subject="Weekly digest: top stories",
            snippet="Click here to unsubscribe from this newsletter...",
            label_ids=["INBOX", "CATEGORY_PROMOTIONS"],
            is_read=True,
        )
    )
    # Should get: base(0.5) - automated(0.25) - unsubscribe(0.10) = 0.15
    assert result.importance_score < 0.4
    assert "sender:automated" in result.signals
    assert "content:unsubscribe_mention" in result.signals


# --- Test: Score is always clamped to [0.0, 1.0] ---
@pytest.mark.asyncio
async def test_score_clamped_to_valid_range(scorer):
    """Score should never exceed 1.0 or go below 0.0."""
    # Super important email (many positive signals)
    high_result = await scorer.score(
        ScoringInput(
            sender_email="ceo@company.com",
            subject="URGENT CRITICAL IMPORTANT action required deadline ASAP",
            label_ids=["INBOX", "IMPORTANT", "STARRED"],
            is_read=False,
        )
    )
    assert 0.0 <= high_result.importance_score <= 1.0

    # Super low-value email (many negative signals)
    low_result = await scorer.score(
        ScoringInput(
            sender_email="noreply@spam-newsletter.com",
            subject="Weekly deals",
            snippet="Unsubscribe | Opt out | Manage email preferences",
            label_ids=["CATEGORY_PROMOTIONS"],
            is_read=True,
        )
    )
    assert 0.0 <= low_result.importance_score <= 1.0


# --- Test: Batch scoring works ---
@pytest.mark.asyncio
async def test_batch_scoring(scorer):
    """score_batch() should return one result per input."""
    inputs = [
        ScoringInput(sender_email="a@test.com", subject="Hello"),
        ScoringInput(sender_email="b@test.com", subject="World"),
        ScoringInput(sender_email="c@test.com", subject="Urgent!"),
    ]
    results = await scorer.score_batch(inputs)

    assert len(results) == 3
    assert all(isinstance(r, ScoringResult) for r in results)
    assert all(0.0 <= r.importance_score <= 1.0 for r in results)


# --- Test: Starred email gets boost ---
@pytest.mark.asyncio
async def test_starred_email_gets_boost(scorer):
    """A starred email should score higher than the same email without a star."""
    base_input = ScoringInput(
        sender_email="friend@gmail.com",
        subject="Dinner plans",
        label_ids=["INBOX"],
        is_read=True,
    )
    starred_input = ScoringInput(
        sender_email="friend@gmail.com",
        subject="Dinner plans",
        label_ids=["INBOX", "STARRED"],
        is_read=True,
    )

    base_result = await scorer.score(base_input)
    starred_result = await scorer.score(starred_input)

    assert starred_result.importance_score > base_result.importance_score
    assert "label:STARRED" in starred_result.signals
