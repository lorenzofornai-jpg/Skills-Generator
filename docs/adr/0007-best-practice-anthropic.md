# ADR 0007 — Best practice di Anthropic per le skills

**Stato:** accettato (metodologia 1.7.0)

## Contesto

Anthropic pubblica una guida alla scrittura delle skills (Skill authoring best practices). La guida cambia nel
tempo e le skills generate devono seguirla: sono lette da agenti che scelgono la skill dalla descrizione.

## Decisione

- Le regole verificabili della guida stanno nella metodologia, blocco `best_practices`: limiti di nome e
  descrizione, parole riservate, terza persona, "cosa fa e quando usarla", 500 righe, almeno 3 frasi di test,
  contenuti legati a date. Ogni nuova skill è controllata (`skills/lint.py`) e gli scostamenti compaiono come
  note in Revisione; nulla viene bloccato.
- Le descrizioni d'uso sono in terza persona (prompt `write_trigger` e modelli di default nella metodologia).
- Le regole che un documento dichiara abolite vanno nella sezione `superseded` («Regole superate»), mai tra le
  regole attive, come la sezione "old patterns" raccomandata dalla guida.
- L'aggiornamento è **avviato dall'utente** (pagina Miglioramento, «Verifica best practice»): l'app rilegge la
  guida (versione markdown), registra se è cambiata e, con un modello configurato, propone le modifiche alla
  metodologia. Le proposte non modificano nulla: diventano una nuova versione della metodologia, approvata
  come le altre. Nessuna verifica parte in automatico.
