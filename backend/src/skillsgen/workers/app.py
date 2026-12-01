"""Procrastinate app: background jobs stored in Postgres (no extra broker)."""

import procrastinate

from skillsgen.core.config import get_settings

_dsn = get_settings().database_url.replace("postgresql+psycopg://", "postgresql://")

app = procrastinate.App(connector=procrastinate.PsycopgConnector(conninfo=_dsn))


@app.task(queue="ingestion")
def process_document_version(tenant_id: str, document_version_id: str) -> None:
    """Parse, chunk and diff a new document version, then enqueue extraction (M1)."""
    raise NotImplementedError
