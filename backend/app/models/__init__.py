"""
Database models package.

Import all models here so that:
1. Alembic can discover them for autogenerate
2. Other modules can do: from app.models import User, Sender, EmailMessage
"""

from app.models.user import User
from app.models.sender import Sender
from app.models.email_message import EmailMessage

__all__ = ["User", "Sender", "EmailMessage"]
