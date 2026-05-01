"""
Stub Importance Scorer — heuristic-based scoring using metadata + snippet.

Rules (base score = 0.5):
  +0.20  Gmail IMPORTANT label
  +0.15  Urgency keywords in subject (urgent, deadline, action required)
  +0.15  STARRED label
  +0.05  Unread

  +0.10  Subject starts with "Re:" (part of a human conversation thread)

  -0.25  Automated sender (noreply@, notifications@, etc.)
  -0.20  Repeat sender where user has already read similar emails
  -0.20  Marketing phrases in subject/snippet

Clamped to [0.0, 1.0].
"""

import re

from app.services.importance.interface import (
    ImportanceScorer,
    ScoringInput,
    ScoringResult,
)

URGENCY_KEYWORDS = [
    "urgent",
    "asap",
    "action required",
    "deadline",
    "time-sensitive",
    "response needed",
    "please reply",
]

AUTOMATED_SENDER_PATTERNS = [
    r"noreply@",
    r"no-reply@",
    r"newsletter@",
    r"updates@",
    r"notifications?@",
    r"digest@",
    r"mailer-daemon@",
    r"marketing@",
]

MARKETING_PHRASES = [
    "great news",
    "exclusive",
    "limited time",
    "pre-approved",
]


class StubImportanceScorer(ImportanceScorer):
    """Heuristic scorer — no external API calls."""

    async def score(self, input: ScoringInput) -> ScoringResult:
        score = 0.5
        signals: list[str] = []
        reasons: list[str] = []

        subject_lower = (input.subject or "").lower()
        search_text = " ".join(filter(None, [input.subject, input.snippet])).lower()

        # +0.20  Gmail IMPORTANT label
        if "IMPORTANT" in input.label_ids:
            score += 0.20
            signals.append("label:IMPORTANT")
            reasons.append("Gmail marked as important")

        # +0.15  Urgency keywords in subject
        found = [kw for kw in URGENCY_KEYWORDS if kw in subject_lower]
        if found:
            score += 0.15
            signals.extend(f"keyword:{kw}" for kw in found)
            reasons.append(f"Urgency keywords: {', '.join(found)}")

        # +0.15  STARRED
        if "STARRED" in input.label_ids:
            score += 0.15
            signals.append("label:STARRED")
            reasons.append("Email is starred")

        # +0.05  Unread
        if not input.is_read:
            score += 0.05
            signals.append("status:unread")
            reasons.append("Email is unread")

        # +0.10  Reply thread ("Re:" prefix)
        if subject_lower.startswith("re:"):
            score += 0.10
            signals.append("subject:reply")
            reasons.append("Part of a reply thread")

        # -0.25  Automated sender
        sender_lower = input.sender_email.lower()
        if any(re.search(p, sender_lower) for p in AUTOMATED_SENDER_PATTERNS):
            score -= 0.25
            signals.append("sender:automated")
            reasons.append("Automated sender pattern")

        # -0.20  Marketing phrases in subject or snippet
        found_mkt = [ph for ph in MARKETING_PHRASES if ph in search_text]
        if found_mkt:
            score -= 0.20
            signals.extend(f"marketing:{ph}" for ph in found_mkt)
            reasons.append(f"Marketing phrases: {', '.join(found_mkt)}")

        score = max(0.0, min(1.0, round(score, 2)))

        if not reasons:
            reasons.append("No strong signals detected")

        return ScoringResult(
            importance_score=score,
            signals=signals,
            reason="; ".join(reasons),
        )
