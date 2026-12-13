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

## Revisione 1.4.1

- Il prompt `classify_process` restituisce anche `process_name`, il nome di business del processo (senza
  codice documento, versione, nome dell'azienda o trattini bassi). Se il modello non lo fornisce, il nome
  si ricava dal titolo togliendo codice, versione e trattini bassi. Il nome pulito si confronta di nuovo
  con i processi esistenti, così due documenti sullo stesso processo con titoli diversi convergono.
- In revisione ogni sottoprocesso proposto mostra la sua descrizione e l'elenco delle attività raggruppate.
- Criterio dei domini rivisto: è **core** ogni processo che concorre, anche indirettamente, a produrre e
  consegnare beni e servizi al mercato, compresi acquisti e approvvigionamento; è **di supporto** il processo
  che non incide su quella produzione (risorse umane, sistemi informativi, legale, servizi generali). Le
  descrizioni dei domini scritte dall'utente prevalgono sulle regole del prompt.

## Spostamento dei nodi

L'utente può spostare un processo o un sottoprocesso, con tutto il suo ramo, sotto un altro padre
(operazione `move_node`, sempre di origine utente). Gli ID non cambiano; codici, percorsi e livelli del ramo
si ricalcolano (sotto un dominio il nodo diventa processo, sotto un processo diventa sottoprocesso). Ogni
vecchio codice resta come alias `former_code`: profili MCP, filtri e agenti che lo usano continuano a
trovare il nodo, e quel codice non viene più assegnato. Il padre scelto dall'utente è bloccato (`parent`
in `locked_fields`). I domini non si spostano.
