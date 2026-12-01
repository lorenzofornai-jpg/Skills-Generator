"""MCP server. Tool descriptions and server instructions come from the methodology registry.

Transports: Streamable HTTP (mounted by the FastAPI app at /mcp) and stdio (`skillsgen-mcp`).
Profile scoping, auth and ToolCallLog telemetry are applied by middleware (M3).
"""

from datetime import datetime
from typing import Any, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from skillsgen.methodology import Methodology, default_methodology
from skillsgen.rules import applicable_rules
from skillsgen.skills import render_skill_md
from skillsgen.skills.store import SkillStore

Outcome = Literal["success", "partial", "failed", "not_applicable"]
DEFAULT_SECTIONS = ["scope", "procedure", "rules"]


class _UnconfiguredStore:
    def _fail(self) -> Any:
        raise NotImplementedError("Skill store not configured yet (Postgres store arrives in M1)")

    def search(self, query: str, *, top_k: int, node_code: str | None = None) -> Any:
        return self._fail()

    def get(self, code: str, version: str | None = None) -> Any:
        return self._fail()

    def children(self, node_code: str | None) -> Any:
        return self._fail()

    def changed_since(self, since: datetime) -> Any:
        return self._fail()


def build_server(store: SkillStore | None = None, methodology: Methodology | None = None) -> MCPServer:
    m = methodology or default_methodology()
    s: SkillStore = store or _UnconfiguredStore()
    mcp: MCPServer = MCPServer("skills-generator", instructions=m.mcp.server_instructions.strip())
    read_only = ToolAnnotations(read_only_hint=True, open_world_hint=False)
    threshold = float(m.search.get("no_match_threshold", 0.35))
    default_k = int(m.search.get("default_top_k", 5))

    @mcp.tool(description=m.tool_description("find_skills"), annotations=read_only)
    def find_skills(task: str, top_k: int | None = None, node_code: str | None = None) -> dict[str, Any]:
        cards = s.search(task, top_k=top_k or default_k, node_code=node_code)
        confident = [c for c in cards if c.score >= threshold]
        if not confident:
            return {"status": "no_confident_match", "hint": "use browse_taxonomy", "results": []}
        return {"status": "ok", "results": [c.model_dump(mode="json") for c in confident]}

    @mcp.tool(description=m.tool_description("browse_taxonomy"), annotations=read_only)
    def browse_taxonomy(node_code: str | None = None) -> dict[str, Any]:
        return {"nodes": [n.model_dump() for n in s.children(node_code)]}

    @mcp.tool(description=m.tool_description("get_skill"), annotations=read_only)
    def get_skill(
        skill_code: str,
        sections: list[str] | None = None,
        version: str | None = None,
        format: Literal["md", "json"] = "md",
    ) -> dict[str, Any]:
        doc = s.get(skill_code, version)
        if doc is None:
            return {"status": "not_found", "hint": "use find_skills"}
        wanted = sections or DEFAULT_SECTIONS
        if format == "json":
            els = [e.model_dump(mode="json") for e in doc.elements if e.section.value in wanted]
            return {"status": "ok", "code": doc.code, "version": doc.version, "elements": els}
        md = render_skill_md(doc, m, sections=wanted)
        return {"status": "ok", "code": doc.code, "version": doc.version, "content": md}

    @mcp.tool(description=m.tool_description("get_applicable_rules"), annotations=read_only)
    def get_applicable_rules(skill_code: str, facts: dict[str, Any]) -> dict[str, Any]:
        doc = s.get(skill_code)
        if doc is None:
            return {"status": "not_found"}
        results = applicable_rules(doc.elements, facts)
        return {"status": "ok", "version": doc.version, "rules": [r.model_dump() for r in results]}

    @mcp.tool(description=m.tool_description("get_changes"), annotations=read_only)
    def get_changes(since: datetime) -> dict[str, Any]:
        return {"changes": [c.model_dump(mode="json") for c in s.changed_since(since)]}

    @mcp.tool(description=m.tool_description("report_skill_outcome"))
    def report_skill_outcome(
        skill_code: str, version: str, outcome: Outcome, missing_info: str = "", notes: str = ""
    ) -> dict[str, str]:
        # TODO(M3): persist SkillOutcome with profile id from the request context
        return {"status": "recorded"}

    # TODO(M1-M3): resolve_term, get_skill_resource, get_process_context, get_sources,
    # propose_skill_change, resource skill://{code}@{version}, prompt execute_skill.

    return mcp


def run_stdio() -> None:
    build_server().run(transport="stdio")
