import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  api,
  type Element,
  type Section,
  type SkillDetail,
  type SkillUsage,
} from "../../api";
import {
  Badge,
  ErrorBox,
  Loading,
  Modal,
  PageHead,
  SECTION_LABELS,
  describeCondition,
  formatDate,
  sectionLabel,
  typeLabel,
} from "../../ui";
import { t, tr } from "../../i18n";
import { SkillPrompts } from "../prompts/PromptEditor";

const KIND_BY_SECTION: Partial<Record<Section, string>> = {
  procedure: "step",
  rules: "rule",
  outputs: "output",
  prerequisites: "prerequisite",
  exceptions: "exception",
  controls: "control",
  glossary: "term",
};

function useSkillMutation<T>(code: string, fn: (vars: T) => Promise<unknown>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["skill", code] });
      qc.invalidateQueries({ queryKey: ["skill-prompts", code] });
      qc.invalidateQueries({ queryKey: ["skills"] });
      qc.invalidateQueries({ queryKey: ["changesets"] });
    },
  });
}

function ElementRow({ code, el }: { code: string; el: Element }) {
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(el.text);
  const save = useSkillMutation(code, (value: string) =>
    api.patchElement(code, el.key, { text: value }),
  );
  const toggleLock = useSkillMutation(code, () =>
    api.patchElement(code, el.key, { locked: !el.locked }),
  );
  const remove = useSkillMutation(code, () => api.deleteElement(code, el.key));
  const structured = el.structured ?? {};
  const invoke =
    typeof structured.invoke_skill === "string"
      ? structured.invoke_skill
      : null;

  return (
    <div
      className={`el ${el.locked ? "locked" : ""} ${editing ? "editing" : ""}`}
    >
      <div className="key">{el.key}</div>
      <div>
        {editing ? (
          <>
            <textarea
              value={text}
              autoFocus
              onChange={(e) => setText(e.target.value)}
            />
            <div className="row" style={{ marginTop: 6 }}>
              <button
                className="primary"
                disabled={!text.trim() || text === el.text || save.isPending}
                onClick={() =>
                  save.mutate(text.trim(), {
                    onSuccess: () => setEditing(false),
                  })
                }
              >
                {t("Salva")}
              </button>
              <button
                onClick={() => {
                  setText(el.text);
                  setEditing(false);
                }}
              >
                {t("Annulla")}
              </button>
              <span className="small muted">
                {t(
                  "Salvando, l'elemento viene bloccato: i prossimi caricamenti proporranno solo suggerimenti.",
                )}
              </span>
            </div>
            <ErrorBox error={save.error} />
          </>
        ) : (
          <div onDoubleClick={() => setEditing(true)}>
            {invoke ? (
              <>
                {el.text} → <Link to={`/skills/${invoke}`}>{invoke}</Link>
              </>
            ) : (
              el.text
            )}
          </div>
        )}
        {"condition" in structured && (
          <div className="cond">
            {t("SE")} {describeCondition(structured.condition)} →{" "}
            {String(structured.outcome ?? "")}
          </div>
        )}
        <div className="sources">
          {el.locked && <Badge value="locked" label={t("bloccato")} />}
          {el.sources.map((s, i) => (
            <span
              key={i}
              className="src"
              title={`${s.document_code} v${s.version}`}
            >
              {s.document_code}
              {s.locator}
            </span>
          ))}
          {el.sources.length === 0 && (
            <span className="src">{t("inserito a mano")}</span>
          )}
          {el.contradicted_by.map((s, i) => (
            <span
              key={`c${i}`}
              className="src contra"
              title={t(
                "Questa fonte afferma qualcosa di diverso (conflitto risolto in revisione)",
              )}
            >
              ≠ {s.document_code}
              {s.locator}
            </span>
          ))}
          {el.confidence > 0 && el.confidence < 0.6 && (
            <Badge value="high" label={`${t("confidenza")} ${el.confidence}`} />
          )}
        </div>
      </div>
      <div className="actions">
        <button
          className="ghost"
          title={t("Modifica")}
          onClick={() => setEditing(true)}
        >
          ✎
        </button>
        <button
          className="ghost"
          title={
            el.locked
              ? t("Sblocca: i caricamenti potranno aggiornarlo")
              : t("Blocca")
          }
          disabled={toggleLock.isPending}
          onClick={() => toggleLock.mutate(undefined)}
        >
          {el.locked ? "🔓" : "🔒"}
        </button>
        <button
          className="ghost danger"
          title={t("Rimuovi")}
          disabled={remove.isPending}
          onClick={() => {
            if (
              confirm(
                t("Rimuovere {key}? Resta nello storico delle versioni.", {
                  key: el.key,
                }),
              )
            )
              remove.mutate(undefined);
          }}
        >
          🗑
        </button>
      </div>
    </div>
  );
}

