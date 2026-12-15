"""Declared usage of a skill: execution, validation of the action, validation of the output

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-15 14:00:00
"""

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # existing skills keep doing what they do today: instructions for the agent
    op.add_column("skill", sa.Column("usage_execute", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column(
        "skill", sa.Column("usage_validate_action", sa.Boolean(), nullable=False, server_default=sa.false())
    )
    op.add_column(
        "skill", sa.Column("usage_validate_output", sa.Boolean(), nullable=False, server_default=sa.false())
    )


def downgrade() -> None:
    op.drop_column("skill", "usage_validate_output")
    op.drop_column("skill", "usage_validate_action")
    op.drop_column("skill", "usage_execute")
