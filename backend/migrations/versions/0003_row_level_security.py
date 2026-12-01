"""Row Level Security: every domain table is visible only for the tenant set in `app.tenant_id`.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-01
"""

from alembic import op

from skillsgen.domain.models import Base

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def _tenant_tables() -> list[str]:
    return [t.name for t in Base.metadata.sorted_tables if "tenant_id" in t.c]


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
