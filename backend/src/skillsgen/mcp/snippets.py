"""Connection snippets per platform. `{{API_KEY}}` is replaced by the UI with the key shown at creation.

Platform UIs and config formats change often: the notes point users to verify against current docs.
"""

import json
from typing import Any

from skillsgen.domain.models import McpProfile
from skillsgen.skills import slugify

KEY = "{{API_KEY}}"


def _server_name(profile: McpProfile) -> str:
    return "skills-" + slugify(profile.name)


_EN = {
    "Claude.ai / Claude Desktop — connettore personalizzato": "Claude.ai / Claude Desktop — custom connector",
    "URL del server MCP": "MCP server URL",
    "Autorizzazione": "Authorization",
    "Autenticazione": "Authentication",
    "da configurare": "to be configured",
    "Impostazioni → Connettori → Aggiungi connettore personalizzato, incolla l'URL e completa il login. Il "
    "client OAuth registrato nell'identity provider deve corrispondere al client id del profilo ({client}).": (
        "Settings → Connectors → Add custom connector, paste the URL and complete the login. The OAuth client "
        "registered in the identity provider must match the profile's client id ({client})."
    ),
    "ChatGPT — connettore MCP": "ChatGPT — MCP connector",
    "Impostazioni → Connettori (modalità sviluppatore) → crea connettore con l'URL. Per la ricerca approfondita "
    "il profilo espone i tool search e fetch.": (
        "Settings → Connectors (developer mode) → create a connector with the URL. For deep research the profile "
        "exposes the search and fetch tools."
    ),
    "Con OAuth, Claude Code apre il browser per il login al primo utilizzo (/mcp).": (
        "With OAuth, Claude Code opens the browser to log in on first use (/mcp)."
    ),
    "Client con configurazione JSON (mcpServers)": "Clients configured with JSON (mcpServers)",
    "Formato usato da molti client MCP (Claude Desktop tramite mcp-remote, Cursor, VS Code…): verifica il nome "
    "dei campi nella documentazione del client.": (
        "Format used by many MCP clients (Claude Desktop through mcp-remote, Cursor, VS Code…): check the field "
        "names in the client's documentation."
    ),
    "n8n — nodo MCP Client Tool": "n8n — MCP Client Tool node",
    "Collega il nodo a un AI Agent. Con get_changes puoi tenere una cache locale delle skills.": (
        "Connect the node to an AI Agent. With get_changes you can keep a local cache of the skills."
    ),
    "Agente → Strumenti → Aggiungi strumento → Model Context Protocol. Copilot Studio supporta il trasporto "
    "Streamable HTTP.": (
        "Agent → Tools → Add a tool → Model Context Protocol. Copilot Studio supports the Streamable HTTP transport."
    ),
    "LLaMA e altri modelli (Python, langchain-mcp-adapters)": "LLaMA and other models (Python, langchain-mcp-adapters)",
    "da passare a un agente con il modello LLaMA (es. via Ollama)": "to give to an agent running LLaMA (e.g. via Ollama)",
    "Llama Stack e altri host MCP accettano gli stessi parametri: URL e header di autorizzazione.": (
        "Llama Stack and other MCP hosts take the same parameters: URL and authorization header."
    ),
}


