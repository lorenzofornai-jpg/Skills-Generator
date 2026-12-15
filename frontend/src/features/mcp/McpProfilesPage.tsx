import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  api,
  type McpProfile,
  type Platform,
  type ProfileInput,
  type Snippet,
} from "../../api";
import { lang, t } from "../../i18n";
import { AgentPrompt } from "../prompts/PromptEditor";
import {
  Badge,
  Empty,
  ErrorBox,
  Loading,
  Modal,
  PageHead,
  formatDate,
} from "../../ui";

export const PLATFORMS: { value: Platform; label: string }[] = [
  { value: "claude", label: "Claude.ai / Claude Desktop" },
  { value: "claude_code", label: "Claude Code" },
  { value: "chatgpt", label: "ChatGPT" },
  { value: "copilot_studio", label: "Microsoft Copilot Studio" },
  { value: "n8n", label: "n8n" },
  { value: "llama", label: "LLaMA / altri modelli" },
  { value: "other", label: "Altro client MCP" },
];
const platformLabel = (p: string) => {
  const label = PLATFORMS.find((x) => x.value === p)?.label;
  return label ? t(label) : p;
};

function SnippetList({
  snippets,
  apiKey,
}: {
  snippets: Snippet[];
  apiKey: string | null;
}) {
  const [active, setActive] = useState(0);
  const s = snippets[active];
  if (!s) return null;
  const content = apiKey
    ? s.content.replaceAll("{{API_KEY}}", apiKey)
    : s.content.replaceAll("{{API_KEY}}", t("<LA_TUA_CHIAVE>"));
  return (
    <div>
      <div className="tabs">
        {snippets.map((sn, i) => (
          <button
            key={sn.target}
            className={i === active ? "active" : ""}
            onClick={() => setActive(i)}
          >
            {sn.title.split(" — ")[0]}
          </button>
        ))}
      </div>
      <div className="row" style={{ marginBottom: 6 }}>
        <b className="grow">{s.title}</b>
        <button onClick={() => navigator.clipboard?.writeText(content)}>
          {t("Copia")}
        </button>
      </div>
      <pre className="md">{content}</pre>
      <p className="small muted">{s.notes}</p>
    </div>
  );
}

