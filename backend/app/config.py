"""
Application configuration — single source of truth for all settings.

All config is loaded from environment variables (or .env file).
Every module that needs settings imports: from app.config import settings
"""

from pathlib import Path

from pydantic_settings import BaseSettings

# Find the .env file: check backend/ first, then project root (../)
_this_dir = Path(__file__).resolve().parent.parent  # backend/
_env_file = _this_dir / ".env"
if not _env_file.exists():
    _env_file = _this_dir.parent / ".env"  # project root


class Settings(BaseSettings):
    """
    Type-safe configuration using pydantic-settings.
    Each field maps to an environment variable of the same name (case-insensitive).
    """

    # --- Google OAuth2 ---
    # These come from Google Cloud Console → Credentials → OAuth 2.0 Client ID
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:5173/api/v1/auth/callback"

    # --- Application ---
    # Secret key for signing JWT session tokens
    secret_key: str = "change-me-in-production"
    # URLs for CORS and redirect logic
    frontend_url: str = "http://localhost:5173"
    backend_url: str = "http://localhost:8000"

    # --- Database ---
    # PostgreSQL connection string using asyncpg driver
    database_url: str = "postgresql+asyncpg://inbox_pilot:secret@localhost:5432/inbox_pilot"

    # --- Redis ---
    # Used only for temporary undo tokens
    redis_url: str = "redis://localhost:6379/0"

    # --- JWT ---
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24 * 7  # 1 week

    # --- Gmail Sync ---
    # Max number of emails to fetch during a full sync
    gmail_sync_max_results: int = 500

    # --- Importance Scoring ---
    # Emails with importance_score >= this threshold get a priority badge
    importance_threshold: float = 0.7

    # --- Vertex AI / Gemini ---
    google_cloud_project: str = ""
    google_cloud_location: str = "us-central1"

    model_config = {
        "env_file": str(_env_file),
        "env_file_encoding": "utf-8",
        # Allow extra env vars without raising validation errors
        "extra": "ignore",
    }


# Singleton instance — import this everywhere
settings = Settings()
