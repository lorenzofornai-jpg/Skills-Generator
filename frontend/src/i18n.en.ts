// English interface text, keyed by the Italian source string (see i18n.tsx).

export const EN: Record<string, string> = {
  // navigation and shell
  "process skills per agenti AI": "process skills for AI agents",
  "Elaborazione in corso": "Processing",
  Caricamenti: "Uploads",
  Revisione: "Review",
  Tassonomia: "Taxonomy",
  "Profili MCP": "MCP profiles",
  Miglioramento: "Improvement",
  Impostazioni: "Settings",
  "Utente (firma delle modifiche)": "User (signs the changes)",
  "Auto-miglioramento": "Self-improvement",
  "Proposte, eval e approvazioni della metodologia: milestone M4.":
    "Methodology proposals, evals and approvals: milestone M4.",
  "Pagina non trovata.": "Page not found.",

  // errors from the client
  "Il server dell'APP non risponde: controlla che uvicorn sia avviato nel terminale.":
    "The app server is not responding: check that uvicorn is running in the terminal.",
  "Il server dell'APP non risponde (errore {status}): controlla che uvicorn sia avviato nel terminale.":
    "The app server is not responding (error {status}): check that uvicorn is running in the terminal.",
  "Errore del server ({status}): il dettaglio è nel terminale dove gira uvicorn.":
    "Server error ({status}): the details are in the terminal running uvicorn.",
  "Errore {status}": "Error {status}",

  // shared
  Caricamento: "Loading",
  "non in": "not in",
  contiene: "contains",
  esiste: "exists",
  E: "AND",
  O: "OR",
  NON: "NOT",
  SE: "IF",
  "Scopo e perimetro": "Purpose and scope",
  "Prerequisiti e input": "Prerequisites and inputs",
  Procedura: "Procedure",
  "Regole e vincoli": "Rules and constraints",
  Output: "Outputs",
  "Eccezioni ed escalation": "Exceptions and escalation",
  "Controlli e KPI": "Controls and KPIs",
  "Skill collegate": "Related skills",
  Risorse: "Resources",
  Glossario: "Glossary",
  "da decidere": "to decide",
  approvata: "approved",
  "auto-approvata": "auto-approved",
  respinta: "rejected",
  "in revisione": "in review",
  applicato: "applied",
  aperto: "open",
  annullato: "rolled back",
  pubblicata: "published",
  bozza: "draft",
  deprecata: "deprecated",
  "rischio alto": "high risk",
  "rischio basso": "low risk",
  procedurale: "procedural",
  decisionale: "decision",
  riferimento: "reference",
  composita: "composite",
  Salva: "Save",
  Annulla: "Cancel",
  Copia: "Copy",
  Chiudi: "Close",
  Apri: "Open",
  Aggiungi: "Add",
  Modifica: "Edit",
  Rimuovi: "Remove",
  Codice: "Code",
  Nodo: "Node",
  Tipo: "Type",
  Versione: "Version",
  Versioni: "Versions",
  Elementi: "Elements",
  Data: "Date",
  Autore: "Author",
  Nome: "Name",
  Descrizione: "Description",
  Titolo: "Title",
  Stato: "Status",
  "es.": "e.g.",

  // skills
  "Ogni skill è legata a un nodo della tassonomia. Le modifiche manuali bloccano gli elementi modificati.":
    "Every skill belongs to a taxonomy node. Manual edits lock the elements they change.",
  "Esporta (Agent Skills .zip)": "Export (Agent Skills .zip)",
  "Cerca come farebbe un agente, es. «chi approva una richiesta da 60.000 euro»":
    "Search as an agent would, e.g. “who approves a 60,000 euro request”",
  Pertinenza: "Relevance",
  Aggiornata: "Updated",
  "{n} bloccati": "{n} locked",
  "Nessuna skill pertinente.": "No relevant skill.",
  "Nessuna skill: carica e approva un documento.":
    "No skills yet: upload and approve a document.",
  "Salvando, l'elemento viene bloccato: i prossimi caricamenti proporranno solo suggerimenti.":
    "Saving locks the element: later uploads will only propose suggestions.",
  bloccato: "locked",
  "inserito a mano": "added by hand",
  "Questa fonte afferma qualcosa di diverso (conflitto risolto in revisione)":
    "This source states something different (conflict resolved in review)",
  confidenza: "confidence",
  "Sblocca: i caricamenti potranno aggiornarlo":
    "Unlock: uploads will be able to update it",
  Blocca: "Lock",
  "Rimuovere {key}? Resta nello storico delle versioni.":
    "Remove {key}? It stays in the version history.",
  "Nuovo elemento": "New element",
  Metadati: "Metadata",
  "Salva metadati": "Save metadata",
  "es. Accounts Payable": "e.g. Accounts Payable",
  "Quando usarla (trigger letto dagli agenti per scegliere la skill)":
    "When to use it (trigger read by agents to choose the skill)",
  "Frasi di test: richieste che devono ritrovare questa skill (una per riga)":
    "Test phrases: requests that must find this skill (one per line)",
  "Skill non trovata": "Skill not found",
  nodo: "node",
  "Doppio clic su un elemento per modificarlo. Ogni modifica crea una nuova versione e resta nello storico.":
    "Double-click an element to edit it. Every edit creates a new version and stays in the history.",
  "Vista generata dagli elementi strutturati (formato Agent Skills).":
    "View generated from the structured elements (Agent Skills format).",

  // review
  "Changeset prodotti dai caricamenti e dalle modifiche manuali.":
    "Changesets produced by uploads and manual edits.",
  "In revisione": "In review",
  Applicati: "Applied",
  Tutti: "All",
  Origine: "Origin",
  Sintesi: "Summary",
  "Da decidere": "To decide",
  caricamento: "upload",
  modifica: "edit",
  "1 controllo da verificare": "1 check to verify",
  "{n} controlli da verificare": "{n} checks to verify",
  "{n} rischio alto": "{n} high risk",
  "Nessun changeset.": "No changesets.",
  consigliata: "recommended",
  autorevolezza: "authority",
  "✓ scelta": "✓ chosen",
  Scegli: "Choose",
  "Versione attuale": "Current version",
  "modifica manuale": "manual edit",
  "Nuova fonte": "New source",
  "prima:": "before:",
  "Applicate {n} operazioni.": "{n} operations applied.",
  "Nuove skills: {list}.": "New skills: {list}.",
  "Aggiornate: {list}.": "Updated: {list}.",
  "Restano {n} operazioni da decidere.": "{n} operations still to decide.",
  "Changeset non trovato": "Changeset not found",
  "Modifica manuale": "Manual edit",
  operazioni: "operations",
  "rischio alto da decidere": "high risk to decide",
  respinte: "rejected",
  applicate: "applied",
  "Approva rischio basso": "Approve low risk",
  "Applica approvate": "Apply approved",
  "Approva tutto e applica": "Approve all and apply",
  "Controlli sull'estrazione": "Extraction checks",
  "confronta questi punti con il documento prima di approvare:":
    "compare these points with the document before approving:",
  "{n} operazioni": "{n} operations",
  "1 operazione": "1 operation",
  "{n} da decidere": "{n} to decide",
  "Approva gruppo": "Approve group",
  alto: "high",
  basso: "low",
  applicata: "applied",
  Approva: "Approve",
  Respingi: "Reject",
  "nuovo nodo": "new node",
  "nuova skill": "new skill",
  "nuovo elemento": "new element",
  suggerimento: "suggestion",
  fonte: "source",
  obsoleto: "obsolete",
  conflitto: "conflict",
  metadati: "metadata",
  rinomina: "rename",
  spostamento: "move",
  eliminazione: "deletion",

  // settings
  "Nessun modello configurato": "No model configured",
  "Nessuna chiave configurata.": "No key configured.",
  "inserita in questa pagina": "entered on this page",
  "dal file .env del server": "from the server's .env file",
  "Chiave configurata": "Key configured",
  "termina con": "ends with",
  Modello: "Model",
  "scegli un modello installato": "choose an installed model",
  "non installato": "not installed",
  "Lettura…": "Reading…",
  "Aggiorna elenco": "Refresh list",
  "Ollama risponde ma non ha modelli installati. Installane uno dal terminale del server, per esempio":
    "Ollama answers but has no models installed. Install one from the server terminal, for example",
  "Impostazioni salvate.": "Settings saved.",
  "Salvate, ma la configurazione è incompleta.":
    "Saved, but the configuration is incomplete.",
  "Chiave rimossa.": "Key removed.",
  "Il modello linguistico che legge i documenti, compone le skills e confronta gli aggiornamenti.":
    "The language model that reads the documents, composes the skills and compares updates.",
  "Modello linguistico": "Language model",
  "In uso:": "In use:",
  "Massima qualità e velocità. I brani dei documenti vengono inviati ad Anthropic tramite la tua chiave API.":
    "Best quality and speed. Document passages are sent to Anthropic with your API key.",
  "Modello open-source sul tuo server: i documenti non escono dall'azienda. Senza GPU l'estrazione è lenta.":
    "Open-source model on your server: documents never leave the company. Without a GPU extraction is slow.",
  "Sostituisci la chiave API": "Replace the API key",
  "Chiave API di Claude": "Claude API key",
  "La chiave viene salvata cifrata e non viene più mostrata. Si crea su console.anthropic.com → API Keys.":
    "The key is stored encrypted and never shown again. Create one at console.anthropic.com → API Keys.",
  "Indirizzo del server Ollama": "Ollama server address",
  "Consigliati per l'estrazione: modelli da 7–14 miliardi di parametri con buon supporto all'italiano e al JSON ({models}). La chiave di Claude, se presente, resta salvata: puoi tornare a Claude in qualsiasi momento.":
    "Recommended for extraction: 7–14 billion parameter models with good support for the document language and JSON ({models}). The Claude key, if any, stays stored: you can switch back to Claude at any time.",
  "Verifica…": "Checking…",
  "Verifica connessione": "Test connection",
  "Salvataggio…": "Saving…",
  "Rimuovi chiave": "Remove key",
  "Le modifiche valgono dal prossimo caricamento: un'elaborazione già in corso termina con il modello precedente.":
    "Changes apply from the next upload: a job already running finishes with the previous model.",

  // uploads and jobs
  "In coda ({n}°): parte quando finiscono le elaborazioni precedenti":
    "Queued (#{n}): starts when the earlier jobs finish",
  "In coda: parte appena finisce l'elaborazione in corso":
    "Queued: starts as soon as the running job finishes",
  "Il modello": "The model",
  "L'estrazione di riferimento": "The reference extraction",
  "{who} sta leggendo il documento: brano {i} di {n}":
    "{who} is reading the document: passage {i} of {n}",
  "{who} sta leggendo il documento": "{who} is reading the document",
  "{model} sta componendo le skills e scrivendo nomi e descrizioni":
    "{model} is composing the skills and writing names and descriptions",
  "Composizione delle skills": "Composing the skills",
  "Confronto con tassonomia e skills esistenti":
    "Comparing with the existing taxonomy and skills",
  "Salvataggio del changeset da rivedere": "Saving the changeset for review",
  "Avvio dell'elaborazione": "Starting",
  "Tempo trascorso": "Elapsed",
  "ogni brano è una chiamata a {model}:": "each passage is a call to {model}:",
  "un modello linguistico": "a language model",
  "senza GPU un documento lungo può richiedere più di mezz'ora":
    "without a GPU a long document can take over half an hour",
  "un documento lungo richiede qualche minuto":
    "a long document takes a few minutes",
  "puoi cambiare pagina, l'elaborazione continua":
    "you can change page, processing continues",
  "{done}/{total} brani": "{done}/{total} passages",
  "Rivedi →": "Review →",
  "Ogni documento caricato genera un changeset da rivedere: nulla viene pubblicato senza approvazione.":
    "Every uploaded document produces a changeset to review: nothing is published without approval.",
  "Trascina qui un documento": "Drop a document here",
  "(SOP, policy, manuale: .md, .txt, .pdf, .docx, .pptx)":
    "(SOP, policy, manual: .md, .txt, .pdf, .docx, .pptx)",
  "Selezionato:": "Selected:",
  "Opzioni avanzate: estrazione di riferimento (golden YAML) al posto dell'LLM":
    "Advanced: reference extraction (golden YAML) instead of the LLM",
  "Invio del file…": "Sending the file…",
  "Carica ed estrai": "Upload and extract",
  "Elaborazioni recenti": "Recent jobs",
  Esito: "Result",
  "Nessuna elaborazione in questa sessione del server.":
    "No jobs in this server session.",
  Documenti: "Documents",
  Autorevolezza: "Authority",
  "{n} brani": "{n} passages",
  "Nessun documento caricato.": "No documents uploaded.",
  "in coda": "queued",
  "in corso": "running",
  completato: "done",
  "già caricato": "already uploaded",
  errore: "error",

  // MCP profiles
  "<LA_TUA_CHIAVE>": "<YOUR_KEY>",
  "es. Agente acquisti n8n": "e.g. n8n purchasing agent",
  Piattaforma: "Platform",
  Autenticazione: "Authentication",
  "Chiave API (Bearer)": "API key (Bearer)",
  "OAuth 2.1 (identity provider aziendale)":
    "OAuth 2.1 (company identity provider)",
  "Client id registrato nell'identity provider":
    "Client id registered in the identity provider",
  "I connettori personalizzati di Claude.ai si collegano con OAuth: per Claude.ai scegli OAuth. La chiave API va bene per Claude Code, n8n, Copilot Studio e host LLaMA.":
    "Claude.ai custom connectors connect with OAuth: choose OAuth for Claude.ai. An API key works for Claude Code, n8n, Copilot Studio and LLaMA hosts.",
  Perimetro: "Scope",
  "Rami della tassonomia visibili all'agente. Nessuna selezione = tutta la tassonomia.":
    "Taxonomy branches the agent can see. No selection = the whole taxonomy.",
  Tool: "Tools",
  "Usa i tool predefiniti per {platform} ({n})":
    "Use the default tools for {platform} ({n})",
  Permessi: "Permissions",
  "L'agente può proporre modifiche (entrano in Revisione, mai pubblicate direttamente)":
    "The agent can propose changes (they go to Review, never published directly)",
  "Includi le skills in bozza": "Include draft skills",
  "Limite richieste al minuto": "Requests per minute limit",
  "Profilo «{name}» pronto": "Profile “{name}” ready",
  "Copia la chiave ora: non verrà più mostrata.":
    "Copy the key now: it will not be shown again.",
  "Ogni profilo collega una piattaforma di agenti: credenziale, perimetro della tassonomia, tool e permessi.":
    "Each profile connects an agent platform: credential, taxonomy scope, tools and permissions.",
  "Nuovo profilo": "New profile",
  "Crea profilo": "Create profile",
  Profilo: "Profile",
  Accesso: "Access",
  "Chiamate 7 gg": "Calls 7 days",
  "Senza risultato": "No result",
  disattivato: "disabled",
  proposte: "proposals",
  tutto: "everything",
  "Nessun profilo: creane uno per collegare Claude, ChatGPT, Copilot Studio, n8n o LLaMA.":
    "No profiles: create one to connect Claude, ChatGPT, Copilot Studio, n8n or LLaMA.",
  "Profilo non trovato": "Profile not found",
  attivo: "active",
  "La chiave attuale smetterà di funzionare subito. Continuare?":
    "The current key will stop working immediately. Continue?",
  "Rigenera chiave": "Regenerate key",
  "Disattivare il profilo? Le sue credenziali verranno revocate.":
    "Disable the profile? Its credentials will be revoked.",
  Disattiva: "Disable",
  Riattiva: "Enable",
  "Profilo disattivato: per riattivarlo con una nuova chiave usa «Rigenera chiave».":
    "Profile disabled: to enable it with a new key use “Regenerate key”.",
  "Nuova chiave (mostrata solo ora):": "New key (shown only now):",
  "Utilizzo (30 giorni)": "Usage (30 days)",
  chiamate: "calls",
  "senza risultato": "no result",
  "esiti {k}": "{k} results",
  "Skills consultate": "Skills read",
  "Lacune di copertura": "Coverage gaps",
  "Richieste degli agenti senza una skill pertinente: indicano documenti da caricare o skills da completare.":
    "Agent requests without a relevant skill: they point to documents to upload or skills to complete.",
  "(vuota)": "(empty)",
  "Nessuna lacuna rilevata.": "No gaps found.",
  Collegamento: "Connection",
  "La chiave non è memorizzata: nei comandi compare come <LA_TUA_CHIAVE>. Le interfacce delle piattaforme cambiano spesso: verifica i passaggi nella loro documentazione.":
    "The key is not stored: in the commands it appears as <YOUR_KEY>. Platform interfaces change often: check the steps in their documentation.",
  "Chiamate recenti": "Recent calls",
  "nessun risultato": "no result",
  "Nessuna chiamata.": "No calls.",
  "Claude.ai / Claude Desktop": "Claude.ai / Claude Desktop",
  "Claude Code": "Claude Code",
  ChatGPT: "ChatGPT",
  "Microsoft Copilot Studio": "Microsoft Copilot Studio",
  n8n: "n8n",
  "LLaMA / altri modelli": "LLaMA / other models",
  "Altro client MCP": "Other MCP client",

  // taxonomy
  "nome bloccato": "name locked",
  "{n} skill": "{n} skills",
  "Livello 1: i domini dei processi": "Level 1: process domains",
  "Il primo livello della tassonomia lo decidi tu. Ogni processo ricavato dai documenti viene proposto sotto il dominio il cui cliente finale coincide con chi riceve il risultato del processo; i livelli successivi (processi e sottoprocessi) li costruisce l'app. Puoi rinominare i domini e cambiarne la descrizione quando vuoi.":
    "You decide the first level of the taxonomy. Each process found in the documents is proposed under the domain whose final customer is whoever receives the process's result; the app builds the next levels (processes and sub-processes). You can rename the domains and change their descriptions at any time.",
  "Creazione…": "Creating…",
  "Usa questi tre domini": "Use these three domains",
  "Oppure definisci un dominio diverso": "Or define a different domain",
  "Aggiungi dominio": "Add domain",
  "Nome, es. Processi core": "Name, e.g. Core processes",
  "Cliente finale e cosa comprende: serve all'app per collocare i processi":
    "Final customer and what it includes: the app uses it to place processes",
  Sposta: "Move",
  "Scegli il nuovo padre…": "Choose the new parent…",
  "Il nodo si sposta con tutti i suoi figli e le skills collegate. I codici vengono ricalcolati; i vecchi codici restano come alias, quindi profili MCP e agenti che li usano continuano a funzionare.":
    "The node moves with all its children and linked skills. Codes are recalculated; the old codes stay as aliases, so MCP profiles and agents using them keep working.",
  "(chi è il cliente finale: l'app la usa per collocare i processi)":
    "(who the final customer is: the app uses it to place processes)",
  "Rinominando, il vecchio nome resta come alias e nome e descrizione vengono bloccati: le riorganizzazioni automatiche non li cambieranno.":
    "When you rename, the old name stays as an alias and name and description are locked: automatic reorganisations will not change them.",
  "Skills nel ramo": "Skills in this branch",
  "Prompt per piattaforma": "Platform prompts",
  "Prompt dell'agente": "Agent prompt",
  "La bozza si aggiorna da sola quando cambiano il profilo o le skills nel suo ambito. Se la modifichi e salvi, diventa tua e resta bloccata.":
    "The draft updates itself when the profile or the skills in its scope change. Edit it and save, and it becomes yours and stays locked.",
  "testo tuo · bloccato": "your text · locked",
  "bozza dal modello": "draft from the template",
  "modificato da {who}": "edited by {who}",
  Copiato: "Copied",
  "Salva il mio testo": "Save my text",
  "Ripristina bozza": "Restore draft",
  "Il testo è tuo: resta così anche se la skill cambia. «Ripristina bozza» torna al modello, aggiornato con i dati attuali.":
    "The text is yours: it stays as it is even when the skill changes. “Restore draft” goes back to the template, updated with the current data.",
  "La bozza si aggiorna da sola quando cambiano la skill o il suo uso. Se la modifichi e salvi, diventa tua e resta bloccata.":
    "The draft updates itself when the skill or its usage changes. Edit it and save, and it becomes yours and stays locked.",
  "Testo da aggiungere alle istruzioni dell'agente perché trovi subito questa skill e la usi come previsto (esecuzione o validazione).":
    "Text to add to the agent's instructions so it finds this skill quickly and uses it as intended (execution or validation).",
  "Istruzioni per l'agente collegato a questo profilo: come trovare le skills, usarle e chiedere la validazione. La bozza segue la piattaforma del profilo, gli strumenti abilitati e le skills nel suo ambito.":
    "Instructions for the agent connected to this profile: how to find the skills, use them and ask for validation. The draft follows the profile's platform, its enabled tools and the skills in its scope.",
  "Solo le skills del ramo": "Only the skills of branch",
  "Mostra tutte": "Show all",
  "Apri le skills di questo ramo": "Open the skills of this branch",
  "Uso da parte degli agenti": "How agents use it",
  "Salva uso": "Save usage",
  Esecuzione: "Execution",
  "Validazione dell'azione": "Action validation",
  "Validazione dell'output": "Output validation",
  "L'agente legge la skill e la segue per svolgere il suo compito.":
    "The agent reads the skill and follows it to do its task.",
  "Prima di agire, l'agente chiede all'app se può procedere con i dati che ha.":
    "Before acting, the agent asks the app whether it may go ahead with the data it has.",
  "Prima di consegnare un risultato, l'agente lo fa controllare dall'app.":
    "Before delivering a result, the agent has the app check it.",
  "Scegli almeno un uso.": "Choose at least one usage.",
  "Senza «Esecuzione» gli agenti non ricevono questa skill come istruzioni: non compare nella ricerca né nelle risposte via MCP. Gli strumenti di validazione arriveranno con le prossime fasi.":
    "Without “Execution” agents do not receive this skill as instructions: it does not appear in search or in MCP answers. The validation tools come in the next phases.",
  "solo validazione": "validation only",
  "Aggiungi processo": "Add process",
  "Aggiungi sottoprocesso": "Add sub-process",
  "Descrizione (facoltativa)": "Description (optional)",
  "Nuova skill": "New skill",
  "Crea skill": "Create skill",
  "Processo o sottoprocesso a cui appartiene":
    "Process or sub-process it belongs to",
  "Scegli il nodo…": "Choose the node…",
  "Un'attività, es. «Valutare un reso»": "An activity, e.g. “Assess a return”",
  "passi da eseguire in ordine": "steps to follow in order",
  "regole e soglie per decidere": "rules and thresholds to decide",
  "informazioni da consultare": "information to look up",
  "Descrizione per gli agenti (facoltativa)":
    "Description for agents (optional)",
  "Cosa fa e quando usarla, in terza persona: «Guida… Da usare quando…». Se la lasci vuota l'app ne propone una.":
    "What it does and when to use it, in the third person: “Guides… Use when…”. Leave it empty and the app proposes one.",
  "La skill nasce vuota: dopo la creazione si apre l'editor, dove aggiungi passi, regole ed eccezioni. Titolo e descrizione restano bloccati: i caricamenti successivi non li cambiano.":
    "The skill starts empty: once created, the editor opens and you add steps, rules and exceptions. Title and description stay locked: later uploads do not change them.",
  "Nessuna skill.": "No skills.",
  "Livello 1 definito da te; processi e sottoprocessi ricavati dai documenti. Gli ID restano stabili anche quando la struttura cambia.":
    "Level 1 defined by you; processes and sub-processes derived from the documents. IDs stay stable when the structure changes.",
  "Un processo è stato creato prima dei domini e si trova fuori dal livello 1: selezionalo e usa «Sposta» per collocarlo sotto un dominio. I documenti caricati da ora in poi vengono collocati nei domini automaticamente.":
    "A process was created before the domains and sits outside level 1: select it and use “Move” to place it under a domain. Documents uploaded from now on are placed in the domains automatically.",
  "{n} processi sono stati creati prima dei domini e si trovano fuori dal livello 1: selezionali e usa «Sposta» per collocarli sotto un dominio. I documenti caricati da ora in poi vengono collocati nei domini automaticamente.":
    "{n} processes were created before the domains and sit outside level 1: select them and use “Move” to place them under a domain. Documents uploaded from now on are placed in the domains automatically.",
  "Seleziona un nodo.": "Select a node.",
  "Nessun processo ancora:": "No processes yet:",
  "carica un documento": "upload a document",
  Dominio: "Domain",
  Processo: "Process",
  Sottoprocesso: "Sub-process",

  // delete
  Elimina: "Delete",
  "Elimina nodo": "Delete node",
  "Elimina skill": "Delete skill",
  "Il nodo è vuoto.": "The node is empty.",
  "Elimina anche {nodes} nodi figli e {skills} skills.":
    "Also deletes {nodes} child nodes and {skills} skills.",
  "Eliminare «{name}» ({code})?": "Delete “{name}” ({code})?",
  "Insieme al nodo vengono eliminati {nodes} nodi figli e {skills} skills del ramo.":
    "Together with the node, {nodes} child nodes and {skills} skills of the branch are deleted.",
  "Lo storico resta e i codici non vengono riassegnati.":
    "The history stays and the codes are never reused.",
  "Eliminare la skill {code} «{title}»? Sparisce da elenchi, ricerca, agenti ed export; le skill composite che la richiamano perdono quel passo. Lo storico resta.":
    "Delete skill {code} “{title}”? It disappears from lists, search, agents and export; composite skills that invoke it lose that step. The history stays.",
  "Eliminazione manuale (lo storico resta)":
    "Manual deletion (the history stays)",
  "Eliminazione manuale del ramo (lo storico resta)":
    "Manual deletion of the branch (the history stays)",

  // ollama help
  "Cosa serve per usare Ollama": "What Ollama needs",
  "Ollama è un programma separato dall'APP: va installato e avviato sul server dove gira l'APP. Il codespace non lo include, perché l'installazione automatica prepara solo l'APP e il database.":
    "Ollama is a program separate from the app: it must be installed and started on the server running the app. The codespace does not include it, because the automatic setup prepares only the app and the database.",
  "Installare Ollama (Linux):": "Install Ollama (Linux):",
  "Avviarlo in un terminale separato, da lasciare aperto:":
    "Start it in a separate terminal, left open:",
  "Scaricare un modello (diversi GB: serve spazio su disco):":
    "Download a model (several GB: disk space needed):",
  "Indicare qui sopra l'indirizzo, di solito":
    "Enter the address above, usually",
  ", poi «Aggiorna elenco» e scegliere il modello.":
    ", then “Refresh list” and choose the model.",
  "Senza GPU l'estrazione è lenta: anche mezz'ora per un documento breve. Per le prove conviene Claude.":
    "Without a GPU extraction is slow: even half an hour for a short document. For trials Claude is the better choice.",

  // accounts
  Accedi: "Sign in",
  "Accesso…": "Signing in…",
  "Nome utente": "User name",
  Password: "Password",
  "Primo accesso: crea l'amministratore":
    "First access: create the administrator",
  "Nessun utente esiste ancora. Il primo utente è amministratore e ha tutti i ruoli (AI Engineer, AI Approver, Amministratore): potrai poi creare gli altri utenti e cambiare i ruoli dalla pagina Utenti.":
    "No users exist yet. The first user is an administrator with every role (AI Engineer, AI Approver, Administrator): you can then create the other users and change roles on the Users page.",
  "Nome e cognome (firma delle modifiche)": "Full name (signs the changes)",
  "Email (facoltativa)": "Email (optional)",
  "Password (almeno 10 caratteri)": "Password (at least 10 characters)",
  "Ripeti la password": "Repeat the password",
  "Le due password non coincidono.": "The two passwords do not match.",
  "Crea l'amministratore ed entra": "Create the administrator and sign in",
  "AI Engineer": "AI Engineer",
  "AI Approver": "AI Approver",
  Amministratore: "Administrator",
  Utenti: "Users",
  Esci: "Sign out",
  "nessun ruolo: sola lettura": "no role: read only",
  "Prende in carico le skills, le rifinisce e ne propone la pubblicazione; carica documenti e decide in Revisione.":
    "Takes skills in charge, refines them and proposes their publication; uploads documents and decides in Review.",
  "Approva o respinge la pubblicazione delle skills proposte.":
    "Approves or rejects the publication of proposed skills.",
  "Gestisce impostazioni, modello linguistico, profili MCP e utenti.":
    "Manages settings, language model, MCP profiles and users.",
  "Nuovo utente": "New user",
  "Nome e cognome": "Full name",
  "Password iniziale (almeno 10 caratteri)":
    "Initial password (at least 10 characters)",
  "Comunica tu la password iniziale alla persona: potrà essere cambiata da un amministratore.":
    "Give the initial password to the person yourself: an administrator can change it later.",
  "Crea utente": "Create user",
  "sei tu": "you",
  "Salva ruoli": "Save roles",
  "Nuova password": "New password",
  Reimposta: "Reset",
  "Chi usa l'app e con quali ruoli. Ogni modifica è firmata con il nome dell'utente.":
    "Who uses the app and with which roles. Every change is signed with the user's name.",
  Utente: "User",
  Ruoli: "Roles",
  "Ultimo accesso": "Last sign-in",
  "Password e stato": "Password and status",
  "Nessun utente.": "No users.",

  // improvement
  "Regole superate (non più valide)": "Superseded rules (no longer valid)",
  "Verifica del {date}": "Check of {date}",
  "metodologia {v}": "methodology {v}",
  "Prima verifica: la versione attuale della guida è stata registrata.":
    "First check: the current version of the guide has been recorded.",
  "La guida è cambiata dall'ultima verifica.":
    "The guide has changed since the last check.",
  "La guida non è cambiata dall'ultima verifica.":
    "The guide has not changed since the last check.",
  "Apri la guida": "Open the guide",
  "Nessun modello linguistico configurato: è stato verificato solo se la guida è cambiata. Configura Claude in Impostazioni per avere le proposte.":
    "No language model configured: only whether the guide changed was checked. Configure Claude in Settings to get proposals.",
  "Nessuna modifica proposta: la metodologia segue la guida.":
    "No changes proposed: the methodology follows the guide.",
  "Modifiche proposte alla metodologia": "Proposed methodology changes",
  "La guida chiede": "The guide asks",
  "Oggi l'app": "Today the app",
  "Copia come testo": "Copy as text",
  "Le proposte non cambiano nulla da sole: diventano una nuova versione della metodologia, da approvare.":
    "Proposals change nothing by themselves: they become a new methodology version, to be approved.",
  "Allineamento della metodologia alle best practice di Anthropic per le skills.":
    "Keeping the methodology aligned with Anthropic's skill best practices.",
  "Best practice delle skills": "Skill best practices",
  "Ogni nuova skill viene già controllata con le regole della guida (nome, descrizione d'uso, lunghezza, date, frasi di test): gli scostamenti compaiono in Revisione. Quando vuoi, l'app rilegge la guida e propone come aggiornare la metodologia. Non parte mai da sola.":
    "Every new skill is already checked against the guide's rules (name, description, length, dates, test phrases): departures show up in Review. Whenever you want, the app rereads the guide and proposes how to update the methodology. It never runs by itself.",
  "Lettura della guida e confronto…": "Reading the guide and comparing…",
  "Verifica best practice": "Check best practices",

  // fixed texts written by the server
  "Estratto dal documento": "Extracted from the document",
  "Nuova attività estratta": "New activity extracted",
  "Brano invariato nella nuova versione: fonte aggiornata":
    "Passage unchanged in the new version: source updated",
  "Modifica manuale della descrizione": "Manual edit of the description",
  "Aggiunta manuale": "Manual addition",
  "Rimozione manuale": "Manual removal",
  "Rinomina manuale (il vecchio nome resta come alias)":
    "Manual rename (the old name stays as an alias)",
  "Dominio di livello 1 definito dall'utente":
    "Level 1 domain defined by the user",
  "Spostamento manuale (i vecchi codici restano come alias)":
    "Manual move (the old codes stay as aliases)",
  "Stesso contenuto": "Same content",
  "Stesso significato": "Same meaning",
  "Nessun elemento equivalente": "No equivalent element",
  "Nodo proposto dalla struttura del documento":
    "Node proposed from the document structure",
  "Scelta automatica senza modello linguistico: verificare il dominio.":
    "Automatic choice without a language model: check the domain.",
  "Questa versione è già stata caricata":
    "This version has already been uploaded",
  "Nessuna chiave API di Claude configurata": "No Claude API key configured",
  "La chiave API di Claude non è valida": "The Claude API key is not valid",
  "Chiave API di Claude valida.": "Claude API key is valid.",
  "Nessun modello Ollama selezionato nelle impostazioni":
    "No Ollama model selected in the settings",
  "Versione non trovata": "Version not found",
  "Nessun campo da modificare": "No field to change",
  "Job non trovato": "Job not found",
  "Un dominio di livello 1 non si sposta": "A level 1 domain cannot be moved",
  "Un nodo non può essere spostato sotto sé stesso o sotto un suo discendente":
    "A node cannot be moved under itself or one of its descendants",
  "Il nodo si trova già sotto questo padre":
    "The node is already under this parent",
  "Il nuovo padre non è attivo": "The new parent is not active",
  "Per OAuth indica il client id registrato nell'identity provider":
    "For OAuth, enter the client id registered in the identity provider",
  "Client OAuth già associato a un altro profilo":
    "OAuth client already linked to another profile",
  "Nessun dominio di livello 1 definito: il processo è stato creato alla radice. Definisci i domini nella pagina Tassonomia.":
    "No level 1 domain defined: the process was created at the root. Define the domains on the Taxonomy page.",
};