function ProfileForm({
  initial,
  onSubmit,
  submitting,
  submitLabel,
  lockAuth,
}: {
  initial: ProfileInput;
  onSubmit: (p: ProfileInput) => void;
  submitting: boolean;
  submitLabel: string;
  lockAuth?: boolean;
}) {
  const [form, setForm] = useState<ProfileInput>(initial);
  const [customTools, setCustomTools] = useState(
    initial.enabled_tools.length > 0,
  );
  const tools = useQuery({
    queryKey: ["mcp-tools"],
    queryFn: api.mcpTools,
    staleTime: Infinity,
  });
  const defaults = useQuery({
    queryKey: ["mcp-defaults"],
    queryFn: api.mcpDefaults,
    staleTime: Infinity,
  });
  const taxonomy = useQuery({ queryKey: ["taxonomy"], queryFn: api.taxonomy });
  const platformTools =
    defaults.data?.[form.platform] ?? defaults.data?.default ?? [];
  const set = <K extends keyof ProfileInput>(k: K, v: ProfileInput[K]) =>
    setForm({ ...form, [k]: v });
  const toggle = (list: string[], v: string) =>
    list.includes(v) ? list.filter((x) => x !== v) : [...list, v];
  const branches = (taxonomy.data ?? []).filter((n) => n.depth <= 2);

  return (
    <div>
      <div className="grid2">
        <label>
          <span className="small muted">{t("Nome")}</span>
          <input
            value={form.name}
            onChange={(e) => set("name", e.target.value)}
            placeholder={t("es. Agente acquisti n8n")}
          />
        </label>
        <label>
          <span className="small muted">{t("Piattaforma")}</span>
          <select
            value={form.platform}
            onChange={(e) => set("platform", e.target.value as Platform)}
          >
            {PLATFORMS.map((p) => (
              <option key={p.value} value={p.value}>
                {t(p.label)}
              </option>
            ))}
          </select>
        </label>
      </div>
      <label>
        <span className="small muted">{t("Descrizione")}</span>
        <input
          value={form.description ?? ""}
          onChange={(e) => set("description", e.target.value)}
        />
      </label>
      {!lockAuth && (
        <div className="grid2">
          <label>
            <span className="small muted">{t("Autenticazione")}</span>
            <select
              value={form.auth_type}
              onChange={(e) =>
                set("auth_type", e.target.value as ProfileInput["auth_type"])
              }
            >
              <option value="api_key">{t("Chiave API (Bearer)")}</option>
              <option value="oauth">
                {t("OAuth 2.1 (identity provider aziendale)")}
              </option>
            </select>
          </label>
          {form.auth_type === "oauth" && (
            <label>
              <span className="small muted">
                {t("Client id registrato nell'identity provider")}
              </span>
              <input
                value={form.oauth_client_id ?? ""}
                onChange={(e) => set("oauth_client_id", e.target.value)}
              />
            </label>
          )}
        </div>
      )}
      {form.platform === "claude" &&
        form.auth_type === "api_key" &&
        !lockAuth && (
          <div className="alert warn small">
            {t(
              "I connettori personalizzati di Claude.ai si collegano con OAuth: per Claude.ai scegli OAuth. La chiave API va bene per Claude Code, n8n, Copilot Studio e host LLaMA.",
            )}
          </div>
        )}

      <h3 style={{ marginTop: 12 }}>{t("Perimetro")}</h3>
      <p className="small muted">
        {t(
          "Rami della tassonomia visibili all'agente. Nessuna selezione = tutta la tassonomia.",
        )}
      </p>
      <div className="checks">
        {branches.map((n) => (
          <label
            key={n.code}
            className="check"
            style={{ paddingLeft: (n.depth - 1) * 16 }}
          >
            <input
              type="checkbox"
              checked={form.scope_node_codes.includes(n.code)}
              onChange={() =>
                set("scope_node_codes", toggle(form.scope_node_codes, n.code))
              }
            />
            <code>{n.code}</code> {n.name}
          </label>
        ))}
      </div>

      <h3 style={{ marginTop: 12 }}>{t("Tool")}</h3>
      <label className="check">
        <input
          type="checkbox"
          checked={!customTools}
          onChange={() => {
            setCustomTools(!customTools);
            set("enabled_tools", customTools ? [] : platformTools);
          }}
        />
        {t("Usa i tool predefiniti per {platform} ({n})", {
          platform: platformLabel(form.platform),
          n: platformTools.length,
        })}
      </label>
      <div className="checks">
        {(tools.data ?? [])
          .filter((tool) => tool.name !== "propose_skill_change")
          .map((tool) => {
            const on = customTools
              ? form.enabled_tools.includes(tool.name)
              : platformTools.includes(tool.name);
            return (
              <label key={tool.name} className="check" title={tool.description}>
                <input
                  type="checkbox"
                  disabled={!customTools}
                  checked={on}
                  onChange={() =>
                    set("enabled_tools", toggle(form.enabled_tools, tool.name))
                  }
                />
                <code>{tool.name}</code>
              </label>
            );
          })}
      </div>

      <h3 style={{ marginTop: 12 }}>{t("Permessi")}</h3>
      <label className="check">
        <input
          type="checkbox"
          checked={form.allow_proposals}
          onChange={(e) => set("allow_proposals", e.target.checked)}
        />
        {t(
          "L'agente può proporre modifiche (entrano in Revisione, mai pubblicate direttamente)",
        )}
      </label>
      <label className="check">
        <input
          type="checkbox"
          checked={form.include_drafts}
          onChange={(e) => set("include_drafts", e.target.checked)}
        />
        {t("Includi le skills in bozza")}
      </label>
      <label style={{ maxWidth: 240 }}>
        <span className="small muted">{t("Limite richieste al minuto")}</span>
        <input
          type="number"
          min={1}
          value={form.rate_limit_per_min}
          onChange={(e) => set("rate_limit_per_min", Number(e.target.value))}
        />
      </label>
      <button
        className="primary"
        disabled={
          !form.name.trim() ||
          submitting ||
          (form.auth_type === "oauth" && !form.oauth_client_id)
        }
        onClick={() =>
          onSubmit({
            ...form,
            enabled_tools: customTools ? form.enabled_tools : [],
          })
        }
      >
        {submitLabel}
      </button>
    </div>
  );
}

