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

## Stato M1 e limiti noti

- **Riconciliazione per nome** (non ancora per elemento): una skill con lo stesso titolo di una esistente
  (stesso verbo, nomi simili) la arricchisce; gli elementi con testo quasi identico aggiungono solo la fonte.
  Elementi simili ma riformulati vengono ancora aggiunti come nuovi: la riconciliazione completa qui sotto è M2.
- **Tassonomia iniziale semplice**: un nodo processo per documento e un nodo per attività. Le fasi intermedie
  e la riorganizzazione emergente sono M4.
- **Ordine delle fasi nella skill composita**: ordine di comparsa nel documento.
- **Ricerca solo lessicale** (pg_trgm + full-text): la parte semantica con embeddings arriva in M3.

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
