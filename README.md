# Skills Generator

Skills Generator trasforma la documentazione aziendale (SOP, manuali operativi, policy, linee guida,
flowchart, repository di processi BPMN/XPDL/ARIS AML, documenti architetturali, metadati di datalake)
in una **tassonomia dei processi** e in **skills editabili** assegnate ai suoi nodi, pronte per essere
usate da LLM e piattaforme agentiche tramite **MCP Server** e API REST.

## Principi

1. **Nessuna scrittura diretta.** Ogni caricamento produce un *changeset* che l'utente rivede e approva.
2. **Struttura dentro, markdown fuori.** Una skill è un insieme di elementi strutturati (passi, regole,
   eccezioni…) con ID stabili, fonti e flag di blocco; il `SKILL.md` è una vista generata.
3. **Tassonomia emergente.** La tassonomia è ricavata dai documenti e si riorganizza a ogni caricamento,
   con ID stabili, alias e redirect.
4. **Le modifiche umane hanno la precedenza.** Un elemento bloccato non viene mai sovrascritto: riceve solo suggerimenti.
5. **Metodologia come configurazione.** Schemi, prompt, soglie e descrizioni dei tool vivono in un registro
   versionato che l'APP migliora periodicamente con Claude, sempre con approvazione umana.

## Architettura in breve

```
Caricamento → Estrazione → Riconciliazione → Revisione umana → Pubblicazione → Esposizione (MCP + REST)
```

Dettagli in [`docs/architecture.md`](docs/architecture.md) e [`docs/data-model.md`](docs/data-model.md).
Le decisioni sono registrate in [`docs/adr/`](docs/adr/).

## Struttura del repo

| Cartella | Contenuto |
|---|---|
| `backend/` | Python 3.12, FastAPI, SQLAlchemy 2, server MCP, worker |
| `frontend/` | React + TypeScript + Vite |
| `methodology/` | metodologia di default (schemi skill, prompt, soglie) in YAML |
| `evals/` | dataset di riferimento e scenari agenti per l'auto-miglioramento |
| `deploy/` | Docker Compose, Helm, Keycloak |
| `docs/` | architettura, modello dati, ADR |

## Avvio rapido (sviluppo)

**Con GitHub Codespaces** basta creare il codespace: `.devcontainer/` installa le dipendenze, compila il
frontend e a ogni avvio accende Postgres e aggiorna lo schema. Poi:

```bash
cd backend && uvicorn skillsgen.api.main:app --host 0.0.0.0
```

In locale:

```bash
cp .env.example .env
docker compose -f deploy/docker-compose.yml up -d postgres minio keycloak

cd backend
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"     # .docx, .pptx, .pdf inclusi; Docling (PDF scansionati) con ".[parsing]"
alembic upgrade head
uvicorn skillsgen.api.main:app --reload
```

### Modello linguistico: Claude o Ollama on-premise

Nella pagina **Impostazioni** si sceglie chi legge i documenti e compone le skills:

- **Claude (Anthropic)**: si inserisce la chiave API, salvata cifrata nel database e mai più mostrata.
  In alternativa vale `SKILLSGEN_ANTHROPIC_API_KEY` nel file `.env`.
- **Ollama on-premise**: un modello open-source sul proprio server, senza chiamate esterne. Si indicano
  l'indirizzo del server e il modello tra quelli installati; "Verifica connessione" controlla entrambi.

```bash
docker compose -f deploy/docker-compose.yml --profile ollama up -d ollama
docker compose -f deploy/docker-compose.yml exec ollama ollama pull qwen2.5:7b
```

Senza GPU un modello da 7–8 miliardi di parametri impiega minuti per ogni brano: va bene per valutarne la
qualità, non per l'uso quotidiano. La scelta vale per tutto il tenant dal caricamento successivo.

### Tassonomia

Il primo livello lo definisce l'utente nella pagina **Tassonomia** (proposta standard: Processi core,
di supporto, di governo, distinti per cliente finale). Ogni documento caricato diventa un processo sotto il
dominio più adatto; se ha molte attività, l'app propone dei sottoprocessi, ciascuno con una skill composita.
Tutto passa dalla Revisione. Un nodo si può spostare con tutto il suo ramo sotto un altro padre (pannello del
nodo, «Sposta»): gli ID restano, i codici si ricalcolano e i vecchi codici restano validi come alias.
Nodi e skills si possono eliminare (pannello del nodo, «Elimina nodo»; editor della skill, «Elimina skill»):
l'eliminazione non cancella nulla dal database. Il ramo e le sue skills spariscono da elenchi, ricerca, agenti
ed export, lo storico resta e i codici non vengono riassegnati; le skill composite che richiamavano una skill
eliminata perdono quel passo con una nuova versione. Un nuovo caricamento dello stesso documento può
riproporre in revisione ciò che era stato eliminato.
Nell'editor di una skill, «Uso da parte degli agenti» dice se la skill serve a eseguire il compito, a
validare l'azione o a validare l'output; la scheda «Prompt per piattaforma» propone il testo da aggiungere
alle istruzioni dell'agente per Copilot Studio, n8n e Claude. Il prompt dell'agente intero sta nella pagina
del profilo MCP. Le bozze nascono dai modelli in `methodology/prompts/platforms/`; il testo modificato
resta tuo e bloccato.

