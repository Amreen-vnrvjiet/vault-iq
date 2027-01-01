"""add approval grant expiry and document honeyfile flag

Revision ID: c3b7e2f1a904
Revises: 9f2a1c3d4e5b
Create Date: 2026-12-30 23:35:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c3b7e2f1a904"
down_revision: Union[str, None] = "9f2a1c3d4e5b"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "documents",
        sa.Column("is_honeyfile", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "access_requests",
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("access_requests", "expires_at")
    op.drop_column("documents", "is_honeyfile")
