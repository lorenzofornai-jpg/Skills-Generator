import json
from uuid import uuid4

import httpx

from skillsgen.domain.models import McpProfile
from skillsgen.llm import HashingEmbedder, cosine
from skillsgen.llm.embeddings import VoyageEmbedder
from skillsgen.mcp.profiles import KEY_PREFIX, effective_tools, hash_key, issue_api_key, to_context
from skillsgen.mcp.snippets import snippets


def _profile(**kw) -> McpProfile:
    base = dict(
        id=uuid4(), tenant_id=uuid4(), name="Agente acquisti", platform="n8n", auth_type="api_key",
        enabled_tools=[], allow_proposals=False, include_drafts=False, scope_node_codes=[], rate_limit_per_min=60,
    )  # fmt: skip
    return McpProfile(**(base | kw))


def test_api_keys_are_random_and_only_hashed():
    key, prefix, digest = issue_api_key()
    assert key.startswith(KEY_PREFIX) and len(key) > 40 and prefix == key[:12]
    assert digest == hash_key(key) and key not in digest
    assert issue_api_key()[0] != key


def test_effective_tools_follow_platform_and_proposals(methodology):
    p = _profile(platform="chatgpt")
    assert {"search", "fetch"} <= set(effective_tools(p, methodology))
    ctx = to_context(_profile(allow_proposals=True), methodology)
    assert ctx.allows("propose_skill_change") and ctx.allows("find_skills") and not ctx.allows("search")
    locked = to_context(_profile(enabled_tools=["propose_skill_change", "get_skill"]), methodology)
    assert not locked.allows("propose_skill_change")  # write tools need allow_proposals too


def test_snippets_put_own_platform_first_and_never_contain_a_key():
    items = snippets(
        _profile(name="Agente contabilità"), "https://skills.example/mcp", "https://idp/realms/x"
    )
    assert items[0]["target"] == "n8n"
    joined = json.dumps(items)
    assert "{{API_KEY}}" in joined and "skg_" not in joined
    assert "skills-agente-contabilita" in joined
    oauth = snippets(
        _profile(auth_type="oauth", platform="claude", oauth_client_id="c1"), "https://s/mcp", "https://idp"
    )
    assert oauth[0]["target"] == "claude" and "{{API_KEY}}" not in json.dumps(oauth)


def test_hashing_embedder_is_normalized_and_lexical():
    e = HashingEmbedder(256)
    a, b, c = e.embed(["cambio IBAN fornitore", "modifica IBAN del fornitore", "entrata merci magazzino"])
    assert abs(cosine(a, a) - 1) < 1e-9
    assert cosine(a, b) > cosine(a, c)


def test_voyage_embedder_request_shape():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(json.loads(request.content))
        n = len(seen["input"])
        return httpx.Response(200, json={"data": [{"index": i, "embedding": [3.0, 4.0]} for i in range(n)]})

    e = VoyageEmbedder("k", "voyage-3.5", dim=2, client=httpx.Client(transport=httpx.MockTransport(handler)))
    out = e.embed(["a", "b"], input_type="query")
    assert seen["input_type"] == "query" and seen["output_dimension"] == 2
    assert out == [[0.6, 0.8], [0.6, 0.8]]
