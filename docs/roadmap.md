# Roadmap

Lavori decisi ma non ancora avviati. Ogni voce diventa una milestone quando viene pianificata.

## M5 — Distribuzione on-premise per i clienti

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
