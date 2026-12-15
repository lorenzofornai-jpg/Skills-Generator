import { lang, t } from "./i18n";
// Typed client for the Skills Generator REST API.

export type Section =
  | "scope"
  | "prerequisites"
  | "procedure"
  | "rules"
  | "outputs"
  | "exceptions"
  | "controls"
  | "related"
  | "resources"
  | "glossary"
  | "superseded";

export interface SourceRef {
  document_code: string;
  version: string;
  locator: string;
}

export interface Element {
  key: string;
  section: Section;
  kind: string;
  text: string;
  structured: Record<string, unknown> | null;
  locked: boolean;
  confidence: number;
  sources: SourceRef[];
  contradicted_by: SourceRef[];
}

export interface NodeRef {
  code: string;
  name: string;
  path: string;
}

export interface SkillDocument {
  code: string;
  name: string;
  title: string;
  type: string;
  status: string;
  version: string;
  owner: string;
  trigger_description: string;
  confidence: number;
  primary_node: NodeRef;
  secondary_nodes: NodeRef[];
  methodology_version: string;
  elements: Element[];
  resources: string[];
}

export interface PlatformPromptView {
  platform: string;
  label: string;
  text: string;
  locked: boolean; // the user's text; false = draft from the methodology's template
  paste_hint: string;
  updated_by: string | null;
  updated_at: string | null;
}

export interface SkillUsage {
  execute: boolean;
  validate_action: boolean;
  validate_output: boolean;
}

export interface SkillDetail {
  document: SkillDocument;
  usage: SkillUsage;
  trigger_tests: string[];
  locked_fields: string[];
  markdown: string;
  versions: {
    version: string;
    published_at: string;
    changelog: string;
    created_by: string | null;
  }[];
}

export interface SkillListItem {
  code: string;
  title: string;
  type: string;
  status: string;
  version: string;
  node_code: string | null;
  node_name: string | null;
  elements: number;
  locked_elements: number;
  confidence: number;
  updated_at: string;
  usage: SkillUsage;
  score: number | null;
}

export interface DomainInput {
  code: string;
  name: string;
  description: string;
}

export type NodeKind = "domain" | "process" | "subprocess";

export interface TaxonomyNode {
  code: string;
  name: string;
  kind: NodeKind;
  description: string;
  parent_code: string | null;
  depth: number;
  path: string;
  skills: number;
  aliases: string[];
  locked_fields: string[];
}

export type Decision = "pending" | "approved" | "auto_approved" | "rejected";
export type Risk = "low" | "high";

export interface Counts {
  total: number;
  pending: number;
  approved: number;
  rejected: number;
  applied: number;
  high_risk_pending: number;
}

export interface ChangesetView {
  id: string;
  origin: string;
  status: string;
  summary: string;
  /** extraction quality notes: elements dropped as not in the text, values not extracted */
  notes: string[];
  created_by: string;
  created_at: string;
  document: string | null;
  counts: Counts;
}

export interface OperationView {
  id: string;
  seq: number;
  op_type: string;
  target_type: string;
  group: string;
  label: string;
  payload: Record<string, unknown>;
  before: Record<string, unknown> | null;
  risk: Risk;
  decision: Decision;
  confidence: number;
  rationale: string;
  applied: boolean;
}

export interface ChangesetDetail extends ChangesetView {
  operations: OperationView[];
}

export interface Job {
  id: string;
  filename: string;
  status: "queued" | "running" | "done" | "duplicate" | "failed";
  done: number;
  total: number;
  message: string;
  phase: "" | "extracting" | "composing" | "reconciling" | "saving";
  uses_llm: boolean;
  llm_label: string;
  queue_position: number;
  changeset_id: string | null;
  created_at: string;
}

export interface DocumentOut {
  id: string;
  code: string;
  title: string;
  doc_type: string;
  authority_rank: number;
  versions: { version: string; uploaded_at: string; chunks: number }[];
}

export interface Methodology {
  version: string;
  skill: { sections: { id: Section; heading: string; numbered: boolean }[] };
}

export type Platform =
  | "claude"
  | "claude_code"
  | "chatgpt"
  | "copilot_studio"
  | "n8n"
  | "llama"
  | "other";

