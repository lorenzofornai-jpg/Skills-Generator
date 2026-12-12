# ADR 0005 — Modello linguistico configurabile: Claude o Ollama on-premise

**Stato**: accettata · 2026-12-12

## Contesto
Molti clienti non possono inviare le proprie procedure a un servizio esterno. L'app deve poter lavorare con
un modello open-source installato in azienda, senza perdere Claude dove è consentito, e la scelta deve
essere fatta da un amministratore nell'app, non modificando file sul server.

## Decisione
- Il modello si sceglie per tenant nella pagina **Impostazioni** (tabella `llm_settings`, con Row Level
  Security): `claude` oppure `ollama`. In assenza di impostazioni vale la configurazione d'ambiente
  (`SKILLSGEN_ANTHROPIC_API_KEY`), come prima.
- `OllamaClient` implementa la stessa interfaccia `LLMClient` di Claude: estrazione, metadati delle skills e
  giudizio di riconciliazione funzionano con entrambi senza altre modifiche. L'output strutturato usa il
  parametro `format` di Ollama con lo schema JSON, validato di nuovo con Pydantic, con un nuovo tentativo
  se il JSON non è valido.
- Con Ollama tutte le attività usano il modello scelto nelle impostazioni; i modelli per attività definiti
  nella metodologia (`models`) valgono per Claude.
- La chiave API di Claude è salvata **cifrata** (Fernet, chiave da `SKILLSGEN_SECRET_KEY` o generata in
  `data_dir/secret.key`) e l'API non la restituisce mai: espone solo se è impostata, da dove viene e gli
  ultimi quattro caratteri.
- Passare a Ollama non cancella la chiave di Claude: si può tornare indietro in qualsiasi momento.

## Conseguenze
- Gli schemi di output strutturato non possono essere ricorsivi (vincolo di Claude, e la conversione in
  grammatica di Ollama li gestisce male): già garantito da un test.
- La qualità dipende dal modello locale: va misurata con `evals/` prima di usarlo in produzione.
- Senza GPU l'estrazione di un documento lungo può richiedere più di mezz'ora.
- Se `SKILLSGEN_SECRET_KEY` cambia, la chiave salvata non è più leggibile e va reinserita (l'app lo mostra
  come "nessuna chiave").
- La pagina Impostazioni non ha ancora un controllo d'accesso dedicato: arriva con l'autenticazione
  dell'interfaccia (OIDC), come il resto dell'app.
