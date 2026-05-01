"""Add importance_bias to senders table.

Revision ID: 003
Revises: 002
Create Date: 2026-04-02

Stores user-adjusted importance offset per sender (range -0.3 to +0.3).
Each ↑/↓ click adjusts by ±0.05. Applied additively on top of base score.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "003"
down_revision: Union[str, None] = "002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "senders",
        sa.Column(
            "importance_bias",
            sa.Float(),
            nullable=False,
            server_default="0.0",
        ),
    )


def downgrade() -> None:
    op.drop_column("senders", "importance_bias")
