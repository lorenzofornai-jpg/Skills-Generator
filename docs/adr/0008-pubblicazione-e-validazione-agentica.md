# ADR 0008 — Pubblicazione delle skills e validazione per gli agenti

**Stato:** proposto (da rivedere prima dello sviluppo)

## Contesto

L'app è usata dal **Team AI** di un'azienda, responsabile delle iniziative di agentic AI. Il popolamento dai
documenti è solo il primo passo: ogni skill va presa in carico, rifinita, validata e pubblicata dal team.
Finché il team non la pubblica, nessun agente può usarla via MCP.

Gli agenti usano l'app in due modi, spesso insieme:

- **esecuzione**: l'agente chiede la skill e la segue per svolgere il suo compito;
- **validazione**: prima di agire, o prima di consegnare un risultato, l'agente chiede all'app se può
  procedere. Vale anche per agenti costruiti fuori dall'app, con istruzioni proprie.

Oggi approvare un changeset in Revisione pubblica subito le skills: va separato.

## Decisioni

### 1. Spazio di lavoro e versione pubblicata

- Ogni skill ha uno **spazio di lavoro** modificabile (a mano o da nuovi caricamenti, sempre tramite
  changeset) e zero o più **versioni pubblicate** immutabili (`SkillRelease`).
- Una versione pubblicata congela tutto ciò che serve agli agenti: contenuto, uso dichiarato, contratti di
  validazione, prompt per piattaforma, riferimenti alle fonti e versione della metodologia.
- L'MCP serve **solo la versione pubblicata corrente**. Le modifiche allo spazio di lavoro non la toccano
  fino alla pubblicazione successiva. Si può tornare a una versione precedente (ripubblicandola).
- La Revisione resta il punto in cui si accettano le proposte dei documenti **nello spazio di lavoro**;
  la Pubblicazione è un passaggio separato.
- Un profilo MCP di tipo **sandbox** vede lo spazio di lavoro, per provare una skill con un agente vero
  prima di pubblicarla (sostituisce l'attuale `include_drafts`).

### 2. Ciclo di vita dello spazio di lavoro

`bozza` (dall'estrazione) → `in lavorazione` (presa in carico da un AI Engineer) → `proposta` (in attesa
dell'approvazione) → `pubblicata`. Con una versione pubblicata, lo spazio di lavoro mostra «modifiche non
pubblicate» e il confronto con la versione pubblicata. `ritirata`: non più servita agli agenti, storico
conservato.

### 3. Ruoli

- **AI Engineer**: prende in carico la skill, la rifinisce, compila uso, contratti e prompt, la **propone**.
- **AI Approver**: esamina la proposta e **approva** (la versione viene pubblicata) o **respinge** con una
  motivazione che torna all'AI Engineer.
- **Amministratore**: impostazioni, modello linguistico, profili MCP, utenti.

Chi propone non può approvare la propria proposta; un'impostazione del tenant lo consente ai team molto
piccoli, e resta tracciato. Servono utenti veri con accesso aziendale (OIDC: Entra ID, Google, Okta) al
posto del nome libero di oggi.

### 4. Pubblicazione

- **Una skill alla volta.** Una skill composita si può proporre solo se tutte le skills che richiama sono
  pubblicate; l'app mostra quali mancano.
- **Checklist che sblocca la proposta**: note di best practice risolte, frasi di test superate, uso
  dichiarato, prompt compilati per le piattaforme del tenant, contratti completi se l'uso include la
  validazione.
- Ritirare una skill richiamata da una composita pubblicata richiede di decidere prima della composita.

### 5. Uso dichiarato

Tre caselle, almeno una: **esecuzione**, **validazione** (azione e/o output). Determina cosa espone l'MCP:
con l'esecuzione procedura, output e contesto del processo; con la validazione i contratti e gli strumenti
di validazione. Una skill solo di validazione non è servita come istruzioni.

### 6. Contratti di validazione

**Contratto sull'azione** (prima di agire): lo schema dei dati che l'agente deve inviare — nomi, tipi,
valori ammessi, obbligatorietà. L'app lo **ricava dalle variabili delle regole strutturate** (es.
`compensation_total_value_eur`, `is_contractual_penalty_automotive`); l'AI Engineer lo rifinisce
(nomi chiari, descrizioni, esempi). La valutazione è **deterministica**: nessun LLM in questo percorso.

**Contratto sull'output** (prima di consegnare un risultato), due tipi di controllo tenuti distinti:

- **deterministici**: campi obbligatori, formati, coerenza con i dati validati (es. l'importo della nota di
  credito non supera quello autorizzato; la risposta contiene il numero del caso);
- **di giudizio** (LLM): completezza, tono, presenza delle informazioni richieste dalla procedura. Esito con
  confidenza; per ogni controllo l'AI Engineer decide se **blocca** o **segnala**.

Ogni esito dichiara il tipo di garanzia (deterministica o di giudizio).

### 7. Esiti della validazione

- **consentito**, con le regole che lo permettono;
- **non consentito**, con la regola e la sua fonte (documento, sezione, versione);
- **consentito con approvazione** di un ruolo (dalla matrice delle responsabilità), con una pratica di
  approvazione;
- **informazioni mancanti**, con l'elenco dei dati da fornire.

Con un esito «consentito» l'app può rilasciare un **permesso firmato** (azione, valori validati, scadenza,
versione della skill). Il sistema dove l'azione avviene davvero (connettore, workflow) esegue solo con un
permesso valido: senza questo la validazione è solo un consiglio.

