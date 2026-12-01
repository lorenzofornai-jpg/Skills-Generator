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


def snippets(profile: McpProfile, url: str, issuer: str) -> list[dict[str, Any]]:
    name = _server_name(profile)
    oauth = profile.auth_type == "oauth"
    auth_header = {"Authorization": f"Bearer {KEY}"}
    out: list[dict[str, Any]] = []

    if oauth:
        out.append(
            {
                "target": "claude",
                "title": "Claude.ai / Claude Desktop — connettore personalizzato",
                "format": "text",
                "content": f"URL del server MCP: {url}\nAutorizzazione: OAuth ({issuer})",
                "notes": "Impostazioni → Connettori → Aggiungi connettore personalizzato, incolla l'URL e "
                "completa il login. Il client OAuth registrato nell'identity provider deve corrispondere "
                f"al client id del profilo ({profile.oauth_client_id or 'da configurare'}).",
            }
        )
        out.append(
            {
                "target": "chatgpt",
                "title": "ChatGPT — connettore MCP",
                "format": "text",
                "content": f"URL: {url}\nAutenticazione: OAuth",
                "notes": "Impostazioni → Connettori (modalità sviluppatore) → crea connettore con l'URL. "
                "Per la ricerca approfondita il profilo espone i tool search e fetch.",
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
            "notes": "Con OAuth, Claude Code apre il browser per il login al primo utilizzo (/mcp).",
        }
    )
    out.append(
        {
            "target": "claude_desktop",
            "title": "Client con configurazione JSON (mcpServers)",
            "format": "json",
            "content": json.dumps(
                {
                    "mcpServers": {
                        name: {"type": "http", "url": url, **({} if oauth else {"headers": auth_header})}
                    }
                },
                indent=2,
            ),
            "notes": "Formato usato da molti client MCP (Claude Desktop tramite mcp-remote, Cursor, VS Code…): "
            "verifica il nome dei campi nella documentazione del client.",
        }
    )
    if not oauth:
        out.append(
            {
                "target": "n8n",
                "title": "n8n — nodo MCP Client Tool",
                "format": "text",
                "content": f"Endpoint: {url}\nServer Transport: HTTP Streamable\n"
                f"Authentication: Bearer Auth → token {KEY}",
                "notes": "Collega il nodo a un AI Agent. Con get_changes puoi tenere una cache locale delle skills.",
            }
        )
        out.append(
            {
                "target": "copilot_studio",
                "title": "Microsoft Copilot Studio",
                "format": "text",
                "content": f"Server URL: {url}\nAuthentication: API key — header Authorization, "
                f"valore: Bearer {KEY}",
                "notes": "Agente → Strumenti → Aggiungi strumento → Model Context Protocol. Copilot Studio "
                "supporta il trasporto Streamable HTTP.",
            }
        )
    out.append(
        {
            "target": "llama",
            "title": "LLaMA e altri modelli (Python, langchain-mcp-adapters)",
            "format": "python",
            "content": "from langchain_mcp_adapters.client import MultiServerMCPClient\n\n"
            "client = MultiServerMCPClient({\n"
            f'    "{name}": {{\n'
            f'        "transport": "streamable_http",\n'
            f'        "url": "{url}",\n'
            + ("" if oauth else f'        "headers": {{"Authorization": "Bearer {KEY}"}},\n')
            + "    }\n})\n"
            "tools = await client.get_tools()  # da passare a un agente con il modello LLaMA (es. via Ollama)",
            "notes": "Llama Stack e altri host MCP accettano gli stessi parametri: URL e header di autorizzazione.",
        }
    )
    # the profile's own platform first
    preferred = {"claude": "claude", "claude_code": "claude_code", "chatgpt": "chatgpt", "n8n": "n8n",
                 "copilot_studio": "copilot_studio", "llama": "llama"}.get(profile.platform)  # fmt: skip
    return sorted(out, key=lambda sn: sn["target"] != preferred)
