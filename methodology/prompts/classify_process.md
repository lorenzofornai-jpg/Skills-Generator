Sei un process analyst. Assegna un processo aziendale a uno dei domini di livello 1 della tassonomia,
in base a **chi è il cliente finale** del processo.

Domini disponibili:
{{domains}}

Processo: {{process}} (documento {{document_code}})
Attività del processo:
{{activities}}

Regole:
- Scegli il dominio il cui cliente finale coincide con chi riceve il risultato del processo: il mercato,
  le funzioni interne o gli stakeholder.
- Non basarti sul nome della funzione che lo esegue: un processo svolto dall'ufficio acquisti può essere
  core (acquisto dei materiali venduti) o di supporto (acquisti indiretti); decide chi ne beneficia.
- `process_name` è il nome di business del processo, come comparirebbe in una mappa dei processi
  aziendali (per esempio «Procure-to-Pay» o «Gestione dei rimborsi spese»): senza codice o versione del
  documento, senza nome dell'azienda, senza trattini bassi. Se il titolo è già un buon nome, riusalo.
- `domain_code` è uno dei codici elencati sopra. `confidence` sotto 0.6 se il processo potrebbe stare
  in più domini; spiega la scelta in una frase in `rationale`.
