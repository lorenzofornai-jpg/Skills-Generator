# ADR 0006 — Tassonomia a livelli: domini dell'utente, processi e sottoprocessi dell'app

**Stato**: accettata · 2026-12-13

## Contesto
Fino alla metodologia 1.3 ogni skill di attività aveva un proprio nodo, figlio diretto del processo del
documento. Con una SOP reale (Procure to Pay, 29 skills) la tassonomia diventava una lista piatta in cui né
gli agenti né i process owner si orientano. Il primo livello, invece, è una scelta dell'azienda, non qualcosa
da ricavare dai documenti.

## Decisione
- **Livello 1 — domini**: li definisce l'utente nella pagina Tassonomia (`kind = domain`, bloccati). La
  metodologia propone tre domini standard, distinti per **cliente finale**: Processi core (il mercato),
  Processi di supporto (le funzioni interne), Processi di governo (gli stakeholder). Codici scelti
  dall'utente (`C`, `S`, `G`).
- **Livello 2 — processo**: uno per documento. Il modello lo colloca nel dominio confrontando chi riceve il
  risultato del processo con la descrizione dei domini (prompt `classify_process`). Se il processo esiste già
  (stesso nome), viene riusato.
- **Livelli 3+ — sottoprocessi**: quando un processo ha almeno `subprocess_min_skills` skills di attività, il
  modello le raggruppa in sottoprocessi da 2 a `max_children` (prompt `group_subprocesses`). Ogni
  sottoprocesso ha una skill composita che ne orchestra le attività; la skill composita del processo richiama
  i sottoprocessi invece delle singole attività. Un'attività che non si lega a nessun gruppo resta sotto il
  processo: i rami chiudono a livelli diversi.
- **Le skills stanno nelle foglie**: non esiste più un nodo per ogni attività. Le skills di un sottoprocesso
  sono collegate al suo nodo.
- **Codici**: il figlio estende il codice del padre con due cifre (`C.01`, `C.01.03`); un numero non viene mai
  riusato. Gli ID restano stabili (regola 1).
- Tutto passa dalla Revisione: collocazione nel dominio, nuovi nodi e collegamenti sono operazioni del
  changeset, con la motivazione del modello. Senza modello linguistico il dominio è scelto per affinità di
  parole con bassa confidenza e il processo resta senza sottoprocessi.

## Conseguenze
- I processi creati prima di definire i domini restano alla radice (`P-01`…); la pagina Tassonomia li segnala.
  Spostarli richiede l'operazione `move_node`, non ancora implementata.
- Ai caricamenti successivi le nuove attività possono essere assegnate a un sottoprocesso esistente; la sua
  skill composita non viene aggiornata automaticamente (nota in Revisione).
- `process_context` (MCP) restituisce processo, sottoprocesso e fasi a partire dalla skill composita che
  richiama la skill, non più dalla posizione del nodo.
