from types import SimpleNamespace

from skillsgen.mcp.snippets import snippets


def test_snippets_follow_the_interface_language():
    profile = SimpleNamespace(name="Acquisti", auth_type="oauth", oauth_client_id="c1", platform="claude")
    it = snippets(profile, "https://x/mcp", "https://idp", "it")  # type: ignore[arg-type]
    en = snippets(profile, "https://x/mcp", "https://idp", "en")  # type: ignore[arg-type]
    assert it[0]["title"].endswith("connettore personalizzato") and en[0]["title"].endswith(
        "custom connector"
    )
    assert "(c1)" in en[0]["notes"] and en[0]["content"].startswith("MCP server URL")
    # every Italian text has an English version (none left untranslated)
    assert not any("Impostazioni" in s["notes"] or "Collega" in s["notes"] for s in en)
