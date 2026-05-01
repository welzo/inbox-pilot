"""
SQLAlchemy declarative base and shared mixins.

All database models inherit from Base.
The TimestampMixin adds created_at / updated_at to any model that uses it.
"""

from sqlalchemy import Column, DateTime, func
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy models in this project."""
    pass


class TimestampMixin:
    """
    Mixin that adds automatic timestamps to any model.

    - created_at: set once when the row is first inserted (by the DB server)
    - updated_at: updated every time the row is modified (by SQLAlchemy)
    """
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