L'AI Engineer può anche creare a mano processi, sottoprocessi e skills (pannello del nodo, «Aggiungi»;
pagina Skills, «Nuova skill»). Una skill creata a mano nasce vuota (procedurale, decisionale o di riferimento)
e si completa nell'editor; nomi, titoli e descrizioni scritti a mano restano bloccati.

### Caricare un documento (CLI)

```bash
# Con Claude (SKILLSGEN_ANTHROPIC_API_KEY impostata): proposta in revisione, nulla è pubblicato
skillsgen ingest ../samples/documents/SOP-SUP-001_rev1.2.md
skillsgen approve <changeset-id>          # approvazione umana → skills pubblicate (versione + snapshot)

# Senza LLM, con un'estrazione di riferimento; --dry-run non usa il database
skillsgen ingest ../samples/documents/SOP-SUP-001_rev1.2.md \
  --golden ../evals/extraction/golden/SOP-SUP-001_rev1.2.yaml --dry-run --out /tmp/skills

skillsgen export skills.zip               # skills pubblicate in formato Agent Skills
```

- API REST: `http://localhost:8000/docs`
- MCP (Streamable HTTP): `http://localhost:8000/mcp` — richiede un profilo: crealo in **Profili MCP**,
  che mostra la chiave (una sola volta) e i comandi di collegamento per ogni piattaforma
- MCP (stdio, client locali): `skillsgen-mcp` (con `SKILLSGEN_MCP_API_KEY` usa un profilo, senza serve il
  tenant predefinito in sola lettura)

### Ricerca semantica

```bash
SKILLSGEN_EMBEDDING_PROVIDER=voyage   # oppure openai, local (sentence-transformers), hashing (solo test)
SKILLSGEN_EMBEDDING_API_KEY=...
skillsgen reindex            # calcola gli embeddings mancanti; --rebuild dopo un cambio di modello
```

```bash
cd frontend && npm install && npm run dev      # sviluppo: http://localhost:5173 (proxy verso :8000)
npm run build                                  # produzione: servito da FastAPI su http://localhost:8000
```

Ogni modifica fatta dall'interfaccia è un changeset di origine `user`, già approvato dal suo autore: crea una
nuova versione della skill e **blocca** l'elemento modificato, che i caricamenti successivi non sovrascriveranno
(riceverà solo suggerimenti). Il lucchetto nell'editor sblocca o blocca un elemento.

## Milestone

- **M1** caricamento documenti → estrazione → skill generata → editor
  - ✅ pipeline backend: identità e versioni dei documenti, chunking con locator, diff tra versioni, estrazione
    con Claude (output strutturato), composizione delle skills, tassonomia iniziale, changeset, approvazione,
    pubblicazione con snapshot, store Postgres per MCP, export Agent Skills, CLI
  - ✅ API REST e interfaccia: caricamento con avanzamento, revisione per operazione (approva / respingi, per
    gruppo o per rischio), tassonomia con rinomina (alias), editor delle skills per sezioni ed elementi con
    blocco, fonti, condizioni delle regole, storico delle versioni, vista SKILL.md, export
- **M2** ✅ riconciliazione per elemento: identico / riformulato / modificato / conflitto / obsoleto, nuove
  versioni dei documenti (fonti spostate, elementi rimossi), conflitti tra fonti con gerarchia di autorevolezza
  e scelta in revisione, suggerimenti per gli elementi bloccati
- **M3** ✅ server MCP con profili per piattaforma (Claude.ai, Claude Code, ChatGPT, Copilot Studio, n8n, LLaMA):
  chiavi API e OAuth 2.1 (RFC 9728), perimetro di tassonomia, tool per profilo, proposte degli agenti in
  revisione, telemetria e lacune di copertura, ricerca ibrida con embeddings (Voyage, OpenAI, locale)
- **M4** tassonomia emergente completa e auto-miglioramento
- **M5** (in disegno) pubblicazione e validazione agentica: [ADR 0008](docs/adr/0008-pubblicazione-e-validazione-agentica.md)
- **M6** (da pianificare) distribuzione on-premise per i clienti: vedi [docs/roadmap.md](docs/roadmap.md)

### Utenti e ruoli

Al primo avvio l'app chiede di creare l'**amministratore**, che ha tutti i ruoli. Dalla pagina **Utenti**
l'amministratore crea gli altri account e assegna i ruoli:

- **AI Engineer**: carica documenti, decide in Revisione, modifica tassonomia e skills (e ne proporrà la
  pubblicazione);
- **AI Approver**: approverà o respingerà le pubblicazioni;
- **Amministratore**: impostazioni, modello linguistico, profili MCP, utenti.

Chiunque abbia un account legge tutto; senza il ruolo giusto le modifiche rispondono «Serve il ruolo …».
Le password sono salvate con scrypt; la sessione è un cookie firmato (12 ore, `SKILLSGEN_SESSION_HOURS`).
Finché non esiste un utente, chiunque raggiunga l'app può creare l'amministratore: non esporre l'app in
rete prima del primo accesso. `SKILLSGEN_AUTH_MODE=off` disattiva il login (solo test e dimostrazioni).

### Lingua dell'interfaccia

L'interfaccia è in italiano o in inglese: si sceglie in alto a destra (IT / EN) e la scelta resta nel
browser. La lingua dei contenuti (skills, motivazioni scritte dal modello) è invece quella della metodologia
(`extraction.output_language`), uguale per tutti gli utenti, perché gli agenti leggono le skills in una sola
lingua.
