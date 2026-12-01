# ADR 0004 — Autenticazione e profili MCP

**Stato**: accettata · 2026-12-01

## Contesto
L'endpoint MCP deve servire piattaforme diverse (Claude.ai, Claude Code, ChatGPT, Copilot Studio, n8n, host
LLaMA), ciascuna con un perimetro di processi, un insieme di tool e permessi propri, in installazioni
multi-tenant e on-premise.

## Decisione
- Un **profilo MCP** per piattaforma/uso: credenziale, rami della tassonomia visibili, tool abilitati
  (predefiniti per piattaforma nella metodologia), bozze sì/no, proposte sì/no, limite di richieste.
- Due credenziali: **chiave API** (`Authorization: Bearer skg_…`, salvata solo come SHA-256 e mostrata una volta)
  e **OAuth 2.1** con l'identity provider aziendale (Keycloak incluso): token JWT verificato via JWKS, issuer e
  audience controllati; il client id (`azp`) seleziona il profilo, il claim del tenant deve corrispondere.
- Le richieste non autenticate ricevono `401` con `WWW-Authenticate: Bearer resource_metadata=…` e il server
  pubblica `/.well-known/oauth-protected-resource` (RFC 9728): è il meccanismo con cui i client MCP scoprono
  il server di autorizzazione.
- La tabella `mcp_credential` (hash delle chiavi, client id) è **l'unica senza Row Level Security**: serve a
  trovare il tenant prima che esista un contesto tenant, e non contiene contenuti.
- Il filtro dei tool e il perimetro sono applicati da un middleware MCP lato server, non dal client:
  un tool non abilitato non compare in `tools/list` e una chiamata diretta viene rifiutata.
- Ogni chiamata è registrata (`tool_call_log`): le ricerche senza risultato sono le *lacune di copertura*.

## Conseguenze
- Revoca immediata: disattivare un profilo o rigenerare la chiave elimina le credenziali.
- Il rate limit è in memoria nel processo API: con più repliche va spostato su Redis o sul gateway.
- La registrazione dinamica dei client OAuth (richiesta da alcuni client MCP) è delegata all'identity provider.