const EMPTY: ProfileInput = {
  name: "",
  description: "",
  platform: "claude_code",
  auth_type: "api_key",
  oauth_client_id: null,
  scope_node_codes: [],
  enabled_tools: [],
  include_drafts: false,
  allow_proposals: false,
  rate_limit_per_min: 120,
};

function KeyReveal({
  profile,
  apiKey,
  onClose,
}: {
  profile: McpProfile;
  apiKey: string | null;
  onClose: () => void;
}) {
  const snippets = useQuery({
    queryKey: ["snippets", profile.id, lang()],
    queryFn: () => api.snippets(profile.id),
  });
  return (
    <Modal onClose={onClose}>
      <div className="panel-head">
        <h2>{t("Profilo «{name}» pronto", { name: profile.name })}</h2>
        <button onClick={onClose}>{t("Chiudi")}</button>
      </div>
      {apiKey && (
        <div className="alert warn">
          <b>{t("Copia la chiave ora: non verrà più mostrata.")}</b>
          <div className="row" style={{ marginTop: 6 }}>
            <code className="grow" style={{ fontSize: 13 }}>
              {apiKey}
            </code>
            <button onClick={() => navigator.clipboard?.writeText(apiKey)}>
              {t("Copia")}
            </button>
          </div>
        </div>
      )}
      {snippets.data ? (
        <SnippetList snippets={snippets.data} apiKey={apiKey} />
      ) : (
        <Loading />
      )}
    </Modal>
  );
}

