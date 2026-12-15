# Modello dati

Tutte le tabelle hanno `id` (UUID), `tenant_id`, `created_at`, `updated_at`. Definizione in
`backend/src/skillsgen/domain/models.py`.

## Tassonomia
- **TaxonomyNode**: `code` stabile leggibile (`C`, `C.01`, `C.01.03`; `P-01` per i processi creati prima dei domini),
  `kind` (domain · process · subprocess), `name`, `description`, `inclusion_criteria`,
  `exclusion_criteria`, `parent_id`, `path` (ltree), `depth`, `status` (active · deprecated · merged),
  `merged_into_id` (redirect), `locked`, `locked_fields`, `methodology_version`.
- **NodeAlias**: nomi alternativi e nomi precedenti di un nodo.

## Skills
- **Skill**: `code` (es. `SK-0142`), `name` (slug), `type` (procedural · decisional · reference · composite),
  `status` (draft · review · published · deprecated), `version` (semver), `owner`, `trigger_description`,
  `trigger_tests` (frasi che devono ritrovare la skill), `confidence`, `locked_fields`, `merged_into_id`.
- **SkillNodeLink**: skill ↔ nodo con ruolo `primary` / `secondary`.
- **SkillElement**: `section` (scope, prerequisites, procedure, rules, outputs, exceptions, controls, related,
  resources, glossary), `kind` (step, decision, rule, item…), `position`, `text`, `structured` (es. condizione
  di una regola), `locked`, `confidence`, `status`, `embedding`.
- **SkillVersion**: snapshot immutabile pubblicato, `changelog`, `changeset_id`.
- **SkillResource**: template, checklist, esempi (`references/`).

## Fonti
- **Document**: `code`, `title`, `doc_type`, `authority_rank` (gerarchia delle fonti).
- **DocumentVersion**: `version_label`, `file_uri`, `sha256`, `supersedes_id`.
- **Chunk**: brano con `locator` (es. `§4.2`, `p.12`), `text`, `content_hash`, `embedding`.
- **ElementSource**: elemento ↔ brano, `support` (supports · contradicts).

## Entità trasversali
- **Entity**: `kind` (role · system · kpi · policy · business_object · term), `name`, `aliases`, `description`.
- **EntityLink**: entità ↔ nodo / skill / elemento con `relation` (es. `responsible`, `uses`, `measures`).

## Modifiche
- **Changeset**: `origin` (upload · user · improvement · mcp_proposal), `status`, `document_version_id`, `summary`.
- **Operation**: `seq`, `op_type`, `target_type`, `target_id`, `payload`, `before`, `risk`, `decision`,
  `confidence`, `rationale`.

## Metodologia e piattaforme
- **MethodologyVersion**: `version`, `content` (schemi, prompt, soglie), `status`, `adr_ref`.
- **McpProfile**: `platform`, `auth_type` (api_key · oauth), `key_prefix`, `oauth_client_id`, `scope_node_codes`,
  `enabled_tools` (vuoto = predefiniti della piattaforma), `include_drafts`, `allow_proposals`, `rate_limit_per_min`, `active`.
- **McpCredential** (senza RLS, vedi ADR 0004): `kind` (api_key · oauth_client), `lookup` (SHA-256 o client id), `profile_id`, `tenant_id`.
- **ToolCallLog**: telemetria delle chiamate MCP (`tool`, `no_match`, `latency_ms`, `skill_codes`).
- **SkillOutcome**: esiti riportati dagli agenti.
- **ImprovementProposal**: proposte dell'auto-miglioramento con risultati delle eval.

## Pubblicazione e validazione (proposto, ADR 0008)

Non ancora implementato: è il modello da rivedere prima dello sviluppo.

- **AppUser** (implementato, migrazione 0010): `username`, `display_name`, `email`, `password_hash`
  (scrypt, account locali), `oidc_subject` (accesso aziendale, prossimo passo), `roles` (`ai_engineer`,
  `ai_approver`, `admin`), `active`, `last_login_at`. Impostazione del tenant prevista: l'autore può approvare
  la propria proposta (sì/no).
- **Uso dichiarato** (implementato, migrazione 0011): `usage_execute` (predefinito sì), `usage_validate_action`,
  `usage_validate_output`, almeno uno. Senza `usage_execute` la skill non è servita agli agenti come istruzioni.
- **Skill** (spazio di lavoro): si aggiungono `workspace_status` (draft · in_progress · proposed ·
  published · retired), `assignee_id`, `usage_execute`, `usage_validate_action`, `usage_validate_output`,
  `current_release_id`, `has_unpublished_changes`, `source_outdated` (la fonte ha cambiato regole della
  versione pubblicata).
- **SkillRelease**: versione pubblicata immutabile: `version`, `snapshot` (contenuto, uso, contratti, prompt),
  `methodology_version`, `proposed_by`, `approved_by`, `approved_at`, `changelog`, `supersedes_id`.
  Sostituisce `SkillVersion` come ciò che l'MCP serve.
- **PublicationRequest**: proposta di pubblicazione: `skill_id`, `workspace_version`, `status` (pending ·
  approved · rejected · withdrawn), `checklist` (esito dei controlli), `reviewer_id`, `comment`.
- **ActionContract**: schema dei dati per la validazione dell'azione (JSON Schema), `derived_from`
  (regole da cui sono ricavate le variabili), `locked_fields`.
- **OutputCheck**: controllo sull'output: `kind` (deterministic · judged), `definition` (regola o
  istruzione), `blocking`, `position`.
- **PlatformPrompt** (implementato, migrazione 0012): `skill_id` oppure `profile_id`, `platform`
  (copilot_studio · n8n · claude; per i profili anche generic), `text`, `locked`, `updated_by`,
  `methodology_version`. Esiste una riga solo per il testo scritto da una persona: senza riga, o con
  `locked = false`, l'app mostra la bozza resa dal modello della metodologia (`platform_prompts`), sempre
  aggiornata con i dati della skill o del profilo. Claude Code usa il modello «claude».
- **ValidationDecision**: registro delle decisioni: `profile_id`, `on_behalf_of`, `role`, `kind` (action ·
  output), `release_id`, `input`, `outcome` (allowed · denied · needs_approval · missing_info),
  `rules_applied`, `guarantee` (deterministic · judged), `latency_ms`, `idempotency_key`.
- **ApprovalRequest**: pratica di approvazione umana: `decision_id`, `approver_role`, `assignee_id`,
  `status` (open · approved · rejected · expired · escalated), `due_at`, `escalate_to`, `comment`.
- **Permit**: permesso firmato rilasciato con un esito «consentito»: `decision_id`, `scope` (azione e
  valori validati), `expires_at`, `revoked`.
- **McpProfile**: `include_drafts` diventa `sandbox` (vede lo spazio di lavoro, mai in produzione).
