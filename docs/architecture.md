# Architettura

## Pipeline

| Fase | Modulo | Cosa fa |
|---|---|---|
| Caricamento | `ingestion` | riconosce documento nuovo o nuova versione, salva su storage, divide in brani (chunk) con locator |
| Estrazione | `extraction` | estrae da brani nuovi o modificati attività, passi, regole, ruoli, sistemi |
| Riconciliazione | `reconciliation`, `taxonomy` | abbina i candidati agli elementi esistenti e colloca le attività nella tassonomia |
| Revisione | `changesets` | presenta il changeset come diff; l'utente approva, modifica o rifiuta ogni operazione |
| Pubblicazione | `skills`, `changesets` | applica le operazioni, crea nuove versioni (semver) e changelog |
| Esposizione | `mcp`, `api`, `search` | server MCP e API REST con profili per piattaforma |

## Stato attuale e limiti noti

- **Riconciliazione per elemento (M2)**: matching lessicale, strutturale (stessi fatti nelle regole) e numerico;
  giudice euristico deterministico, oppure Claude per la fascia ambigua quando è configurata la chiave API.
  Gli elementi espressi in modo molto diverso (similarità bassa) non vengono ancora riconosciuti come uguali:
  la preselezione semantica con embeddings arriva in M3.
- **Skill di destinazione**: per nome dell'attività (stesso verbo) oppure per contenuto (la skill esistente
  che contiene già almeno metà degli elementi). L'estrazione riceve i titoli delle skills esistenti, così il
  modello riusa gli stessi nomi di attività.
- **Tassonomia iniziale semplice**: un nodo processo per documento e un nodo per attività (M4 la rende emergente).
- **Ordine delle fasi nella skill composita**: ordine di comparsa nel documento.
- **Ricerca solo lessicale** (pg_trgm + full-text, incluse le frasi di test): embeddings in M3.

## Riconciliazione per elemento

1. **Identità del documento**: codice, titolo, metadati, somiglianza → nuovo documento o nuova versione.
2. **Diff per brani** tra versioni: invariato, modificato, aggiunto, rimosso. Si rielaborano solo i brani cambiati.
3. **Impatto**: elementi le cui fonti puntano a brani modificati o rimossi vengono segnalati.
4. **Abbinamento** in tre stadi: preselezione (stessa skill, nodi vicini, top-k embedding), punteggio
   (lessicale, semantico, strutturale, confronto valori numerici), giudizio LLM.
   Classi: `identical`, `reworded`, `modified`, `new`, `contradiction`, `obsolete`.
5. **Matrice delle decisioni**

| Esito | Elemento libero | Elemento bloccato |
|---|---|---|
| identico / riformulato | aggiorna la fonte (auto) | aggiorna la fonte |
| modificato | proposta di modifica | solo suggerimento |
| brano rimosso | deprecazione proposta, salvo altre fonti | segnalazione |
| contraddizione | conflitto, proposta per gerarchia delle fonti | idem |
| nuovo | aggiunta alla skill più adatta o nuova skill | — |

6. **Rischio**: regole, soglie, controlli e ruoli = alto (sempre revisione umana); formulazione e fonti = basso
   (auto-approvabili se configurato).
7. **Versioni**: major se cambiano regole o controlli, minor se cambiano passi, patch per la formulazione.

Gerarchia delle fonti di default: Policy > SOP > Manuale > Linea guida > Flowchart (configurabile in `methodology/`).

**Regole del giudice euristico** (`reconciliation/matching.py`):
- stessa regola (stessi fatti nella condizione) con valori diversi, oppure testi simili in cui *ciascuna* parte
  contiene valori che l'altra non ha → **modificato** se la fonte è lo stesso documento (nuova versione),
  **contraddizione** se è un altro documento; un sottoinsieme di valori è solo un dettaglio omesso;
- similarità ≥ 0,92 → identico; ≥ 0,75 → riformulato, oppure modificato se la nuova fonte aggiunge dettagli.

**Conflitti**: l'operazione `flag_conflict` mostra le due versioni con la loro autorevolezza e una
raccomandazione (vince la fonte più autorevole, a parità la più recente; un elemento bloccato vince sempre).
Il revisore sceglie; la fonte perdente resta collegata come *in contraddizione* (`support = contradicts`),
così il disaccordo resta visibile e verificabile.

**Nuove versioni**: le fonti degli elementi i cui brani non sono cambiati passano alla nuova versione in
automatico; gli elementi dei brani modificati o rimossi che non trovano corrispondenza diventano obsoleti
(o restano, togliendo solo quella fonte, se confermati da altri documenti).

## Tassonomia emergente

**Fase 1 — avvio**: estrazione attività (verbo + oggetto, attore, sistema, input/output) → canonicalizzazione →
clustering agglomerativo su somiglianza combinata (semantica, oggetti di business, ruoli/sistemi, adiacenza nel
flusso) con vincoli forti dalla struttura esplicita (titoli, BPMN, gerarchie ARIS) → taglio in livelli
(3–9 figli, coesione alta) → nome, definizione e criteri di inclusione/esclusione per nodo.

**Fase 2 — aggiornamenti**: collocazione top-down con beam search sui criteri dei nodi → area di parcheggio
per le attività non collocate → controlli di salute (dividi, unisci, sposta) → stabilità (soglia di guadagno,
isteresi, tetto di operazioni, nodi bloccati come vincoli).

Le skills sono legate ai nodi (non ai livelli): seguono i nodi quando la tassonomia cambia.

## Esposizione MCP

| Gruppo | Tool |
|---|---|
| Ricerca | `find_skills`, `browse_taxonomy`, `resolve_term` |
| Esecuzione | `get_skill`, `get_skill_resource`, `get_process_context`, `get_applicable_rules`, `get_sources` |
| Sincronizzazione | `get_changes` |
| Feedback | `report_skill_outcome`, `propose_skill_change` (vanno in revisione) |

Resource `skill://{code}@{version}` e prompt `execute_skill`. Trasporti: Streamable HTTP (remoto) e stdio (locale).
Profili per piattaforma: tool attivi, perimetro di tassonomia, stati visibili, permesso di proposta, auth, limiti.

## Auto-miglioramento

Osserva (telemetria MCP, modifiche umane, esiti) → Ricerca (novità su MCP, Agent Skills, modelli) →
Proponi (scheda in stile ADR) → Valuta (eval suite, A/B in ombra) → Approva (umano) → Rilascia
(canary, migrazioni reversibili, rollback). L'agente di miglioramento legge la telemetria e scrive solo proposte;
non può modificare le regole di approvazione. Tetto di spesa API configurabile; disattivabile on-premise.

## Distribuzione

Un'immagine backend (API + MCP) e la stessa immagine per i worker; Postgres (pgvector, ltree, full-text),
storage S3 (MinIO), Keycloak (OIDC + OAuth 2.1 per MCP). Multi-tenant con Row Level Security.
