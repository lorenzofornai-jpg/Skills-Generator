"""MCP server. Tool descriptions, instructions, prompts and per-platform defaults come from the methodology.

Transports: Streamable HTTP (mounted by the FastAPI app at /mcp behind `McpAuthMiddleware`) and stdio.
Per request, `ProfileMiddleware` reads the authenticated profile, hides tools the profile does not enable,
scopes every tool to the profile (tenant, taxonomy branches, drafts) and records telemetry.
"""

import json
import time
from collections.abc import Callable
from contextvars import ContextVar
from datetime import datetime
from typing import Any, Literal, Protocol

from mcp.server.mcpserver import MCPServer
from mcp.shared.exceptions import MCPError
from mcp.types import ToolAnnotations

from skillsgen.mcp.profiles import ProfileContext
from skillsgen.methodology import Methodology, default_methodology
from skillsgen.rules import applicable_rules
from skillsgen.skills import render_skill_md
from skillsgen.skills.store import SkillStore

Outcome = Literal["success", "partial", "failed", "not_applicable"]
ChangeType = Literal["modify", "add", "remove"]
DEFAULT_SECTIONS = ["scope", "procedure", "rules"]
TOOL_NOT_ENABLED = -32001

CURRENT_PROFILE: ContextVar[ProfileContext | None] = ContextVar("mcp_profile", default=None)


class McpBackend(Protocol):
    def store_for(self, profile: ProfileContext | None) -> SkillStore: ...

    def propose(self, profile: ProfileContext | None, proposal: dict[str, Any]) -> dict[str, Any]: ...

    def log_call(
        self,
        profile: ProfileContext | None,
        tool: str,
        arguments: dict[str, Any],
        result: dict[str, Any],
        ms: int,
    ) -> None: ...


class StaticBackend:
    """Single store, no proposals, no telemetry (unit tests, embedded use)."""

    def __init__(self, store: SkillStore) -> None:
        self.store = store

    def store_for(self, profile: ProfileContext | None) -> SkillStore:
        return self.store

    def propose(self, profile: ProfileContext | None, proposal: dict[str, Any]) -> dict[str, Any]:
        return {"status": "not_supported"}

    def log_call(
        self,
        profile: ProfileContext | None,
        tool: str,
        arguments: dict[str, Any],
        result: dict[str, Any],
        ms: int,
    ) -> None:
        return None


def _profile_of(ctx: Any) -> ProfileContext | None:
    request = getattr(ctx, "request", None)
    state = getattr(request, "state", None)
    return getattr(state, "mcp_profile", None) if state is not None else None


def _payload(result: Any) -> dict[str, Any]:
    """JSON body of a tool result (model or wire dict); {} when not JSON."""
    try:
        text = result["content"][0]["text"] if isinstance(result, dict) else result.content[0].text
        data = json.loads(text)
        return data if isinstance(data, dict) else {}
    except (AttributeError, IndexError, KeyError, TypeError, ValueError):
        return {}


def _filter_tools(result: Any, profile: ProfileContext) -> Any:
    """Keep only the tools enabled for the profile (result may be a model or its wire dict)."""
    if isinstance(result, dict) and isinstance(result.get("tools"), list):
        return {**result, "tools": [t for t in result["tools"] if profile.allows(str(t.get("name")))]}
    tools = getattr(result, "tools", None)
    if isinstance(tools, list) and hasattr(result, "model_copy"):
        return result.model_copy(update={"tools": [t for t in tools if profile.allows(t.name)]})
    return result


