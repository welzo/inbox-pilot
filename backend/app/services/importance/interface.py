"""
Importance Scorer Interface — the contract for email scoring.

=== HOW TO REPLACE THE STUB WITH A REAL AI MODEL ===

1. Create a new file, e.g. app/services/importance/gemini_scorer.py
2. Implement the ImportanceScorer abstract class
3. In app/services/gmail_sync.py, swap StubImportanceScorer for your class:

   Before:  scorer = StubImportanceScorer()
   After:   scorer = GeminiScorer(api_key=settings.gemini_api_key)

That's it. The interface is intentionally simple — one method, clear input/output.

=== PRIVACY NOTE ===

The ScoringInput only includes metadata + snippet (NOT the full email body).
Full-body analysis would require:
  - Additional Gmail scope (gmail.readonly for full body)
  - User opt-in consent flow
  - Adding a body_text field to ScoringInput
This is documented as future work.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class ScoringInput:
    """
    Everything the scorer receives about an email.

    By default only metadata + snippet are populated (privacy-preserving sync).
    When the user grants body access consent, body_text is also provided,
    enabling richer heuristics and future LLM-based scoring.
    """

    sender_email: str                       # e.g. "ceo@company.com"
    subject: str | None = None              # Email subject line
    snippet: str | None = None              # Gmail's short preview text (~200 chars)
    label_ids: list[str] = field(default_factory=list)  # e.g. ["INBOX", "IMPORTANT"]
    is_read: bool = False                   # Whether user has read it
    body_text: str | None = None            # Plain-text body (only with consent)


@dataclass
class ScoringResult:
    """
    The scorer's output for one email.

    importance_score: 0.0 (junk/noise) to 1.0 (critical/must-read)
    signals:          machine-readable tags, e.g. ["keyword:urgent", "label:IMPORTANT"]
    reason:           human-readable explanation for debugging/display
    """

    importance_score: float                 # 0.0 to 1.0
    signals: list[str] = field(default_factory=list)
    reason: str = ""


class ImportanceScorer(ABC):
    """
    Abstract base class for importance scoring.

    To create a custom scorer (e.g., using an LLM):
    1. Subclass ImportanceScorer
    2. Implement the score() method
    3. Optionally override score_batch() for batch-optimized scoring
    """

    @abstractmethod
    async def score(self, input: ScoringInput) -> ScoringResult:
        """
        Score the importance of a single email.

        Args:
            input: Email metadata (sender, subject, snippet, labels, read status)

        Returns:
            ScoringResult with score between 0.0 and 1.0, signals, and reason
        """
        ...

    async def score_batch(self, inputs: list[ScoringInput], **kwargs) -> list[ScoringResult]:
        """
        Score multiple emails at once.

        Default implementation calls score() in a loop.
        Override this for batch-optimized implementations, e.g.:
        - Sending multiple emails to an LLM in one API call
        - Using batch embedding APIs
        """
        return [await self.score(inp) for inp in inputs]