export function McpProfilesPage() {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [creating, setCreating] = useState(false);
  const [created, setCreated] = useState<{
    profile: McpProfile;
    api_key: string | null;
  } | null>(null);
  const list = useQuery({ queryKey: ["mcp-profiles"], queryFn: api.profiles });
  const create = useMutation({
    mutationFn: api.createProfile,
    onSuccess: (res) => {
      setCreated(res);
      setCreating(false);
      qc.invalidateQueries({ queryKey: ["mcp-profiles"] });
    },
  });

  return (
    <>
      <PageHead
        title={t("Profili MCP")}
        subtitle={t(
          "Ogni profilo collega una piattaforma di agenti: credenziale, perimetro della tassonomia, tool e permessi.",
        )}
        actions={
          <button className="primary" onClick={() => setCreating(!creating)}>
            {creating ? t("Annulla") : t("Nuovo profilo")}
          </button>
        }
      />
      {creating && (
        <div className="panel">
          <ProfileForm
            initial={EMPTY}
            onSubmit={(p) => create.mutate(p)}
            submitting={create.isPending}
            submitLabel={t("Crea profilo")}
          />
          <ErrorBox error={create.error} />
        </div>
      )}
      <ErrorBox error={list.error} />
      {list.isLoading ? (
        <Loading />
      ) : list.data?.length ? (
        <div className="panel">
          <table>
            <thead>
              <tr>
                <th>{t("Profilo")}</th>
                <th>{t("Piattaforma")}</th>
                <th>{t("Accesso")}</th>
                <th>{t("Perimetro")}</th>
                <th>{t("Tool")}</th>
                <th>{t("Chiamate 7 gg")}</th>
                <th>{t("Senza risultato")}</th>
              </tr>
            </thead>
            <tbody>
              {list.data.map((p) => (
                <tr
                  key={p.id}
                  className="clickable"
                  onClick={() => navigate(`/mcp-profiles/${p.id}`)}
                >
                  <td>
                    {p.name}{" "}
                    {!p.active && (
                      <Badge value="rejected" label={t("disattivato")} />
                    )}
                    {p.allow_proposals && (
                      <Badge value="pending" label={t("proposte")} />
                    )}
                  </td>
                  <td className="small">{platformLabel(p.platform)}</td>
                  <td className="small">
                    {p.auth_type === "oauth" ? (
                      `OAuth · ${p.oauth_client_id}`
                    ) : (
                      <code>{p.key_prefix}…</code>
                    )}
                  </td>
                  <td className="small">
                    {p.scope_node_codes.length
                      ? p.scope_node_codes.join(", ")
                      : t("tutto")}
                  </td>
                  <td className="small">{p.enabled_tools.length}</td>
                  <td>{p.calls_7d}</td>
                  <td>
                    {p.no_match_7d > 0 ? (
                      <Badge value="high" label={String(p.no_match_7d)} />
                    ) : (
                      "—"
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <Empty>
          {t(
            "Nessun profilo: creane uno per collegare Claude, ChatGPT, Copilot Studio, n8n o LLaMA.",
          )}
        </Empty>
      )}
      {created && (
        <KeyReveal
          profile={created.profile}
          apiKey={created.api_key}
          onClose={() => setCreated(null)}
        />
      )}
    </>
  );
}

export function McpProfileDetailPage() {
  const { id = "" } = useParams();
  const qc = useQueryClient();
  const [revealed, setRevealed] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const list = useQuery({ queryKey: ["mcp-profiles"], queryFn: api.profiles });
  const profile = list.data?.find((p) => p.id === id);
  const usage = useQuery({
    queryKey: ["usage", id],
    queryFn: () => api.usage(id),
    enabled: !!profile,
  });
  const snippets = useQuery({
    queryKey: ["snippets", id, lang()],
    queryFn: () => api.snippets(id),
    enabled: !!profile,
  });
  const refresh = () => qc.invalidateQueries({ queryKey: ["mcp-profiles"] });
  const patch = useMutation({
    mutationFn: (body: Partial<ProfileInput> & { active?: boolean }) =>
      api.patchProfile(id, body),
    onSuccess: () => {
      setEditing(false);
      refresh();
    },
  });
  const rotate = useMutation({
    mutationFn: () => api.rotateKey(id),
    onSuccess: (r) => (setRevealed(r.api_key), refresh()),
  });
  const initial = useMemo<ProfileInput | null>(
    () =>
      profile
        ? {
            name: profile.name,
            description: profile.description,
            platform: profile.platform,
            auth_type: profile.auth_type,
            oauth_client_id: profile.oauth_client_id,
            scope_node_codes: profile.scope_node_codes,
            enabled_tools: profile.custom_tools
              ? profile.enabled_tools.filter(
                  (tool) => tool !== "propose_skill_change",
                )
              : [],
            include_drafts: profile.include_drafts,
            allow_proposals: profile.allow_proposals,
            rate_limit_per_min: profile.rate_limit_per_min,
          }
        : null,
    [profile],
  );
  useEffect(() => setRevealed(null), [id]);

  if (list.isLoading) return <Loading />;
  if (!profile || !initial)
    return <ErrorBox error={t("Profilo non trovato")} />;
  const u = usage.data;

  return (
    <>
      <PageHead
        title={profile.name}
        subtitle={
          <>
            <Link to="/mcp-profiles">← {t("Profili MCP")}</Link> ·{" "}
            {platformLabel(profile.platform)} ·{" "}
            {profile.auth_type === "oauth" ? (
              `OAuth (${profile.oauth_client_id})`
            ) : (
              <code>{profile.key_prefix}…</code>
            )}{" "}
            ·{" "}
            {profile.active ? (
              <Badge value="published" label={t("attivo")} />
            ) : (
              <Badge value="rejected" label={t("disattivato")} />
            )}
          </>
        }
        actions={
          <>
            <button onClick={() => setEditing(!editing)}>
              {editing ? t("Annulla") : t("Modifica")}
            </button>
            {profile.auth_type === "api_key" && (
              <button
                disabled={rotate.isPending}
                onClick={() =>
                  confirm(
                    t(
                      "La chiave attuale smetterà di funzionare subito. Continuare?",
                    ),
                  ) && rotate.mutate()
                }
              >
                {t("Rigenera chiave")}
              </button>
            )}
            <button
              className={profile.active ? "danger" : ""}
              onClick={() =>
                profile.active
                  ? confirm(
                      t(
                        "Disattivare il profilo? Le sue credenziali verranno revocate.",
                      ),
                    ) && patch.mutate({ active: false })
                  : patch.mutate({ active: true })
              }
            >
              {profile.active ? t("Disattiva") : t("Riattiva")}
            </button>
          </>
        }
      />
      <ErrorBox error={patch.error || rotate.error} />
      {!profile.active && profile.auth_type === "api_key" && (
        <div className="alert warn">
          {t(
            "Profilo disattivato: per riattivarlo con una nuova chiave usa «Rigenera chiave».",
          )}
        </div>
      )}
      {revealed && (
        <div className="alert warn">
          <b>{t("Nuova chiave (mostrata solo ora):")}</b>{" "}
          <code>{revealed}</code>{" "}
          <button onClick={() => navigator.clipboard?.writeText(revealed)}>
            {t("Copia")}
          </button>
        </div>
      )}
      {editing && (
        <div className="panel">
          <ProfileForm
            initial={initial}
            lockAuth
            onSubmit={(p) => patch.mutate(p)}
            submitting={patch.isPending}
            submitLabel={t("Salva")}
          />
        </div>
      )}

      <div className="grid2">
        <div className="panel">
          <h2>{t("Utilizzo (30 giorni)")}</h2>
          {u ? (
            <>
              <div className="stats" style={{ margin: "10px 0" }}>
                <div className="stat">
                  <b>{u.calls}</b>
                  <span>{t("chiamate")}</span>
                </div>
                <div className="stat">
                  <b>{u.no_match_queries.reduce((a, g) => a + g.count, 0)}</b>
                  <span>{t("senza risultato")}</span>
                </div>
                {Object.entries(u.outcomes).map(([k, v]) => (
                  <div className="stat" key={k}>
                    <b>{v}</b>
                    <span>{t("esiti {k}", { k })}</span>
                  </div>
                ))}
              </div>
              <table>
                <tbody>
                  {Object.entries(u.by_tool)
                    .sort((a, b) => b[1] - a[1])
                    .map(([tool, n]) => (
                      <tr key={tool}>
                        <td>
                          <code>{tool}</code>
                        </td>
                        <td>{n}</td>
                      </tr>
                    ))}
                </tbody>
              </table>
              {u.top_skills.length > 0 && (
                <>
                  <h3 style={{ marginTop: 12 }}>{t("Skills consultate")}</h3>
                  {u.top_skills.map(([label, n]) => (
                    <div key={label} className="small">
                      <Link to={`/skills/${label.split(" ")[0]}`}>{label}</Link>{" "}
                      · {n}
                    </div>
                  ))}
                </>
              )}
            </>
          ) : (
            <Loading />
          )}
        </div>
        <div className="panel">
          <h2>{t("Lacune di copertura")}</h2>
          <p className="small muted">
            {t(
              "Richieste degli agenti senza una skill pertinente: indicano documenti da caricare o skills da completare.",
            )}
          </p>
          {u?.no_match_queries.length ? (
            <table>
              <tbody>
                {u.no_match_queries.map((g) => (
                  <tr key={g.query}>
                    <td>
                      {g.query || <span className="muted">{t("(vuota)")}</span>}
                    </td>
                    <td className="small">{g.count}×</td>
                    <td className="small muted">{formatDate(g.last)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <Empty>{t("Nessuna lacuna rilevata.")}</Empty>
          )}
        </div>
      </div>

      <div className="panel">
        <h2>{t("Prompt dell'agente")}</h2>
        <p className="small muted">
          {t(
            "Istruzioni per l'agente collegato a questo profilo: come trovare le skills, usarle e chiedere la validazione. La bozza segue la piattaforma del profilo, gli strumenti abilitati e le skills nel suo ambito.",
          )}
        </p>
        <AgentPrompt profileId={id} />
      </div>

      <div className="panel">
        <h2>{t("Collegamento")}</h2>
        <p className="small muted">
          {t(
            "La chiave non è memorizzata: nei comandi compare come <LA_TUA_CHIAVE>. Le interfacce delle piattaforme cambiano spesso: verifica i passaggi nella loro documentazione.",
          )}
        </p>
        {snippets.data && (
          <SnippetList snippets={snippets.data} apiKey={revealed} />
        )}
      </div>

      <div className="panel">
        <h2>{t("Chiamate recenti")}</h2>
        {u?.recent.length ? (
          <table>
            <tbody>
              {u.recent.map((r, i) => (
                <tr key={i}>
                  <td className="small">{formatDate(r.at)}</td>
                  <td>
                    <code>{r.tool}</code>{" "}
                    {r.no_match && (
                      <Badge value="high" label={t("nessun risultato")} />
                    )}
                  </td>
                  <td className="small muted">
                    {JSON.stringify(r.arguments).slice(0, 120)}
                  </td>
                  <td className="small">{r.ms} ms</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <Empty>{t("Nessuna chiamata.")}</Empty>
        )}
      </div>
    </>
  );
}