function AddElement({ code, section }: { code: string; section: Section }) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const add = useSkillMutation(code, () =>
    api.addElement(code, {
      section,
      text: text.trim(),
      kind: KIND_BY_SECTION[section] ?? "item",
    }),
  );
  if (!open)
    return (
      <button className="ghost small muted" onClick={() => setOpen(true)}>
        + {t("Aggiungi")}
      </button>
    );
  return (
    <div style={{ padding: "6px 10px 6px 64px" }}>
      <textarea
        value={text}
        autoFocus
        onChange={(e) => setText(e.target.value)}
        placeholder={t("Nuovo elemento")}
      />
      <div className="row" style={{ marginTop: 6 }}>
        <button
          className="primary"
          disabled={!text.trim() || add.isPending}
          onClick={() =>
            add.mutate(undefined, {
              onSuccess: () => {
                setText("");
                setOpen(false);
              },
            })
          }
        >
          {t("Aggiungi")}
        </button>
        <button onClick={() => setOpen(false)}>{t("Annulla")}</button>
      </div>
      <ErrorBox error={add.error} />
    </div>
  );
}

const USAGE_OPTIONS: { key: keyof SkillUsage; label: string; help: string }[] =
  [
    {
      key: "execute",
      label: "Esecuzione",
      help: "L'agente legge la skill e la segue per svolgere il suo compito.",
    },
    {
      key: "validate_action",
      label: "Validazione dell'azione",
      help: "Prima di agire, l'agente chiede all'app se può procedere con i dati che ha.",
    },
    {
      key: "validate_output",
      label: "Validazione dell'output",
      help: "Prima di consegnare un risultato, l'agente lo fa controllare dall'app.",
    },
  ];

/** What agents use the skill for (ADR 0008): at least one. */
function UsagePanel({ detail }: { detail: SkillDetail }) {
  const code = detail.document.code;
  const [usage, setUsage] = useState<SkillUsage>(detail.usage);
  const changed = USAGE_OPTIONS.some(
    (o) => usage[o.key] !== detail.usage[o.key],
  );
  const none = !USAGE_OPTIONS.some((o) => usage[o.key]);
  const save = useSkillMutation(code, () =>
    api.patchSkill(code, {
      usage_execute: usage.execute,
      usage_validate_action: usage.validate_action,
      usage_validate_output: usage.validate_output,
    }),
  );
  return (
    <div className="panel">
      <div className="panel-head">
        <h2>{t("Uso da parte degli agenti")}</h2>
        <button
          className="primary"
          disabled={!changed || none || save.isPending}
          onClick={() => save.mutate(undefined)}
        >
          {t("Salva uso")}
        </button>
      </div>
      <ErrorBox error={save.error} />
      <div className="stack" style={{ gap: 6 }}>
        {USAGE_OPTIONS.map((o) => (
          <label key={o.key} className="check">
            <input
              type="checkbox"
              checked={usage[o.key]}
              onChange={(e) =>
                setUsage({ ...usage, [o.key]: e.target.checked })
              }
            />
            <span>
              <b>{t(o.label)}</b>{" "}
              <span className="small muted">{t(o.help)}</span>
            </span>
          </label>
        ))}
      </div>
      {none ? (
        <div className="alert warn" style={{ marginTop: 8 }}>
          {t("Scegli almeno un uso.")}
        </div>
      ) : (
        !usage.execute && (
          <p className="small muted" style={{ marginTop: 8 }}>
            {t(
              "Senza «Esecuzione» gli agenti non ricevono questa skill come istruzioni: non compare nella ricerca né nelle risposte via MCP. Gli strumenti di validazione arriveranno con le prossime fasi.",
            )}
          </p>
        )
      )}
    </div>
  );
}