class ProfileMiddleware:
    def __init__(self, backend: McpBackend) -> None:
        self.backend = backend

    async def __call__(self, ctx: Any, call_next: Callable[[Any], Any]) -> Any:
        profile = _profile_of(ctx)
        token = CURRENT_PROFILE.set(profile)
        try:
            if ctx.method == "tools/list" and profile is not None:
                return _filter_tools(await call_next(ctx), profile)
            if ctx.method == "tools/call":
                name = str((ctx.params or {}).get("name", ""))
                if profile is not None and not profile.allows(name):
                    raise MCPError(
                        TOOL_NOT_ENABLED, f"Il tool {name} non è abilitato per il profilo {profile.name}"
                    )
                start = time.perf_counter()
                result = await call_next(ctx)
                ms = int((time.perf_counter() - start) * 1000)
                arguments = dict((ctx.params or {}).get("arguments") or {})
                self.backend.log_call(profile, name, arguments, _payload(result), ms)
                return result
            return await call_next(ctx)
        finally:
            CURRENT_PROFILE.reset(token)


def build_server(
    store: SkillStore | None = None,
    methodology: Methodology | None = None,
    backend: McpBackend | None = None,
) -> MCPServer:
    m = methodology or default_methodology()
    if backend is None:
        if store is None:
            raise ValueError("build_server needs a store or a backend")
        backend = StaticBackend(store)
    be: McpBackend = backend
    default_k = int(m.search.get("default_top_k", 5))
    mcp: MCPServer = MCPServer(
        "skills-generator", instructions=m.mcp.server_instructions.strip(), middleware=[ProfileMiddleware(be)]
    )
    read_only = ToolAnnotations(read_only_hint=True, open_world_hint=False)

    def s() -> SkillStore:
        return be.store_for(CURRENT_PROFILE.get())

    def d(name: str) -> str:
        return m.tool_description(name)

    # ------------------------------------------------------------------ discovery

    @mcp.tool(description=d("find_skills"), annotations=read_only)
    def find_skills(task: str, top_k: int | None = None, node_code: str | None = None) -> dict[str, Any]:
        store = s()
        cards = store.search(task, top_k=top_k or default_k, node_code=node_code)
        confident = [c for c in cards if c.score >= store.no_match_threshold]
        if not confident:
            return {"status": "no_confident_match", "hint": "usa browse_taxonomy", "results": []}
        return {"status": "ok", "results": [c.model_dump(mode="json") for c in confident]}

    @mcp.tool(description=d("browse_taxonomy"), annotations=read_only)
    def browse_taxonomy(node_code: str | None = None) -> dict[str, Any]:
        return {"nodes": [n.model_dump() for n in s().children(node_code)]}

    @mcp.tool(description=d("resolve_term"), annotations=read_only)
    def resolve_term(term: str) -> dict[str, Any]:
        matches = s().resolve_term(term)
        return {"status": "ok" if matches else "not_found", "matches": matches}

    # ------------------------------------------------------------------ execution

    @mcp.tool(description=d("get_skill"), annotations=read_only)
    def get_skill(
        skill_code: str,
        sections: list[str] | None = None,
        version: str | None = None,
        format: Literal["md", "json"] = "md",
    ) -> dict[str, Any]:
        doc = s().get(skill_code, version)
        if doc is None:
            return {"status": "not_found", "hint": "usa find_skills"}
        wanted = sections or DEFAULT_SECTIONS
        if format == "json":
            els = [e.model_dump(mode="json") for e in doc.elements if e.section.value in wanted]
            return {"status": "ok", "code": doc.code, "version": doc.version, "elements": els}
        content = render_skill_md(doc, m, sections=wanted)
        return {"status": "ok", "code": doc.code, "version": doc.version, "content": content}

    @mcp.tool(description=d("get_skill_resource"), annotations=read_only)
    def get_skill_resource(skill_code: str, name: str) -> dict[str, Any]:
        content = s().resource(skill_code, name)
        if content is None:
            return {"status": "not_found"}
        return {"status": "ok", "name": name, "content": content}

    @mcp.tool(description=d("get_process_context"), annotations=read_only)
    def get_process_context(skill_code: str) -> dict[str, Any]:
        ctx = s().process_context(skill_code)
        return {"status": "ok", **ctx} if ctx else {"status": "not_found"}

    @mcp.tool(description=d("get_applicable_rules"), annotations=read_only)
    def get_applicable_rules(skill_code: str, facts: dict[str, Any]) -> dict[str, Any]:
        doc = s().get(skill_code, for_validation=True)  # validation-only skills answer here too
        if doc is None:
            return {"status": "not_found"}
        results = applicable_rules(doc.elements, facts)
        return {"status": "ok", "version": doc.version, "rules": [r.model_dump() for r in results]}

    @mcp.tool(description=d("get_sources"), annotations=read_only)
    def get_sources(skill_code: str, element_keys: list[str] | None = None) -> dict[str, Any]:
        sources = s().sources(skill_code, element_keys)
        return {"status": "ok", "sources": sources} if sources is not None else {"status": "not_found"}

    @mcp.tool(description=d("get_changes"), annotations=read_only)
    def get_changes(since: datetime) -> dict[str, Any]:
        return {"changes": [c.model_dump(mode="json") for c in s().changed_since(since)]}

    # ------------------------------------------------------------------ feedback

    @mcp.tool(description=d("report_skill_outcome"))
    def report_skill_outcome(
        skill_code: str, version: str, outcome: Outcome, missing_info: str = "", notes: str = ""
    ) -> dict[str, str]:
        recorded = s().record_outcome(skill_code, version, outcome, missing_info, notes)
        return {"status": "recorded" if recorded else "not_found"}

    @mcp.tool(description=d("propose_skill_change"))
    def propose_skill_change(
        skill_code: str,
        change_type: ChangeType,
        text: str,
        rationale: str,
        element_key: str | None = None,
        section: str | None = None,
    ) -> dict[str, Any]:
        return be.propose(
            CURRENT_PROFILE.get(),
            {
                "skill_code": skill_code,
                "change_type": change_type,
                "text": text,
                "rationale": rationale,
                "element_key": element_key,
                "section": section,
            },
        )

    # ------------------------------------------------------------------ search/fetch convention (ChatGPT)

    @mcp.tool(description=d("search"), annotations=read_only)
    def search(query: str) -> dict[str, Any]:
        cards = s().search(query, top_k=default_k)
        return {
            "results": [
                {"id": c.code, "title": c.name, "text": c.trigger_description, "url": f"skill://{c.code}"}
                for c in cards
            ]
        }

    @mcp.tool(description=d("fetch"), annotations=read_only)
    def fetch(id: str) -> dict[str, Any]:
        doc = s().get(id)
        if doc is None:
            return {"id": id, "title": "", "text": "", "metadata": {"status": "not_found"}}
        return {
            "id": doc.code,
            "title": doc.title,
            "text": render_skill_md(doc, m),
            "url": f"skill://{doc.code}",
            "metadata": {"version": doc.version, "node": doc.primary_node.code},
        }

    # ------------------------------------------------------------------ resources and prompts

    @mcp.resource(
        "skill://{code}", name="skill", description="SKILL.md di una skill", mime_type="text/markdown"
    )
    def skill_resource(code: str) -> str:
        doc = s().get(code)
        return render_skill_md(doc, m) if doc else f"Skill {code} non trovata"

    execute_text = m.mcp.prompts.get("execute_skill", "Svolgi il compito «{task}» usando le skills.")

    @mcp.prompt(
        name="execute_skill", description="Guida l'agente: cerca, leggi, valuta le regole, riporta l'esito"
    )
    def execute_skill(task: str) -> str:
        return execute_text.strip().replace("{task}", task)

    return mcp


def run_stdio() -> None:
    """Local clients (Claude Desktop, LLaMA hosts). SKILLSGEN_MCP_API_KEY selects a profile; without it the
    default tenant is served with full read access (single-user local installs)."""
    import os

    from skillsgen.mcp.backend import PostgresBackend

    backend = PostgresBackend(default_methodology())
    key = os.environ.get("SKILLSGEN_MCP_API_KEY")
    backend.stdio_profile = backend.resolver().resolve(f"Bearer {key}") if key else backend.local_profile()
    build_server(backend=backend).run(transport="stdio")
