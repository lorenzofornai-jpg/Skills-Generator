# ADR 0002 — Struttura dentro, markdown fuori

**Stato**: accettata · 2026-12-01

## Contesto
Le skills devono essere riconciliate a ogni caricamento, editabili dall'utente e leggibili parzialmente dagli agenti.

## Decisione
Una skill è salvata come insieme di `SkillElement` con ID stabile, fonti, flag `locked` e confidenza.
Il `SKILL.md` (compatibile con il formato Agent Skills) e la vista JSON sono generati dal renderer.

## Conseguenze
- Riconciliazione elemento per elemento; modifiche umane protette a livello di riga.
- I tool MCP possono restituire solo alcune sezioni.
- L'editor deve lavorare per sezioni ed elementi, non su un testo libero.