function MetadataPanel({ detail }: { detail: SkillDetail }) {
  const doc = detail.document;
  const [title, setTitle] = useState(doc.title);
  const [trigger, setTrigger] = useState(doc.trigger_description);
  const [owner, setOwner] = useState(doc.owner);
  const [tests, setTests] = useState(detail.trigger_tests.join("\n"));
  const testList = tests
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
  const changed: Record<string, unknown> = {};
  if (title.trim() !== doc.title) changed.title = title.trim();
  if (trigger.trim() !== doc.trigger_description)
    changed.trigger_description = trigger.trim();
  if (owner.trim() !== doc.owner) changed.owner = owner.trim();
  if (testList.join("\n") !== detail.trigger_tests.join("\n"))
    changed.trigger_tests = testList;
  const save = useSkillMutation(doc.code, () =>
    api.patchSkill(doc.code, changed),
  );
  const lockedLabel = (f: string) =>
    detail.locked_fields.includes(f) && (
      <Badge value="locked" label={t("bloccato")} />
    );

  return (
    <div className="panel">
      <div className="panel-head">
        <h2>{t("Metadati")}</h2>
        <button
          className="primary"
          disabled={!Object.keys(changed).length || save.isPending}
          onClick={() => save.mutate(undefined)}
        >
          {t("Salva metadati")}
        </button>
      </div>
      <ErrorBox error={save.error} />
      <div className="grid2">
        <label>
          <span className="small muted">
            {t("Titolo")} {lockedLabel("title")}
          </span>
          <input value={title} onChange={(e) => setTitle(e.target.value)} />
        </label>
        <label>
          <span className="small muted">Owner {lockedLabel("owner")}</span>
          <input
            value={owner}
            onChange={(e) => setOwner(e.target.value)}
            placeholder={t("es. Accounts Payable")}
          />
        </label>
      </div>
      <label>
        <span className="small muted">
          {t(
            "Quando usarla (trigger letto dagli agenti per scegliere la skill)",
          )}{" "}
          {lockedLabel("trigger_description")}
        </span>
        <textarea
          value={trigger}
          onChange={(e) => setTrigger(e.target.value)}
        />
      </label>
      <label>
        <span className="small muted">
          {t(
            "Frasi di test: richieste che devono ritrovare questa skill (una per riga)",
          )}{" "}
          {lockedLabel("trigger_tests")}
        </span>
        <textarea value={tests} onChange={(e) => setTests(e.target.value)} />
      </label>
    </div>
  );
}