/**
 * Server texts built from fixed Italian templates with variable parts. Every matching pattern is applied in
 * order, so a summary made of several parts is translated part by part.
 */
export const EN_SERVER: [RegExp, string][] = [
  [
    /Il prompt è vuoto: per tornare alla bozza usa «Ripristina bozza»/g,
    "The prompt is empty: to go back to the draft use “Restore draft”",
  ],
  [
    /Scegli almeno un uso: esecuzione, validazione dell'azione o dell'output/g,
    "Choose at least one usage: execution, action validation or output validation",
  ],
  [
    /Una skill si collega a un processo o a un sottoprocesso, non a un dominio/g,
    "A skill belongs to a process or a sub-process, not to a domain",
  ],
  [
    /Una skill composta nasce dai documenti: crea una skill procedurale, decisionale o di riferimento/g,
    "Composite skills come from documents: create a procedural, decisional or reference skill",
  ],
  [/Il titolo della skill è obbligatorio/g, "The skill title is required"],
  [/Il nome del nodo è obbligatorio/g, "The node name is required"],
  [/(\S+): nuovo nodo «(.+?)»/g, "$1: new node “$2”"],
  [/(\S+): nuova skill «(.+?)»/g, "$1: new skill “$2”"],
  // changeset summary: "SOP-X: 3 nuove skills, 1 skills esistenti coinvolte, 40 nuovi elementi, 2 modifiche"
  [/(\d+) nuove skills/g, "$1 new skills"],
  [/(\d+) skills esistenti coinvolte/g, "$1 existing skills involved"],
  [/(\d+) nuovi elementi/g, "$1 new elements"],
  [
    /(\d+) suggerimenti su elementi bloccati/g,
    "$1 suggestions on locked elements",
  ],
  [/(\d+) conflitti tra fonti/g, "$1 conflicts between sources"],
  [/(\d+) elementi obsoleti/g, "$1 obsolete elements"],
  [/(\d+) aggiornamenti di fonte/g, "$1 source updates"],
  [/(\d+) modifiche\b/g, "$1 changes"],
  [/^(\S+): eliminata «(.*)»$/, "$1: deleted “$2”"],
  [
    /^(\S+): eliminato «(.*)» con il suo ramo$/,
    "$1: deleted “$2” with its branch",
  ],
  [/^La skill (\S+) è già eliminata$/, "Skill $1 is already deleted"],
  [/^Serve il ruolo AI Engineer$/, "The AI Engineer role is needed"],
  [/^Serve il ruolo AI Approver$/, "The AI Approver role is needed"],
  [/^Serve il ruolo Amministratore$/, "The Administrator role is needed"],
  [
    /^Accesso richiesto: entra con il tuo utente$/,
    "Sign-in needed: sign in with your user",
  ],
  [/^Nome utente o password non corretti$/, "Wrong user name or password"],
  [
    /^Troppi tentativi: riprova tra un minuto$/,
    "Too many attempts: try again in a minute",
  ],
  [
    /^La password deve avere almeno (\d+) caratteri$/,
    "The password must have at least $1 characters",
  ],
  [/^Esiste già un utente (\S+)$/, "A user $1 already exists"],
  [
    /^Nome utente non valido.*/,
    "Invalid user name: lower-case letters, digits and . _ @ - (at least 2 characters)",
  ],
  [/^Non puoi disattivare il tuo utente$/, "You cannot disable your own user"],
  [
    /^Serve almeno un amministratore attivo$/,
    "At least one active administrator is needed",
  ],
  [
    /^L'amministratore esiste già: entra con il tuo utente$/,
    "The administrator already exists: sign in with your user",
  ],
  // review labels
  [/^Nuovo nodo «(.*)»$/, "New node “$1”"],
  [/^Sposta «(.*)»$/, "Move “$1”"],
  [/^Elimina «(.*)»$/, "Delete “$1”"],
  [/^Elimina la skill$/, "Delete the skill"],
  [/^Nuova skill «(.*)» \((\w+)\)$/, "New skill “$1” ($2)"],
  [/^Rinomina (\S*) in «(.*)»$/, "Rename $1 to “$2”"],
  [/^Conflitto su /, "Conflict on "],
  [/ {2}← fonte /, "  ← source "],
  [/^Modifica (?=\w)/, "Edit "],
  // rationales
  [/^Dominio «(.*?)»: /, "Domain “$1”: "],
  [/(^|\. )Attività: /, "$1Activities: "],
  [/^Nuova fase per (\S+)$/, "New phase for $1"],
  [/^Nuovo elemento per (\S+)$/, "New element for $1"],
  [
    /^Non più presente in (\S+), ma confermato da altre fonti$/,
    "No longer in $1, but confirmed by other sources",
  ],
  [
    /^Elemento bloccato: solo suggerimento\. /,
    "Locked element: suggestion only. ",
  ],
  [/^Proposta da ([^:]+): /, "Proposed by $1: "],
  [/^Stessa regola, valori diversi per /, "Same rule, different values for "],
  [
    /^Testo simile con valori diversi: /,
    "Similar text with different values: ",
  ],
  [/^La nuova fonte aggiunge dettagli /, "The new source adds details "],
  [/, similarità (\d)/, ", similarity $1"],
  // best practice notes
  [/^Best practice, «(.*?)»: /, "Best practice, “$1”: "],
  [
    /descrizione d'uso non in terza persona: finisce nel prompt di sistema dell'agente/g,
    "description not in the third person: it goes into the agent's system prompt",
  ],
  [
    /la descrizione d'uso non dice quando usare la skill/g,
    "the description does not say when to use the skill",
  ],
  [/descrizione d'uso vuota/g, "empty description"],
  [
    /la descrizione d'uso contiene tag XML/g,
    "the description contains XML tags",
  ],
  [
    /descrizione d'uso di (\d+) caratteri \(massimo (\d+)\)/g,
    "description of $1 characters (maximum $2)",
  ],
  [
    /il nome contiene parole riservate: /g,
    "the name contains reserved words: ",
  ],
  [
    /meno di 3 frasi di test per verificare che gli agenti trovino la skill/g,
    "fewer than 3 test phrases to check that agents find the skill",
  ],
  [
    /(\d+) elementi con date o anni, da verificare che restino validi \(es\. /g,
    "$1 elements with dates or years, check they stay valid (e.g. ",
  ],
  [
    /circa (\d+) righe: oltre il limite consigliato, dividere la skill/g,
    "about $1 lines: over the recommended limit, split the skill",
  ],
  [/^Guida non raggiungibile: /, "Guide not reachable: "],
  [/^Modello linguistico non disponibile: /, "Language model not available: "],
  // skill warnings
  [
    /(\d+) passi: valutare la divisione in sotto-skill/g,
    "$1 steps: consider splitting into sub-skills",
  ],
  [
    /solo (\d+) passi: valutare l'accorpamento nella skill padre/g,
    "only $1 steps: consider merging into the parent skill",
  ],
  [
    /(\d+) ruoli nella procedura: valutare la divisione/g,
    "$1 roles in the procedure: consider splitting",
  ],
  // extraction checks
  [
    /^Da verificare, poco aderente al testo \((.*?), valori /,
    "To verify, not close to the text ($1, values ",
  ],
  [
    /^Da verificare, poco aderente al testo \((.*?), parole non presenti nel brano\)/,
    "To verify, not close to the text ($1, words not in the passage)",
  ],
  [
    /^Scartato perché non presente nel testo \((.*?), parole non presenti nel brano\)/,
    "Dropped because not in the text ($1, words not in the passage)",
  ],
  [
    /^Scartato perché non presente nel testo/,
    "Dropped because not in the text",
  ],
  [/: valori del testo non estratti: /, ": values in the text not extracted: "],
  [
    /^Alcune nuove attività sono state collocate in sottoprocessi esistenti: aggiorna a mano la /,
    "Some new activities were placed in existing sub-processes: update by hand the ",
  ],
  // errors
  [/^Skill (\S+) non trovata$/, "Skill $1 not found"],
  [
    /^Esiste già un nodo con codice (\S+)$/,
    "A node with code $1 already exists",
  ],
  [
    /^(.+) è già in elaborazione: attendi che finisca\.$/,
    "$1 is already being processed: wait for it to finish.",
  ],
  [/^Tool sconosciuti: /, "Unknown tools: "],
  [
    /^Il codice di un dominio è una lettera maiuscola, eventualmente seguita da 1-3 caratteri/,
    "A domain code is an upper-case letter, optionally followed by 1-3 characters",
  ],
  [
    /^Nessun modello linguistico configurato: nella pagina Impostazioni scegli il modello Ollama, oppure usa un'estrazione di riferimento \(golden YAML\)\.$/,
    "No language model configured: choose the Ollama model on the Settings page, or use a reference extraction (golden YAML).",
  ],
  [
    /^Nessun modello linguistico configurato: nella pagina Impostazioni inserisci la chiave API di Claude, oppure usa un'estrazione di riferimento \(golden YAML\)\.$/,
    "No language model configured: enter the Claude API key on the Settings page, or use a reference extraction (golden YAML).",
  ],
  [
    /^Ollama raggiungibile: (\d+) modelli installati\. Scegline uno\.$/,
    "Ollama reachable: $1 models installed. Choose one.",
  ],
  [
    /^Ollama raggiungibile, modello (\S+) installato\.$/,
    "Ollama reachable, model $1 installed.",
  ],
  [
    /^Ollama è raggiungibile ma il modello (\S+) non è installato/,
    "Ollama is reachable but model $1 is not installed",
  ],
  [/^Ollama non raggiungibile/, "Ollama not reachable"],
  [/^Claude non raggiungibile/, "Claude not reachable"],
  [
    /^Modello (\S+) non installato in Ollama/,
    "Model $1 not installed in Ollama",
  ],
];