def snippets(profile: McpProfile, url: str, issuer: str, lang: str = "it") -> list[dict[str, Any]]:
    """Connection instructions per platform, in the interface language (it or en)."""

    def _(text: str) -> str:
        return _EN.get(text, text) if lang == "en" else text

    name = _server_name(profile)
    oauth = profile.auth_type == "oauth"
    auth_header = {"Authorization": f"Bearer {KEY}"}
    out: list[dict[str, Any]] = []

    if oauth:
        out.append(
            {
                "target": "claude",
                "title": _("Claude.ai / Claude Desktop — connettore personalizzato"),
                "format": "text",
                "content": f"{_('URL del server MCP')}: {url}\n{_('Autorizzazione')}: OAuth ({issuer})",
                "notes": _(
                    "Impostazioni → Connettori → Aggiungi connettore personalizzato, incolla l'URL e completa il "
                    "login. Il client OAuth registrato nell'identity provider deve corrispondere al client id del "
                    "profilo ({client})."
                ).format(client=profile.oauth_client_id or _("da configurare")),
            }
        )
        out.append(
            {
                "target": "chatgpt",
                "title": _("ChatGPT — connettore MCP"),
                "format": "text",
                "content": f"URL: {url}\n{_('Autenticazione')}: OAuth",
                "notes": _(
                    "Impostazioni → Connettori (modalità sviluppatore) → crea connettore con l'URL. Per la ricerca "
                    "approfondita il profilo espone i tool search e fetch."
                ),
            }
        )
    out.append(
        {
            "target": "claude_code",
            "title": "Claude Code",
            "format": "shell",
            "content": f'claude mcp add --transport http {name} {url} --header "Authorization: Bearer {KEY}"'
            if not oauth
            else f"claude mcp add --transport http {name} {url}",
            "notes": _("Con OAuth, Claude Code apre il browser per il login al primo utilizzo (/mcp)."),
        }
    )
    out.append(
        {
            "target": "claude_desktop",
            "title": _("Client con configurazione JSON (mcpServers)"),
            "format": "json",
            "content": json.dumps(
                {
                    "mcpServers": {
                        name: {"type": "http", "url": url, **({} if oauth else {"headers": auth_header})}
                    }
                },
                indent=2,
            ),
            "notes": _(
                "Formato usato da molti client MCP (Claude Desktop tramite mcp-remote, Cursor, VS Code…): verifica "
                "il nome dei campi nella documentazione del client."
            ),
        }
    )
    if not oauth:
        out.append(
            {
                "target": "n8n",
                "title": _("n8n — nodo MCP Client Tool"),
                "format": "text",
                "content": f"Endpoint: {url}\nServer Transport: HTTP Streamable\n"
                f"Authentication: Bearer Auth → token {KEY}",
                "notes": _(
                    "Collega il nodo a un AI Agent. Con get_changes puoi tenere una cache locale delle skills."
                ),
            }
        )
        out.append(
            {
                "target": "copilot_studio",
                "title": "Microsoft Copilot Studio",
                "format": "text",
                "content": f"Server URL: {url}\nAuthentication: API key — header Authorization, "
                f"valore: Bearer {KEY}",
                "notes": _(
                    "Agente → Strumenti → Aggiungi strumento → Model Context Protocol. Copilot Studio supporta il "
                    "trasporto Streamable HTTP."
                ),
            }
        )
    out.append(
        {
            "target": "llama",
            "title": _("LLaMA e altri modelli (Python, langchain-mcp-adapters)"),
            "format": "python",
            "content": "from langchain_mcp_adapters.client import MultiServerMCPClient\n\n"
            "client = MultiServerMCPClient({\n"
            f'    "{name}": {{\n'
            f'        "transport": "streamable_http",\n'
            f'        "url": "{url}",\n'
            + ("" if oauth else f'        "headers": {{"Authorization": "Bearer {KEY}"}},\n')
            + "    }\n})\n"
            f"tools = await client.get_tools()  # {_('da passare a un agente con il modello LLaMA (es. via Ollama)')}",
            "notes": _(
                "Llama Stack e altri host MCP accettano gli stessi parametri: URL e header di autorizzazione."
            ),
        }
    )
    # the profile's own platform first
    preferred = {"claude": "claude", "claude_code": "claude_code", "chatgpt": "chatgpt", "n8n": "n8n",
                 "copilot_studio": "copilot_studio", "llama": "llama"}.get(profile.platform)  # fmt: skip
    return sorted(out, key=lambda sn: sn["target"] != preferred)
