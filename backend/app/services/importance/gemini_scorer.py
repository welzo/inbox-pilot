"""
Gemini Importance Scorer — uses Google Vertex AI to classify email importance.

Environment variables required (via .env):
  GOOGLE_CLOUD_PROJECT   — GCP project ID
  GOOGLE_CLOUD_LOCATION  — e.g. "us-central1"

Authentication: uses Application Default Credentials (ADC).
Run `gcloud auth application-default login` locally, or attach a service
account with Vertex AI User role in production.
"""

import asyncio
import json
import logging

from google import genai
from google.genai import types as genai_types

from app.config import settings
from app.services.importance.interface import (
    ImportanceScorer,
    ScoringInput,
    ScoringResult,
)

logger = logging.getLogger(__name__)

_PROMPT_TEMPLATE = """\
Classify the importance and category of this email.

Subject: {subject}
Snippet: {snippet}

Return ONLY a JSON object with these keys:
- importance_score: float between 0.0 (spam/noise) and 1.0 (critical)
- category: one of marketing, transactional, personal, system
- reason: one short sentence explaining the score

JSON only, no markdown.\
"""

_VALID_CATEGORIES = {"marketing", "transactional", "personal", "system"}


class GeminiScorer(ImportanceScorer):
    """Importance scorer backed by Gemini via Google Vertex AI."""

    _CONCURRENCY = 10  # simultaneous Gemini requests

    def __init__(
        self,
        model_name: str = "gemini-2.5-flash",
        project: str | None = None,
        location: str | None = None,
    ) -> None:
        self._model_name = model_name
        self._client = genai.Client(
            vertexai=True,
            project=project or settings.google_cloud_project,
            location=location or settings.google_cloud_location,
        )
        self._sem = asyncio.Semaphore(self._CONCURRENCY)

    async def score(self, input: ScoringInput) -> ScoringResult:
        prompt = _PROMPT_TEMPLATE.format(
            subject=input.subject or "(no subject)",
            snippet=input.snippet or "(no preview)",
        )

        try:
            async with self._sem:
                response = await self._client.aio.models.generate_content(
                    model=self._model_name,
                    contents=prompt,
                    config=genai_types.GenerateContentConfig(
                        thinking_config=genai_types.ThinkingConfig(thinking_budget=0),
                    ),
                )
            raw = (response.text or "").strip()
            # Strip markdown code fences if present
            if raw.startswith("```"):
                raw = raw.split("```")[1]
                if raw.startswith("json"):
                    raw = raw[4:]
                raw = raw.strip()
            if not raw:
                raise ValueError("empty response from Gemini")
            data = json.loads(raw)
        except Exception as exc:
            logger.warning("Gemini scoring failed, falling back to 0.5: %s", exc)
            return ScoringResult(
                importance_score=0.5,
                signals=["gemini:error"],
                reason="Gemini scoring unavailable",
            )

        importance_score = float(data.get("importance_score", 0.5))
        importance_score = max(0.0, min(1.0, round(importance_score, 2)))

        category = str(data.get("category", "system")).lower()
        if category not in _VALID_CATEGORIES:
            category = "system"

        reason = str(data.get("reason", "")).strip() or "Classified by Gemini"

        return ScoringResult(
            importance_score=importance_score,
            signals=[f"gemini:category:{category}"],
            reason=reason,
        )

    async def score_batch(
        self,
        inputs: list[ScoringInput],
        on_progress: "asyncio.Queue[int] | None" = None,
    ) -> list[ScoringResult]:
        """Score all inputs concurrently, posting progress count to on_progress queue."""
        results: list[ScoringResult | None] = [None] * len(inputs)

        async def _score_one(i: int, inp: ScoringInput) -> None:
            results[i] = await self.score(inp)
            if on_progress is not None:
                await on_progress.put(1)

        await asyncio.gather(*[_score_one(i, inp) for i, inp in enumerate(inputs)])
        return results  # type: ignore[return-value]
