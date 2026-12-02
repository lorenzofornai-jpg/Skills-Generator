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

## Avvio rapido (Docker)

Serve solo [Docker Desktop](https://www.docker.com/products/docker-desktop/).

```bash
git clone https://github.com/lorenzofornai-jpg/Skills-Generator.git
cd Skills-Generator
cp .env.example .env          # poi inserisci SKILLSGEN_ANTHROPIC_API_KEY nel file .env
docker compose -f deploy/docker-compose.yml up -d --build
```

Apri **http://localhost:8000**. Il primo avvio impiega qualche minuto (costruzione delle immagini); il database
viene creato e aggiornato automaticamente a ogni avvio.

- Log: `docker compose -f deploy/docker-compose.yml logs -f app`
- Fermare: `docker compose -f deploy/docker-compose.yml down` (i dati restano nel volume `pgdata`)
- Aggiornare dopo un `git pull`: ripeti il comando `up -d --build`

## Avvio per sviluppo (senza Docker per l'APP)

```bash
cp .env.example .env
docker compose -f deploy/docker-compose.yml up -d postgres

cd backend
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
alembic upgrade head
uvicorn skillsgen.api.main:app --reload
```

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
