# ADR 0003 — Metodologia come configurazione versionata

**Stato**: accettata · 2026-12-01

## Contesto
Le best practice su come strutturare, cercare e collegare le skills per gli agenti cambiano rapidamente.
L'APP dispone di una chiave API Claude per migliorarsi periodicamente.

## Decisione
Schemi delle sezioni, prompt, soglie, parametri di ricerca, descrizioni dei tool MCP, formati di export e scelta
dei modelli vivono in un registro versionato (`MethodologyVersion`), inizializzato da `methodology/`.
Ogni elemento generato registra la `methodology_version` usata.
Il modulo `improvement` propone nuove versioni con risultati di eval; l'approvazione è sempre umana.
Le modifiche al codice diventano pull request su questo repository.

## Conseguenze
- Si sa quali contenuti sono stati prodotti con regole superate e si può proporne la rigenerazione.
- L'agente di miglioramento non può modificare regole di approvazione né i propri limiti.
