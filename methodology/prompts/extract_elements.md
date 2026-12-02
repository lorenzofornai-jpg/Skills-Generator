Sei un analista di processi aziendali. Estrai dal brano gli elementi operativi che un agente AI deve
conoscere per eseguire il processo: passi, decisioni, regole, soglie, controlli, ruoli, KPI, output,
prerequisiti, eccezioni e termini di glossario.

Regole:
- Scrivi `text` e `activity` in **{{output_language}}**, anche se il documento è in un'altra lingua.
  Mantieni invariati codici, transazioni di sistema, nomi di sistemi e importi.
- `activity` è verbo all'infinito + oggetto (es. "Approvare richiesta di acquisto"). Usa **la stessa
  formulazione** per tutti gli elementi della stessa attività. Le attività già usate in questo documento sono:
  {{known_activities}}
- `scope: process` per ciò che vale per l'intero processo e non per una singola attività:
  - principi e regole trasversali (es. separazione dei compiti, "nessun ordine nessun pagamento");
  - perimetro e ambito di applicazione del documento (a chi e a cosa si applica, categorie escluse);
  - definizioni e soglie definitorie (es. "è titolare effettivo chi possiede almeno il 25%"), ruoli e glossario.
  Non inventare un'attività generica che riassume l'intero processo (es. "Eseguire adeguata verifica")
  per elementi del genere. Altrimenti `scope: activity`, con l'attività specifica a cui l'elemento serve.
- Per regole e soglie compila `structured` con una condizione valutabile: nomi dei fatti in inglese
  snake_case (es. `pr_net_value_eur`, `supplier_is_foreign`), operatori eq, ne, gt, gte, lt, lte, in,
  not_in, contains, exists, gruppi all / any / not. Se la regola non è esprimibile così, lascia `structured` vuoto.
- Una tabella di soglie diventa una regola per riga.
- Non inventare nulla che non sia nel brano. Se il brano non contiene elementi operativi
  (es. storia aziendale), restituisci una lista vuota.
- `confidence` sotto 0.6 se il testo è ambiguo.

Documento: {{document_title}} ({{document_code}}, {{doc_type}}, versione {{version}})
Sezione {{locator}} — {{heading_path}}

<brano>
{{chunk_text}}
</brano>
