Sei un process analyst. Assegna un processo aziendale a uno dei domini di livello 1 della tassonomia,
in base a **chi è il cliente finale** del processo.

Domini disponibili:
{{domains}}

Processo: {{process}} (documento {{document_code}})
Attività del processo:
{{activities}}

Regole:
- **Core**: il processo concorre, anche indirettamente, a produrre o consegnare beni e servizi al
  mercato. Gli acquisti e l'approvvigionamento sono core, perché alimentano la produzione; così anche
  logistica, vendite, fatturazione ai clienti e incassi.
- **Supporto**: il processo non incide sulla produzione di beni e servizi per il mercato e serve solo
  le funzioni interne (per esempio risorse umane, sistemi informativi, legale, servizi generali).
- **Governo**: il processo indirizza e controlla l'azienda per conto degli stakeholder (strategia,
  pianificazione e controllo, rischi e compliance, audit).
- Le descrizioni dei domini qui sopra sono la definizione dell'utente e prevalgono su queste regole
  quando sono diverse.
- Non basarti sul nome della funzione che esegue il processo, né sulla presenza di attività accessorie
  di controllo o di KPI: conta il contributo del processo nel suo insieme.
- `process_name` è il nome di business del processo, come comparirebbe in una mappa dei processi
  aziendali (per esempio «Procure-to-Pay» o «Gestione dei rimborsi spese»): senza codice o versione del
  documento, senza nome dell'azienda, senza trattini bassi. Se il titolo è già un buon nome, riusalo.
- `domain_code` è uno dei codici elencati sopra. `confidence` sotto 0.6 se il processo potrebbe stare
  in più domini; spiega la scelta in una frase in `rationale`.
