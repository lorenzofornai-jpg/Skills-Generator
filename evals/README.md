# Eval suite

Base del ciclo di auto-miglioramento (ADR 0003): ogni proposta di nuova metodologia viene confrontata con
quella attiva su questi dataset prima dell'approvazione umana.

| Dataset | Cosa misura |
|---|---|
| `retrieval/` | richieste di agenti con la skill attesa → recall@k, MRR, tasso di `no_confident_match` |
| `extraction/` | brani annotati con gli elementi attesi → precisione e richiamo dell'estrazione |
| `dedup/` | coppie di elementi con la classe corretta (identico, riformulato, modificato…) |
| `rules/` | casi con fatti e regole attese → correttezza di `get_applicable_rules` |
| `agent_scenarios/` | compiti end-to-end eseguiti da Claude come agente simulato via MCP → successo, token consumati |

I test che chiamano un LLM reale stanno qui, non in `backend/tests/`.
