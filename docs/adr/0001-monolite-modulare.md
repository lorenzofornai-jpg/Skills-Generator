# ADR 0001 — Monolite modulare

**Stato**: accettata · 2026-12-01

## Contesto
L'APP deve essere distribuita sia in SaaS multi-tenant sia on-premise, ed è sviluppata da un team piccolo.

## Decisione
Un solo pacchetto Python (`skillsgen`) diviso in moduli con confini espliciti; la stessa immagine esegue API,
server MCP e worker. Postgres è l'unico database (pgvector, ltree, full-text, coda dei job).

## Conseguenze
- Distribuzione semplice (Docker Compose o Helm), pochi componenti da gestire on-premise.
- I moduli potranno diventare servizi separati se il carico lo richiederà.
- Neo4j e Temporal restano opzioni future, da introdurre con una nuova ADR.
