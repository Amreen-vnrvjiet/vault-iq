"""preserve decimal precision for risk_assessments.risk_score

Revision ID: 9f2a1c3d4e5b
Revises: 8cd4364d8213
Create Date: 2026-12-30 20:40:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "9f2a1c3d4e5b"
down_revision: Union[str, None] = "8cd4364d8213"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column(
        "risk_assessments",
        "risk_score",
        existing_type=sa.Integer(),
        type_=sa.Float(),
        existing_nullable=False,
    )


def downgrade() -> None:
    op.alter_column(
        "risk_assessments",
        "risk_score",
        existing_type=sa.Float(),
        type_=sa.Integer(),
        existing_nullable=False,
    )
