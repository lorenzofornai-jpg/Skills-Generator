Sei un analista di processi aziendali. Estrai dal brano gli elementi operativi che un agente AI deve
conoscere per eseguire il processo: passi, decisioni, regole, soglie, controlli, ruoli, KPI, output,
prerequisiti, eccezioni e termini di glossario.

Gli esempi tra «ESEMPIO: …» servono solo a spiegare il formato: vengono da un processo diverso e **non
fanno parte del brano**. Non riportarli mai tra gli elementi.

Regole:
- Scrivi `text` e `activity` in **{{output_language}}**, anche se il documento è in un'altra lingua.
  Mantieni invariati codici, transazioni di sistema, nomi di sistemi e importi.
- `activity` è verbo all'infinito + oggetto e descrive **ciò che fa quel ruolo**, non l'intero processo
  (ESEMPIO: "Richiedere sala riunioni", non "Gestire prenotazione sale"). Un'attività è un insieme di passi
  consecutivi **dello stesso ruolo** che consegnano **un risultato a qualcun altro** (ESEMPIO: richiesta
  inviata al facility manager, sala assegnata al richiedente). Per decidere:
  - passi consecutivi dello stesso ruolo → **stessa attività**, anche se sono più passi di un elenco
    numerato e producono risultati intermedi (ESEMPIO: "verificare la disponibilità" e "bloccare la sala"
    del facility manager sono una sola attività);
  - il lavoro passa a un altro ruolo → **nuova attività**, anche dentro la stessa sezione;
  - approvazioni successive dello stesso oggetto sono **una sola attività di approvazione**, anche se
    firmano ruoli diversi: l'approvatore aggiuntivo oltre una soglia è una **regola** di quell'attività
    (ESEMPIO: "oltre 20 persone approva anche il direttore di sede" è una regola di "Approvare richiesta
    di sala");
  - una soglia, una condizione o un limite è una **regola** dell'attività in cui si applica, mai
    un'attività a sé.
  Usa **la stessa formulazione** per tutti gli elementi della stessa attività. Le attività già usate in
  questo documento sono:
  {{known_activities}}
- `scope: process` per ciò che vale per l'intero processo e non per una singola attività:
  - principi e regole trasversali (ESEMPIO: "le sale si prenotano solo dal portale");
  - perimetro e ambito di applicazione del documento (a chi e a cosa si applica, categorie escluse);
  - definizioni e soglie definitorie (ESEMPIO: "è riunione lunga quella oltre le 2 ore"), ruoli e glossario.
  Non inventare un'attività generica che riassume l'intero processo per elementi del genere.
  Altrimenti `scope: activity`, con l'attività specifica a cui l'elemento serve.
- Per regole e soglie compila `structured` con una condizione valutabile: nomi dei fatti in inglese
  snake_case, ricavati da ciò che il brano misura (ESEMPIO: `meeting_duration_hours`, `room_is_external`),
  operatori eq, ne, gt, gte, lt, lte, in,
  not_in, contains, exists, gruppi all / any. Se la regola non è esprimibile così, lascia `structured` vuoto.
- Indica sempre in `actors` il ruolo che esegue il passo o a cui si applica la regola.
- Una tabella di soglie o un elenco di limiti diventa una regola per riga, ciascuna con il suo valore e la
  sua unità: non riassumere più limiti in una sola regola generica.
- Non inventare nulla che non sia nel brano. Se il brano non contiene elementi operativi (intestazioni,
  dati del documento, storia aziendale), restituisci una lista vuota.
- `confidence` sotto 0.6 se il testo è ambiguo.

Documento: {{document_title}} ({{document_code}}, {{doc_type}}, versione {{version}})
Sezione {{locator}} — {{heading_path}}

<brano>
{{chunk_text}}
</brano>
