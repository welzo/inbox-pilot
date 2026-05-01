"""Add sync timestamp columns to users table.

Revision ID: 004
Revises: 003
Create Date: 2026-04-02

last_synced_at  — received_at of the newest email synced; None means never synced.
oldest_synced_at — received_at of the oldest email synced; drives "load more" queries.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "004"
down_revision: Union[str, None] = "003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "users",
        sa.Column("oldest_synced_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("users", "oldest_synced_at")
    op.drop_column("users", "last_synced_at")
