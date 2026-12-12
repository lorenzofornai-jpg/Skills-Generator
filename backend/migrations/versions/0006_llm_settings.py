"""LLM settings per tenant (Claude or Ollama), with Row Level Security

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-12 16:30:00
"""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "llm_settings",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("provider", sa.String(length=16), nullable=False, server_default="claude"),
        sa.Column("anthropic_api_key_enc", sa.Text(), nullable=True),
        sa.Column("anthropic_key_hint", sa.String(length=8), nullable=True),
        sa.Column("ollama_url", sa.String(length=255), nullable=True),
        sa.Column("ollama_model", sa.String(length=128), nullable=True),
        sa.Column("updated_by", sa.String(length=128), nullable=False, server_default=""),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", name="uq_llm_settings_tenant"),
    )
    op.create_index(op.f("ix_llm_settings_tenant_id"), "llm_settings", ["tenant_id"], unique=False)
    op.execute("ALTER TABLE llm_settings ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE llm_settings FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON llm_settings "
        "USING (tenant_id = current_setting('app.tenant_id', true)::uuid) "
        "WITH CHECK (tenant_id = current_setting('app.tenant_id', true)::uuid)"
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON llm_settings")
    op.drop_index(op.f("ix_llm_settings_tenant_id"), table_name="llm_settings")
    op.drop_table("llm_settings")
