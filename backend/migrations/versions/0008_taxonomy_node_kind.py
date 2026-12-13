"""Kind of taxonomy node: domain (level 1, user-defined), process, subprocess

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-13 12:30:00
"""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "taxonomy_node",
        sa.Column("kind", sa.String(length=16), nullable=False, server_default="process"),
    )
    # before 0008 every child node held exactly one activity skill: they are activity-level groups
    op.execute("UPDATE taxonomy_node SET kind = 'subprocess' WHERE parent_id IS NOT NULL")


def downgrade() -> None:
    op.drop_column("taxonomy_node", "kind")
