"""Row Level Security: every domain table is visible only for the tenant set in `app.tenant_id`.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-01
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


# Frozen list: tables existing at this revision (later tables enable RLS in their own migration).
TENANT_TABLES = [
    "document", "entity", "improvement_proposal", "mcp_profile", "methodology_version", "skill",
    "taxonomy_node", "document_version", "entity_link", "node_alias", "skill_element", "skill_node_link",
    "skill_outcome", "skill_resource", "tool_call_log", "changeset", "chunk", "element_source",
    "operation", "skill_version",
]  # fmt: skip


def _tenant_tables() -> list[str]:
    return TENANT_TABLES


def upgrade() -> None:
    for table in _tenant_tables():
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table} "
            "USING (tenant_id = current_setting('app.tenant_id', true)::uuid) "
            "WITH CHECK (tenant_id = current_setting('app.tenant_id', true)::uuid)"
        )
    # GiST index for taxonomy path queries (descendants, ancestors)
    op.execute("CREATE INDEX IF NOT EXISTS ix_taxonomy_node_path_gist ON taxonomy_node USING GIST (path)")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_taxonomy_node_path_gist")
    for table in _tenant_tables():
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
