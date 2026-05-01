"""Add body_access_granted to users table.

Revision ID: 002
Revises: 001
Create Date: 2026-03-27

When a user explicitly consents to body-level email access, this flag is set.
It enables full-body importance scoring during sync (instead of metadata-only).
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "002"
down_revision: Union[str, None] = "001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "body_access_granted",
            sa.Boolean(),
            nullable=False,
            server_default="false",
        ),
    )


def downgrade() -> None:
    op.drop_column("users", "body_access_granted")