export interface McpProfile {
  id: string;
  name: string;
  description: string;
  platform: Platform;
  auth_type: "api_key" | "oauth";
  key_prefix: string | null;
  oauth_client_id: string | null;
  scope_node_codes: string[];
  enabled_tools: string[];
  custom_tools: boolean;
  include_drafts: boolean;
  allow_proposals: boolean;
  rate_limit_per_min: number;
  active: boolean;
  created_at: string;
  calls_7d: number;
  no_match_7d: number;
  last_call: string | null;
}

export interface ProfileInput {
  name: string;
  description?: string;
  platform: Platform;
  auth_type: "api_key" | "oauth";
  oauth_client_id?: string | null;
  scope_node_codes: string[];
  enabled_tools: string[];
  include_drafts: boolean;
  allow_proposals: boolean;
  rate_limit_per_min: number;
}

export interface Snippet {
  target: string;
  title: string;
  format: string;
  content: string;
  notes: string;
}

export interface Usage {
  calls: number;
  by_tool: Record<string, number>;
  top_skills: [string, number][];
  no_match_queries: { query: string; count: number; last: string }[];
  outcomes: Record<string, number>;
  recent: {
    at: string;
    tool: string;
    arguments: Record<string, unknown>;
    ms: number;
    no_match: boolean;
  }[];
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

const USER_KEY = "skillsgen.user";

export function currentUser(): string {
  try {
    return localStorage.getItem(USER_KEY) || "utente";
  } catch {
    return "utente";
  }
}

export function setCurrentUser(name: string): void {
  try {
    localStorage.setItem(USER_KEY, name);
  } catch {
    /* storage unavailable: keep default */
  }
}

async function request<T>(
  method: string,
  url: string,
  body?: unknown,
): Promise<T> {
  const init: RequestInit = { method, headers: { "X-User": currentUser() } };
  if (body instanceof FormData) {
    init.body = body;
  } else if (body !== undefined) {
    init.body = JSON.stringify(body);
    (init.headers as Record<string, string>)["Content-Type"] =
      "application/json";
  }
  let res: Response;
  try {
    res = await fetch(url, init);
  } catch {
    throw new ApiError(
      0,
      t(
        "Il server dell'APP non risponde: controlla che uvicorn sia avviato nel terminale.",
      ),
    );
  }
  if (res.status === 401 && !url.startsWith("/api/auth/")) {
    // the session expired or was revoked: show the login page
    window.dispatchEvent(new Event("sg-unauthorized"));
  }
  if (!res.ok) {
    // HTTP/2 has no status text: never show an empty error
    let detail =
      res.status >= 502
        ? t(
            "Il server dell'APP non risponde (errore {status}): controlla che uvicorn sia avviato nel terminale.",
            {
              status: res.status,
            },
          )
        : res.status >= 500
          ? t(
              "Errore del server ({status}): il dettaglio è nel terminale dove gira uvicorn.",
              { status: res.status },
            )
          : res.statusText || t("Errore {status}", { status: res.status });
    try {
      const data = await res.json();
      if (data.detail)
        detail =
          typeof data.detail === "string"
            ? data.detail
            : JSON.stringify(data.detail);
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, detail);
  }
  const type = res.headers.get("content-type") || "";
  return (
    type.includes("application/json") ? res.json() : res.text()
  ) as Promise<T>;
}

export type LlmProvider = "claude" | "ollama";

export interface LlmSettings {
  provider: LlmProvider;
  ready: boolean;
  anthropic_key_set: boolean;
  anthropic_key_source: "app" | "env" | "none";
  anthropic_key_hint: string;
  ollama_url: string;
  ollama_model: string;
}

/** anthropic_api_key: undefined = keep the stored key, "" = remove it, other = new key */
export interface LlmSettingsInput {
  provider: LlmProvider;
  anthropic_api_key?: string;
  ollama_url?: string;
  ollama_model?: string;
}

export interface BestPracticeProposal {
  topic: string;
  guide_says: string;
  app_does: string;
  change: string;
  where: string;
}

export interface BestPracticeResult {
  checked_at: string;
  source_url: string;
  methodology_version: string;
  changed: boolean;
  first_check: boolean;
  analysed: boolean;
  summary: string;
  proposals: BestPracticeProposal[];
}

export type Role = "ai_engineer" | "ai_approver" | "admin";

export interface Me {
  id: string | null;
  username: string;
  display_name: string;
  roles: Role[];
}

export interface AuthStatus {
  mode: "local" | "oidc" | "off";
  setup_required: boolean;
  user: Me | null;
}

export interface AppUser {
  id: string;
  username: string;
  display_name: string;
  email: string;
  roles: Role[];
  active: boolean;
  last_login_at: string | null;
}

export interface UserInput {
  username: string;
  display_name: string;
  email?: string;
  password: string;
  roles: Role[];
}

export type UserPatch = Partial<Omit<UserInput, "username">> & {
  active?: boolean;
};

export const api = {
  authStatus: () => request<AuthStatus>("GET", "/api/auth/status"),
  login: (username: string, password: string) =>
    request<Me>("POST", "/api/auth/login", { username, password }),
  logout: () => request<string>("POST", "/api/auth/logout"),
  setup: (body: {
    username: string;
    display_name: string;
    email?: string;
    password: string;
  }) => request<Me>("POST", "/api/auth/setup", body),
  users: () => request<AppUser[]>("GET", "/api/users"),
  createUser: (body: UserInput) => request<AppUser>("POST", "/api/users", body),
  patchUser: (id: string, body: UserPatch) =>
    request<AppUser>("PATCH", `/api/users/${id}`, body),
  bestPractices: () =>
    request<BestPracticeResult | null>(
      "GET",
      "/api/improvement/best-practices",
    ),
  checkBestPractices: () =>
    request<BestPracticeResult>(
      "POST",
      "/api/improvement/best-practices/check",
    ),
  llmSettings: () => request<LlmSettings>("GET", "/api/settings/llm"),
  saveLlmSettings: (body: LlmSettingsInput) =>
    request<LlmSettings>("PUT", "/api/settings/llm", body),
  testLlmSettings: (body: LlmSettingsInput) =>
    request<{ ok: boolean; message: string }>(
      "POST",
      "/api/settings/llm/test",
      body,
    ),
  ollamaModels: (url: string) =>
    request<string[]>(
      "GET",
      `/api/settings/llm/ollama-models?url=${encodeURIComponent(url)}`,
    ),
  methodology: () => request<Methodology>("GET", "/api/methodology"),
  documents: () => request<DocumentOut[]>("GET", "/api/documents"),
  upload: (file: File, golden?: File | null) => {
    const form = new FormData();
    form.append("file", file);
    if (golden) form.append("golden", golden);
    return request<Job>("POST", "/api/documents", form);
  },
  jobs: () => request<Job[]>("GET", "/api/jobs"),
  job: (id: string) => request<Job>("GET", `/api/jobs/${id}`),
  changesets: (status?: string) =>
    request<ChangesetView[]>(
      "GET",
      `/api/changesets${status ? `?status=${status}` : ""}`,
    ),
  changeset: (id: string) =>
    request<ChangesetDetail>("GET", `/api/changesets/${id}`),
  decide: (
    id: string,
    body: { decision: Decision; operation_ids?: string[]; only_risk?: Risk },
  ) =>
    request<{ changed: number }>(
      "POST",
      `/api/changesets/${id}/decisions`,
      body,
    ),
  resolve: (id: string, opId: string, resolution: "candidate" | "existing") =>
    request<void>(
      "POST",
      `/api/changesets/${id}/operations/${opId}/resolution`,
      { resolution },
    ),
  apply: (id: string, approveAll: boolean) =>
    request<{
      applied: number;
      pending: number;
      created_skills: string[];
      updated_skills: string[];
      status: string;
    }>("POST", `/api/changesets/${id}/apply`, { approve_all: approveAll }),
  skills: (params: { q?: string; node?: string } = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v) as [string, string][],
    );
    return request<SkillListItem[]>(
      "GET",
      `/api/skills${qs.toString() ? `?${qs}` : ""}`,
    );
  },
  skill: (code: string) => request<SkillDetail>("GET", `/api/skills/${code}`),
  skillVersion: (code: string, version: string) =>
    request<string>("GET", `/api/skills/${code}/versions/${version}`),
  patchSkill: (
    code: string,
    body: Partial<
      Pick<SkillDocument, "title" | "trigger_description" | "owner">
    > & {
      trigger_tests?: string[];
      usage_execute?: boolean;
      usage_validate_action?: boolean;
      usage_validate_output?: boolean;
    },
  ) => request<{ version: string }>("PATCH", `/api/skills/${code}`, body),
  patchElement: (
    code: string,
    key: string,
    body: Partial<Pick<Element, "text" | "section" | "kind" | "locked">>,
  ) =>
    request<{ version: string }>(
      "PATCH",
      `/api/skills/${code}/elements/${key}`,
      body,
    ),
  addElement: (
    code: string,
    body: { section: Section; text: string; kind?: string },
  ) =>
    request<{ version: string }>("POST", `/api/skills/${code}/elements`, body),
  deleteElement: (code: string, key: string) =>
    request<{ version: string }>(
      "DELETE",
      `/api/skills/${code}/elements/${key}`,
    ),
  taxonomy: () => request<TaxonomyNode[]>("GET", "/api/taxonomy"),
  mcpTools: () =>
    request<{ name: string; description: string }[]>("GET", "/api/mcp-tools"),
  mcpDefaults: () =>
    request<Record<string, string[]>>("GET", "/api/mcp-tools/defaults"),
  profiles: () => request<McpProfile[]>("GET", "/api/mcp-profiles"),
  createProfile: (body: ProfileInput) =>
    request<{ profile: McpProfile; api_key: string | null }>(
      "POST",
      "/api/mcp-profiles",
      body,
    ),
  patchProfile: (
    id: string,
    body: Partial<ProfileInput> & { active?: boolean },
  ) => request<McpProfile>("PATCH", `/api/mcp-profiles/${id}`, body),
  rotateKey: (id: string) =>
    request<{ profile: McpProfile; api_key: string | null }>(
      "POST",
      `/api/mcp-profiles/${id}/rotate-key`,
    ),
  skillPrompts: (code: string) =>
    request<PlatformPromptView[]>(
      "GET",
      `/api/prompts/skills/${code}?lang=${lang()}`,
    ),
  putSkillPrompt: (code: string, platform: string, text: string) =>
    request<PlatformPromptView[]>(
      "PUT",
      `/api/prompts/skills/${code}/${platform}?lang=${lang()}`,
      { text },
    ),
  resetSkillPrompt: (code: string, platform: string) =>
    request<PlatformPromptView[]>(
      "POST",
      `/api/prompts/skills/${code}/${platform}/reset?lang=${lang()}`,
    ),
  agentPrompt: (id: string) =>
    request<PlatformPromptView>(
      "GET",
      `/api/prompts/profiles/${id}?lang=${lang()}`,
    ),
  putAgentPrompt: (id: string, text: string) =>
    request<PlatformPromptView>(
      "PUT",
      `/api/prompts/profiles/${id}?lang=${lang()}`,
      { text },
    ),
  resetAgentPrompt: (id: string) =>
    request<PlatformPromptView>(
      "POST",
      `/api/prompts/profiles/${id}/reset?lang=${lang()}`,
    ),
  snippets: (id: string) =>
    request<Snippet[]>(
      "GET",
      `/api/mcp-profiles/${id}/snippets?lang=${lang()}`,
    ),
  usage: (id: string) => request<Usage>("GET", `/api/mcp-profiles/${id}/usage`),
  renameNode: (code: string, name: string) =>
    request<TaxonomyNode>("PATCH", `/api/taxonomy/${code}`, { name }),
  patchNode: (code: string, body: { name?: string; description?: string }) =>
    request<TaxonomyNode>("PATCH", `/api/taxonomy/${code}`, body),
  deleteNode: (code: string) =>
    request<string>("DELETE", `/api/taxonomy/${code}`),
  deleteSkill: (code: string) =>
    request<{ deleted: string; updated_skills: string[] }>(
      "DELETE",
      `/api/skills/${code}`,
    ),
  moveNode: (code: string, parentCode: string | null) =>
    request<TaxonomyNode>("POST", `/api/taxonomy/${code}/move`, {
      parent_code: parentCode,
    }),
  defaultDomains: () =>
    request<DomainInput[]>("GET", "/api/taxonomy/domains/defaults"),
  createDomain: (body: DomainInput) =>
    request<TaxonomyNode>("POST", "/api/taxonomy/domains", body),
  createChildNode: (
    parentCode: string,
    body: { name: string; description: string },
  ) =>
    request<TaxonomyNode>("POST", `/api/taxonomy/${parentCode}/children`, body),
  createSkill: (body: NewSkillInput) =>
    request<{ code: string }>("POST", "/api/skills", body),
};

export interface NewSkillInput {
  node_code: string;
  title: string;
  type: "procedural" | "decisional" | "reference";
  trigger_description: string;
}
