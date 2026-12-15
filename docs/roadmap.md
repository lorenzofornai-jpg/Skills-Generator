# Roadmap

Lavori decisi ma non ancora avviati. Ogni voce diventa una milestone quando viene pianificata.

## M5 — Pubblicazione e validazione agentica (ADR 0008)

Da rivedere il disegno prima di iniziare. Fasi:

1. **Utenti, ruoli e pubblicazione**: accesso OIDC, ruoli AI Engineer / AI Approver / Amministratore,
   spazio di lavoro e versioni pubblicate, proposta e approvazione, MCP che serve solo il pubblicato,
   profilo sandbox, avviso «versione pubblicata superata dalla fonte».
2. **Uso e prompt** — fatto: le tre caselle d'uso (una skill solo di validazione non è servita come
   istruzioni, ma risponde a get_applicable_rules); prompt per skill e per agente su Copilot Studio, n8n,
   Claude, da modelli nella metodologia 1.8.0, modificabili e bloccati quando scritti da una persona.
3. **Validazione deterministica dell'azione**: contratto ricavato dalle regole, strumento MCP di
   validazione, esiti a quattro valori, registro delle decisioni, regole in memoria per versione.
4. **Approvazioni e code**: coda persistente (Procrastinate), pratiche di approvazione con scadenza ed
   escalation, idempotenza, permessi firmati; la coda delle elaborazioni passa sulla stessa base.
5. **Validazione dell'output e carico**: controlli deterministici e di giudizio, prova di carico sui numeri
   concordati.

## M6 — Distribuzione on-premise per i clienti

L'app è un servizio web multiutente: si installa una volta su un server del cliente (Windows Server o Linux)
e gli utenti la usano dal browser.

**Installer Windows (`setup.exe`)** — per clienti senza competenze Docker e per i progetti pilota.
- Python incluso, PostgreSQL con pgvector, ltree e pg_trgm, frontend già compilato.
- L'app come servizio di Windows: avvio automatico, migrazioni del database a ogni aggiornamento.
- Configurazione guidata: porta, chiave di cifratura dei segreti, primo amministratore.
- Ollama come componente facoltativo per chi non vuole chiamate esterne (senza GPU è lento).
- Strumento: Inno Setup o WiX; disinstallazione pulita che conserva i dati se richiesto.

**Pacchetto container** — per i reparti IT strutturati: Docker Compose e Helm (già in `deploy/`), da
completare con immagini pubblicate e guida di installazione.

**Prerequisiti commerciali e tecnici**
- Firma del codice: certificato intestato al produttore dell'app (non al cliente), usato per firmare ogni
  `setup.exe` e ogni aggiornamento.
- Licenza: chiave, numero di utenti, scadenza.
- Aggiornamenti: nuovo installer oppure avviso nell'app.
- Accesso con le credenziali aziendali (Active Directory / Entra ID via OIDC) al posto del nome libero.
- Backup automatico notturno del database e procedura di ripristino.
