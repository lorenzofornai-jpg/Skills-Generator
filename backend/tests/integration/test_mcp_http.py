"""M3 end-to-end over real HTTP: profiles, API keys, OAuth JWT, scope, tool filtering, proposals, telemetry,
hybrid search. Runs uvicorn in a thread and talks to it with the official MCP client."""

import json
import os
import socket
import threading
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

import httpx
import jwt
import pytest
import uvicorn
from cryptography.hazmat.primitives.asymmetric import rsa
from mcp import ClientSession
from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client
from mcp.shared.exceptions import MCPError
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from skillsgen.api.deps import get_session_factory, get_tenant_id
from skillsgen.api.main import app, mcp_runtime
from skillsgen.changesets import apply_changeset
from skillsgen.extraction import GoldenExtractor
from skillsgen.llm import HashingEmbedder
from skillsgen.mcp.auth import JwtVerifier
from skillsgen.mcp.backend import PostgresBackend
from skillsgen.search import PostgresSkillStore, refresh_embeddings
from skillsgen.skills import mapping_meta_writer
from skillsgen.workers.pipeline import ingest
from tests.conftest import GOLDEN, SAMPLES

DB_URL = os.environ.get("SKILLSGEN_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="SKILLSGEN_TEST_DATABASE_URL not set")
ISSUER, AUDIENCE = "https://idp.example.test/realms/acme", "skills-generator"


class _Jwks:
    def __init__(self, key):
        self.key = key

    def get_signing_key_from_jwt(self, token):
        return self


@pytest.fixture(scope="module")
def env():
    engine = create_engine(DB_URL)  # type: ignore[arg-type]
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    tenant = uuid.uuid4()

    @contextmanager
    def tenant_session(tid=tenant) -> Iterator[Session]:
        with factory() as s, s.begin():
            s.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(tid)})
            yield s

    @contextmanager
    def plain_session() -> Iterator[Session]:
        with factory() as s:
            yield s

    from skillsgen.methodology import default_methodology

    m = default_methodology()
    for doc, golden in [
        ("SOP-SUP-001_rev1.2.md", "SOP-SUP-001_rev1.2.yaml"),
        ("POL-PROC-001_rev2.0.md", "POL-PROC-001_rev2.0.yaml"),
    ]:
        g = GoldenExtractor(GOLDEN / golden)
        with tenant_session() as s:
            r = ingest(s, tenant, (SAMPLES / doc).read_text(), doc, g, m, mapping_meta_writer(g.metadata))
            apply_changeset(s, r.changeset, m, approve_all=True)

    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    verifier = JwtVerifier(ISSUER, AUDIENCE, jwks_client=_Jwks(private.public_key()))
    mcp_runtime.backend_factory = lambda meth: PostgresBackend(
        meth,
        plain_session=plain_session,
        tenant_session_factory=lambda tid: tenant_session(tid),
        verifier=verifier,
    )
    app.dependency_overrides[get_session_factory] = lambda: tenant_session
    app.dependency_overrides[get_tenant_id] = lambda: tenant

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.05)
    yield {
        "base": f"http://127.0.0.1:{port}",
        "tenant": tenant,
        "session": tenant_session,
        "key": private,
        "m": m,
    }
    server.should_exit = True
    thread.join(5)
    mcp_runtime.backend_factory = PostgresBackend
    app.dependency_overrides.clear()
    engine.dispose()


async def _mcp(base: str, headers: dict[str, str], fn):
    async with (
        create_mcp_http_client(headers=headers) as http,
        streamable_http_client(f"{base}/mcp/", http_client=http) as streams,
        ClientSession(streams[0], streams[1]) as session,
    ):
        await session.initialize()
        return await fn(session)


def _data(result) -> dict:
    return json.loads(result.content[0].text)


def _create(env, **body) -> dict:
    r = httpx.post(f"{env['base']}/api/mcp-profiles", json=body)
    assert r.status_code == 201, r.text
    return r.json()


async def test_api_key_profile_scope_and_tools(env):
    created = _create(env, name="n8n acquisti", platform="n8n", scope_node_codes=["P-01"])
    key = created["api_key"]
    assert key.startswith("skg_") and created["profile"]["key_prefix"] == key[:12]

    async def run(s: ClientSession):
        tools = sorted(t.name for t in (await s.list_tools()).tools)
        assert tools == sorted(env["m"].mcp.default_tools("n8n"))
        hit = _data(await s.call_tool("find_skills", {"task": "controllo world-check del nuovo fornitore"}))
        assert hit["status"] == "ok" and hit["results"][0]["code"] == "SK-0001"
        # SK-0004 (Selezionare fornitore) lives under P-03 (Procurement Policy): outside this profile's scope
        outside = _data(await s.call_tool("get_skill", {"skill_code": "SK-0004"}))
        assert outside["status"] == "not_found"
        miss = _data(await s.call_tool("find_skills", {"task": "rimborso spese di trasferta del personale"}))
        assert miss["status"] == "no_confident_match"
        with pytest.raises(MCPError, match="non è abilitato"):
            await s.call_tool("resolve_term", {"term": "KYC"})
        return True

    assert await _mcp(env["base"], {"Authorization": f"Bearer {key}"}, run)

    usage = httpx.get(f"{env['base']}/api/mcp-profiles/{created['profile']['id']}/usage").json()
    assert usage["calls"] == 3 and usage["by_tool"]["find_skills"] == 2
    assert usage["no_match_queries"][0]["query"] == "rimborso spese di trasferta del personale"


