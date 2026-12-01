"""FastAPI application: REST API and MCP Streamable HTTP endpoint at /mcp."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.types import ASGIApp, Receive, Scope, Send

from skillsgen import __version__
from skillsgen.api.deps import get_session_factory
from skillsgen.api.routers import changesets, documents, skills, taxonomy
from skillsgen.mcp.server import build_server
from skillsgen.methodology import default_methodology
from skillsgen.search import PostgresSkillStore


class _McpMount:
    """ASGI entry for /mcp. The MCP session manager can run only once per instance, so a fresh server is
    built at every application startup (tests start the app many times; uvicorn once)."""

    def __init__(self) -> None:
        self.app: ASGIApp | None = None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if self.app is None:
            raise RuntimeError("MCP server not started")
        await self.app(scope, receive, send)


mcp_mount = _McpMount()


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    # M1: one tenant (SKILLSGEN_DEFAULT_TENANT_ID). M3 resolves tenant and scope from the MCP profile.
    server = build_server(PostgresSkillStore(get_session_factory()))
    mcp_mount.app = server.streamable_http_app(streamable_http_path="/")
    # A mounted sub-app's lifespan does not run: start the MCP session manager here.
    async with server.session_manager.run():
        yield


app = FastAPI(title="Skills Generator", version=__version__, lifespan=lifespan)
app.include_router(documents.router)
app.include_router(changesets.router)
app.include_router(skills.router)
app.include_router(taxonomy.router)
app.mount("/mcp", mcp_mount)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@app.get("/api/methodology")
def methodology() -> dict[str, Any]:
    m = default_methodology()
    return m.model_dump(mode="json", exclude={"base_dir"})


# Production build of the frontend, if present (in development Vite serves it on :5173).
# Any other GET path returns index.html so that client-side routes (/skills/SK-0001) work on reload.
_dist = Path(__file__).resolve().parents[4] / "frontend" / "dist"
if _dist.is_dir():
    app.mount("/assets", StaticFiles(directory=_dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        if path.startswith(("api/", "mcp")):
            raise HTTPException(404)
        file = _dist / path
        return FileResponse(file if path and file.is_file() else _dist / "index.html")
