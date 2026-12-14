"""Best practice reviews (user-triggered comparison of the skill authoring guide with the methodology)

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-13 23:55:00
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "best_practice_review",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("source_url", sa.String(length=255), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("methodology_version", sa.String(length=32), nullable=False),
        sa.Column("changed", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("result", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("requested_by", sa.String(length=128), nullable=False, server_default=""),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_best_practice_review_tenant_id"), "best_practice_review", ["tenant_id"], unique=False
    )
    op.execute("ALTER TABLE best_practice_review ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE best_practice_review FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON best_practice_review "
        "USING (tenant_id = current_setting('app.tenant_id', true)::uuid) "
        "WITH CHECK (tenant_id = current_setting('app.tenant_id', true)::uuid)"
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON best_practice_review")
    op.drop_index(op.f("ix_best_practice_review_tenant_id"), table_name="best_practice_review")
    op.drop_table("best_practice_review")