async def test_unauthenticated_and_revoked(env):
    r = httpx.post(f"{env['base']}/mcp/", json={"jsonrpc": "2.0", "id": 1, "method": "ping"})
    assert r.status_code == 401
    assert "resource_metadata=" in r.headers["www-authenticate"]
    meta = httpx.get(f"{env['base']}/.well-known/oauth-protected-resource").json()
    assert meta["authorization_servers"]

    created = _create(env, name="da revocare", platform="other")
    httpx.patch(f"{env['base']}/api/mcp-profiles/{created['profile']['id']}", json={"active": False})
    r = httpx.post(f"{env['base']}/mcp/", headers={"Authorization": f"Bearer {created['api_key']}"}, json={})
    assert r.status_code == 401


async def test_chatgpt_profile_search_fetch_and_proposals(env):
    key = _create(env, name="ChatGPT", platform="chatgpt", allow_proposals=True)["api_key"]

    async def run(s: ClientSession):
        names = {t.name for t in (await s.list_tools()).tools}
        assert {"search", "fetch", "propose_skill_change"} <= names
        found = _data(await s.call_tool("search", {"query": "punteggio ESG minimo del fornitore"}))
        assert found["results"][0]["id"] == "SK-0001"
        doc = _data(await s.call_tool("fetch", {"id": "SK-0001"}))
        assert doc["text"].startswith("---\nname: qualificare-nuovo-fornitore")
        ctx = _data(await s.call_tool("get_process_context", {"skill_code": "SK-0001"}))
        assert ctx["process"]["code"] == "P-01" and "Buyer" in ctx["roles"]
        src = _data(await s.call_tool("get_sources", {"skill_code": "SK-0001", "element_keys": ["R3"]}))
        assert src["sources"][0]["document"] == "SOP-SUP-001" and src["sources"][0]["excerpt"]
        proposal = _data(
            await s.call_tool(
                "propose_skill_change",
                {
                    "skill_code": "SK-0001",
                    "change_type": "add",
                    "section": "exceptions",
                    "text": "Fornitore già noto con altra partita IVA: verificare duplicati in anagrafica.",
                    "rationale": "caso emerso durante un onboarding",
                },
            )
        )
        assert proposal["status"] == "submitted"
        outcome = _data(
            await s.call_tool(
                "report_skill_outcome",
                {
                    "skill_code": "SK-0001",
                    "version": "0.1.0",
                    "outcome": "partial",
                    "missing_info": "paese del fornitore",
                },
            )
        )
        assert outcome["status"] == "recorded"
        prompt = await s.get_prompt("execute_skill", {"task": "attivare un fornitore tedesco"})
        assert "attivare un fornitore tedesco" in prompt.messages[0].content.text
        resource = await s.read_resource("skill://SK-0001")
        assert "Qualificare nuovo fornitore" in resource.contents[0].text
        return True

    assert await _mcp(env["base"], {"Authorization": f"Bearer {key}"}, run)
    pending = [
        c
        for c in httpx.get(f"{env['base']}/api/changesets?status=in_review").json()
        if c["origin"] == "mcp_proposal"
    ]
    assert (
        len(pending) == 1
        and pending[0]["created_by"] == "mcp:ChatGPT"
        and pending[0]["counts"]["pending"] == 1
    )


async def test_oauth_token(env):
    client_id = f"claude-connector-{uuid.uuid4().hex[:8]}"  # client ids are unique across tenants
    _create(env, name="Claude.ai", platform="claude", auth_type="oauth", oauth_client_id=client_id)
    dup = httpx.post(
        f"{env['base']}/api/mcp-profiles",
        json={"name": "copia", "auth_type": "oauth", "oauth_client_id": client_id},
    )
    assert dup.status_code == 409

    def token(**overrides):
        claims = {
            "iss": ISSUER,
            "aud": AUDIENCE,
            "azp": client_id,
            "tenant_id": str(env["tenant"]),
            "exp": datetime.now(UTC) + timedelta(minutes=5),
            "sub": "mario",
        } | overrides
        return jwt.encode(claims, env["key"], algorithm="RS256")

    async def run(s: ClientSession):
        return _data(await s.call_tool("find_skills", {"task": "fornitore paese ad alto rischio"}))["status"]

    assert await _mcp(env["base"], {"Authorization": f"Bearer {token()}"}, run) == "ok"
    for bad in (token(aud="other"), token(azp="unknown-client"), token(tenant_id=str(uuid.uuid4()))):
        r = httpx.post(f"{env['base']}/mcp/", headers={"Authorization": f"Bearer {bad}"}, json={})
        assert r.status_code in (401, 403)


def test_hybrid_search_with_embeddings(env):
    embedder = HashingEmbedder()
    with env["session"]() as s:
        n_skills, n_elements = refresh_embeddings(s, embedder)
    assert n_skills >= 4 and n_elements > 20
    store = PostgresSkillStore(env["session"], methodology=env["m"], embedder=embedder)
    hits = store.search("screening sanzioni titolari effettivi", top_k=3)
    assert hits[0].code == "SK-0001" and hits[0].score >= store.no_match_threshold
