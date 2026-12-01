# CLAUDE.md — convenzioni per sviluppare Skills Generator

Leggi `docs/architecture.md` e `docs/data-model.md` prima di modifiche strutturali.

## Lingua
- Codice, identificatori, commit message: **inglese**.
- Documentazione (`docs/`, README, ADR) e testi UI: **italiano**.

## Architettura
- Monolite modulare: un solo pacchetto `skillsgen`, moduli in `backend/src/skillsgen/<modulo>`.
- Un modulo espone la sua interfaccia pubblica in `__init__.py` o `service.py`; gli altri moduli non importano
  file interni di un modulo diverso.
- `domain/` contiene ORM (`models.py`) e schemi Pydantic (`schemas.py`): è l'unica fonte del modello dati,
  riusata da API REST, tool MCP e output strutturati dell'LLM.
- Nessun modulo scrive su tassonomia o skills fuori da `changesets/`: ogni modifica è un'`Operation`.

## Regole non negoziabili
1. Gli ID di nodi e skills sono stabili: rinomina → alias, unione → `merged_into_id` (redirect), mai cancellazioni fisiche.
2. Un campo o elemento con `locked = true` non viene mai sovrascritto da processi automatici: si crea una
   operazione di tipo suggerimento.
3. Ogni elemento generato registra le fonti (`ElementSource`) e la `methodology_version`.
4. Prompt, soglie, schemi di sezione e descrizioni dei tool MCP si leggono dal registro (`methodology/`),
   mai cablati nel codice.
5. Tutte le tabelle di dominio hanno `tenant_id`; ogni query passa dal contesto tenant.

## Comandi
```bash
cd backend
ruff check . && ruff format --check .
mypy src
pytest
alembic revision --autogenerate -m "..."   # richiede Postgres attivo
```

## Test
- Unit test senza rete né LLM: usa i fake in `tests/fakes/`.
- I test che chiamano un LLM reale stanno in `evals/`, non in `tests/`.
