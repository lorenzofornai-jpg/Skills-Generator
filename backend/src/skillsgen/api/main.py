"""FastAPI application: REST API and MCP Streamable HTTP endpoint at /mcp."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI

from skillsgen import __version__
from skillsgen.mcp.server import build_server
from skillsgen.methodology import default_methodology

mcp_server = build_server()
mcp_app = mcp_server.streamable_http_app(streamable_http_path="/")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    # A mounted sub-app's lifespan does not run: start the MCP session manager here.
    async with mcp_server.session_manager.run():
        yield


app = FastAPI(title="Skills Generator", version=__version__, lifespan=lifespan)
app.mount("/mcp", mcp_app)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@app.get("/api/methodology")
def methodology() -> dict[str, Any]:
    m = default_methodology()
    return m.model_dump(mode="json", exclude={"base_dir"})
