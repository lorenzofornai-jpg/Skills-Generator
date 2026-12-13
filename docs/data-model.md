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
