"""Prompts for agentic platforms, per skill and per MCP profile

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-15 16:00:00
"""

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "platform_prompt",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("skill_id", sa.UUID(), sa.ForeignKey("skill.id"), nullable=True),
        sa.Column("profile_id", sa.UUID(), sa.ForeignKey("mcp_profile.id"), nullable=True),
        sa.Column("platform", sa.String(length=32), nullable=False),
        sa.Column("text", sa.Text(), nullable=False, server_default=""),
        sa.Column("locked", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("updated_by", sa.String(length=128), nullable=True),
        sa.Column("methodology_version", sa.String(length=32), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "skill_id", "platform", name="uq_platform_prompt_skill"),
        sa.UniqueConstraint("tenant_id", "profile_id", name="uq_platform_prompt_profile"),
        sa.CheckConstraint("(skill_id IS NULL) <> (profile_id IS NULL)", name="ck_platform_prompt_target"),
    )
    op.create_index(op.f("ix_platform_prompt_tenant_id"), "platform_prompt", ["tenant_id"], unique=False)
    op.execute("ALTER TABLE platform_prompt ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE platform_prompt FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON platform_prompt "
        "USING (tenant_id = current_setting('app.tenant_id', true)::uuid) "
        "WITH CHECK (tenant_id = current_setting('app.tenant_id', true)::uuid)"
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON platform_prompt")
    op.drop_index(op.f("ix_platform_prompt_tenant_id"), table_name="platform_prompt")
    op.drop_table("platform_prompt")
