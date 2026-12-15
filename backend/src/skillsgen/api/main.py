"""FastAPI application: REST API, MCP Streamable HTTP endpoint at /mcp (authenticated), frontend."""

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.types import ASGIApp, Receive, Scope, Send

from skillsgen import __version__
from skillsgen.api.deps import requires
from skillsgen.api.routers import (
    auth,
    changesets,
    documents,
    improvement,
    mcp_profiles,
    prompts,
    settings,
    skills,
    taxonomy,
)
from skillsgen.core.config import get_settings
from skillsgen.domain.models import Role
from skillsgen.mcp.auth import McpAuthMiddleware, ProfileResolver
from skillsgen.mcp.backend import PostgresBackend
from skillsgen.mcp.server import build_server
from skillsgen.methodology import Methodology, default_methodology


class McpRuntime:
    """Built at every application startup: the MCP session manager can run only once per instance
    (tests start the app many times; uvicorn once). `backend_factory` is replaceable in tests."""

    def __init__(self) -> None:
        self.backend_factory: Callable[[Methodology], PostgresBackend] = PostgresBackend
        self.app: ASGIApp | None = None
        self.resolver: ProfileResolver | None = None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if self.app is None:
            raise RuntimeError("MCP server not started")
        await self.app(scope, receive, send)

    def get_resolver(self) -> ProfileResolver:
        if self.resolver is None:
            raise RuntimeError("MCP server not started")
        return self.resolver


mcp_runtime = McpRuntime()


def _metadata_url() -> str:
    base = get_settings().mcp_public_url.rsplit("/mcp", 1)[0]
    return f"{base}/.well-known/oauth-protected-resource"


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    m = default_methodology()
    backend = mcp_runtime.backend_factory(m)
    mcp_runtime.resolver = backend.resolver()
    server = build_server(backend=backend, methodology=m)
    mcp_runtime.app = server.streamable_http_app(streamable_http_path="/")
    # A mounted sub-app's lifespan does not run: start the MCP session manager here.
    async with server.session_manager.run():
        yield


app = FastAPI(title="Skills Generator", version=__version__, lifespan=lifespan)
# Who can do what: every signed-in user reads; AI Engineers change content; administrators manage
# settings, MCP profiles and users. (AI Approvers get their own actions with publication.)
engineer_writes = [Depends(requires(Role.AI_ENGINEER, writes_only=True))]
admin_only = [Depends(requires(Role.ADMIN))]
app.include_router(auth.router)
app.include_router(auth.users_router)
app.include_router(documents.router, dependencies=engineer_writes)
app.include_router(changesets.router, dependencies=engineer_writes)
app.include_router(skills.router, dependencies=engineer_writes)
app.include_router(taxonomy.router, dependencies=engineer_writes)
app.include_router(improvement.router, dependencies=engineer_writes)
app.include_router(prompts.router, dependencies=engineer_writes)
app.include_router(mcp_profiles.router, dependencies=admin_only)
app.include_router(settings.router, dependencies=admin_only)
app.mount("/mcp", McpAuthMiddleware(mcp_runtime, mcp_runtime.get_resolver, _metadata_url()))


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@app.get("/api/methodology")
def methodology() -> dict[str, Any]:
    m = default_methodology()
    return m.model_dump(mode="json", exclude={"base_dir"})


@app.get("/.well-known/oauth-protected-resource", include_in_schema=False)
@app.get("/.well-known/oauth-protected-resource/mcp", include_in_schema=False)
def protected_resource_metadata() -> dict[str, Any]:
    """RFC 9728: tells MCP clients (Claude.ai, ChatGPT…) which authorization server issues tokens."""
    s = get_settings()
    return {
        "resource": s.mcp_public_url,
        "authorization_servers": [s.oidc_issuer],
        "bearer_methods_supported": ["header"],
        "scopes_supported": ["openid", "skills"],
        "resource_name": "Skills Generator",
    }


# Production build of the frontend, if present (in development Vite serves it on :5173).
# Any other GET path returns index.html so that client-side routes (/skills/SK-0001) work on reload.
_dist = Path(__file__).resolve().parents[4] / "frontend" / "dist"
if _dist.is_dir():
    app.mount("/assets", StaticFiles(directory=_dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        if path == "mcp" or path.startswith(("api/", "mcp/", ".well-known/")):
            raise HTTPException(404)
        file = _dist / path
        return FileResponse(file if path and file.is_file() else _dist / "index.html")