Ogni decisione è registrata: agente, profilo, per conto di quale utente e ruolo, dati ricevuti, regole e
versione della skill applicate, esito, latenza. È la traccia per audit e conformità.

### 8. Prompt per piattaforma

Piattaforme iniziali: **Copilot Studio**, **n8n**, **Claude** (connettore e Claude Code). Due livelli:

- **per skill e piattaforma**: come usare la skill e come compilare i suoi contratti;
- **per agente** (profilo MCP): come orientarsi tra le skills dell'agente, quando chiedere la validazione,
  come gestire gli esiti.

L'app propone una bozza da modelli tenuti nella metodologia (uno per piattaforma); l'AI Engineer la rifinisce.

### 9. Nuovi caricamenti dopo la pubblicazione

Aggiornano solo lo spazio di lavoro. Se cambiano regole, soglie, ruoli o controlli di una skill pubblicata,
l'app segnala in modo evidente che **la versione pubblicata è superata dalla fonte**, con il dettaglio: è un
rischio di conformità, non un semplice aggiornamento.

### 10. Carico e code

Due percorsi con requisiti diversi:

- **Validazione immediata** (la maggior parte delle chiamate): nessuna coda. Regole delle versioni pubblicate
  in memoria (un'istantanea per versione, aggiornata alla pubblicazione), server senza stato replicabili,
  limiti per profilo con risposta «riprova tra X secondi». Nessun LLM, salvo i controlli di giudizio
  sull'output.
- **Approvazioni umane e lavori lunghi** (estrazioni, controlli di giudizio): **coda persistente**
  (Procrastinate su Postgres, già tra le dipendenze; Redis o RabbitMQ se servirà), con chiave di
  idempotenza per ogni richiesta, risposta asincrona (numero di pratica, notifica o interrogazione),
  scadenze ed escalation verso un sostituto. Sostituisce l'attuale coda in memoria delle elaborazioni.
- Se l'app non è raggiungibile: blocco per le regole ad alto rischio, prosecuzione registrata per quelle a
  basso rischio (impostabile per skill).

## Conseguenze

- La Revisione non pubblica più nulla: cambiano apply, MCP e la pagina Skills.
- Nuove entità (vedi `data-model.md`, sezione «Pubblicazione e validazione»).
- Le skills già pubblicate diventano la loro prima versione pubblicata alla migrazione.

## Da decidere

- Carico di riferimento: chiamate al secondo nei picchi di un cliente grande e tempo di risposta accettabile
  per la validazione immediata (da verificare con una prova di carico).
- Canali delle approvazioni oltre all'app: Teams, email.
- Come i sistemi a valle verificano il permesso firmato (chiave pubblica, introspezione).