export function SkillEditorPage() {
  const { code = "" } = useParams();
  const qc = useQueryClient();
  const [tab, setTab] = useState<"editor" | "md" | "prompts" | "versions">(
    "editor",
  );
  const [version, setVersion] = useState<string | null>(null);
  const detail = useQuery({
    queryKey: ["skill", code],
    queryFn: () => api.skill(code),
  });
  const methodology = useQuery({
    queryKey: ["methodology"],
    queryFn: api.methodology,
    staleTime: Infinity,
  });
  const navigate = useNavigate();
  const removeSkill = useMutation({
    mutationFn: () => api.deleteSkill(code),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["skills"] });
      qc.invalidateQueries({ queryKey: ["taxonomy"] });
      navigate("/skills");
    },
  });
  const versionMd = useQuery({
    queryKey: ["skill-version", code, version],
    queryFn: () => api.skillVersion(code, version!),
    enabled: !!version,
  });

  if (detail.isLoading) return <Loading />;
  if (!detail.data)
    return <ErrorBox error={detail.error ?? t("Skill non trovata")} />;
  const askDelete = () => {
    if (
      confirm(
        t(
          "Eliminare la skill {code} «{title}»? Sparisce da elenchi, ricerca, agenti ed export; le skill composite che la richiamano perdono quel passo. Lo storico resta.",
          {
            code: detail.data.document.code,
            title: detail.data.document.title,
          },
        ),
      )
    )
      removeSkill.mutate();
  };
  const doc = detail.data.document;
  // sections in the methodology's order, headings in the interface language
  const sections = (
    methodology.data?.skill.sections.map((s) => s.id) ??
    (Object.keys(SECTION_LABELS) as Section[])
  ).map((id) => ({ id, heading: sectionLabel(id) }));

  return (
    <>
      <PageHead
        title={doc.title}
        subtitle={
          <>
            <Link to="/skills">← Skills</Link> · <code>{doc.code}</code> ·{" "}
            {typeLabel(doc.type)} · v{doc.version} ·{" "}
            <Badge value={doc.status} /> · {t("nodo")}{" "}
            <Link to="/taxonomy">
              {doc.primary_node.code} {doc.primary_node.name}
            </Link>
          </>
        }
        actions={
          doc.status !== "deprecated" && (
            <button
              className="danger"
              disabled={removeSkill.isPending}
              onClick={askDelete}
            >
              {t("Elimina skill")}
            </button>
          )
        }
      />
      <ErrorBox error={removeSkill.error} />
      <div className="tabs">
        <button
          className={tab === "editor" ? "active" : ""}
          onClick={() => setTab("editor")}
        >
          Editor
        </button>
        <button
          className={tab === "md" ? "active" : ""}
          onClick={() => setTab("md")}
        >
          SKILL.md
        </button>
        <button
          className={tab === "prompts" ? "active" : ""}
          onClick={() => setTab("prompts")}
        >
          {t("Prompt per piattaforma")}
        </button>
        <button
          className={tab === "versions" ? "active" : ""}
          onClick={() => setTab("versions")}
        >
          {t("Versioni")} ({detail.data.versions.length})
        </button>
      </div>

      {tab === "editor" && (
        <>
          <UsagePanel key={"usage" + doc.version} detail={detail.data} />
          <MetadataPanel key={doc.version} detail={detail.data} />
          <div className="panel">
            <p className="small muted" style={{ marginTop: 0 }}>
              {t(
                "Doppio clic su un elemento per modificarlo. Ogni modifica crea una nuova versione e resta nello storico.",
              )}
            </p>
            {sections.map((s) => {
              const els = doc.elements.filter((e) => e.section === s.id);
              return (
                <div className="section" key={s.id}>
                  <div className="row">
                    <h3 className="grow">{s.heading}</h3>
                    <AddElement code={doc.code} section={s.id} />
                  </div>
                  {els.map((el) => (
                    <ElementRow
                      key={`${el.key}-${el.text}-${el.locked}`}
                      code={doc.code}
                      el={el}
                    />
                  ))}
                  {els.length === 0 && (
                    <div className="small muted" style={{ paddingLeft: 10 }}>
                      —
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </>
      )}

      {tab === "md" && (
        <div className="panel">
          <div className="panel-head">
            <span className="small muted">
              {t(
                "Vista generata dagli elementi strutturati (formato Agent Skills).",
              )}
            </span>
            <button
              onClick={() =>
                navigator.clipboard?.writeText(detail.data.markdown)
              }
            >
              {t("Copia")}
            </button>
          </div>
          <pre className="md">{detail.data.markdown}</pre>
        </div>
      )}

      {tab === "prompts" && <SkillPrompts code={doc.code} />}

      {tab === "versions" && (
        <div className="panel">
          <table>
            <thead>
              <tr>
                <th>{t("Versione")}</th>
                <th>{t("Data")}</th>
                <th>{t("Autore")}</th>
                <th>{t("Modifica")}</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {detail.data.versions.map((v) => (
                <tr key={v.version}>
                  <td>
                    <code>{v.version}</code>
                  </td>
                  <td className="small">{formatDate(v.published_at)}</td>
                  <td className="small">{v.created_by}</td>
                  <td className="small">{tr(v.changelog)}</td>
                  <td>
                    <button onClick={() => setVersion(v.version)}>
                      {t("Apri")}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {version && (
        <Modal onClose={() => setVersion(null)}>
          <div className="panel-head">
            <h2>
              {doc.code} v{version}
            </h2>
            <button onClick={() => setVersion(null)}>{t("Chiudi")}</button>
          </div>
          {versionMd.isLoading ? (
            <Loading />
          ) : (
            <pre className="md">{versionMd.data}</pre>
          )}
        </Modal>
      )}
    </>
  );
}
