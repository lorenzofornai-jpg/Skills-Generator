import json

import pytest

from skillsgen.mcp.server import build_server
from tests.fakes.store import InMemorySkillStore


def _payload(result) -> dict:
    assert not result.is_error, result
    return json.loads(result.content[0].text)


@pytest.fixture
def server(invoice_skill, methodology):
    return build_server(InMemorySkillStore([invoice_skill]), methodology)


async def test_tool_descriptions_come_from_methodology(server, methodology):
    tools = {t.name: t for t in await server.list_tools()}
    assert {"find_skills", "get_skill", "get_applicable_rules", "get_changes"} <= set(tools)
    assert tools["find_skills"].description == methodology.tool_description("find_skills")


async def test_find_skills_and_no_match(server):
    hit = _payload(await server.call_tool("find_skills", {"task": "approvare fattura fornitore"}))
    assert hit["status"] == "ok"
    assert hit["results"][0]["code"] == "SK-0142"
    miss = _payload(await server.call_tool("find_skills", {"task": "zzz qqq"}))
    assert miss["status"] == "no_confident_match"


async def test_get_skill_default_sections(server):
    res = _payload(await server.call_tool("get_skill", {"skill_code": "SK-0142"}))
    assert "## Procedura" in res["content"]
    assert "## Risorse" not in res["content"]


async def test_get_applicable_rules(server):
    res = _payload(
        await server.call_tool("get_applicable_rules", {"skill_code": "SK-0142", "facts": {"importo": 62000}})
    )
    statuses = {r["key"]: r["status"] for r in res["rules"]}
    assert statuses["R1"] == "applies"
    assert statuses["R2"] == "missing_facts"
