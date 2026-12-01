import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { api, type Element, type Section, type SkillDetail } from "../../api";
import {
  Badge,
  ErrorBox,
  Loading,
  Modal,
  PageHead,
  SECTION_LABELS,
  TYPE_LABELS,
  describeCondition,
  formatDate,
} from "../../ui";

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
      qc.invalidateQueries({ queryKey: ["skills"] });
      qc.invalidateQueries({ queryKey: ["changesets"] });
    },
  });
}

function ElementRow({ code, el }: { code: string; el: Element }) {
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(el.text);
  const save = useSkillMutation(code, (t: string) => api.patchElement(code, el.key, { text: t }));
  const toggleLock = useSkillMutation(code, () => api.patchElement(code, el.key, { locked: !el.locked }));
  const remove = useSkillMutation(code, () => api.deleteElement(code, el.key));
  const structured = el.structured ?? {};
  const invoke = typeof structured.invoke_skill === "string" ? structured.invoke_skill : null;

  return (
    <div className={`el ${el.locked ? "locked" : ""} ${editing ? "editing" : ""}`}>
      <div className="key">{el.key}</div>
      <div>
        {editing ? (
          <>
            <textarea value={text} autoFocus onChange={(e) => setText(e.target.value)} />
            <div className="row" style={{ marginTop: 6 }}>
              <button
                className="primary"
                disabled={!text.trim() || text === el.text || save.isPending}
                onClick={() => save.mutate(text.trim(), { onSuccess: () => setEditing(false) })}
              >
                Salva
              </button>
              <button
                onClick={() => {
                  setText(el.text);
                  setEditing(false);
                }}
              >
                Annulla
              </button>
              <span className="small muted">Salvando, l'elemento viene bloccato: i prossimi caricamenti proporranno solo suggerimenti.</span>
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
            SE {describeCondition(structured.condition)} → {String(structured.outcome ?? "")}
          </div>
        )}
        <div className="sources">
          {el.locked && <Badge value="locked" label="bloccato" />}
          {el.sources.map((s, i) => (
            <span key={i} className="src" title={`${s.document_code} v${s.version}`}>
              {s.document_code}
              {s.locator}
            </span>
          ))}
          {el.sources.length === 0 && <span className="src">inserito a mano</span>}
          {el.contradicted_by.map((s, i) => (
            <span key={`c${i}`} className="src contra" title="Questa fonte afferma qualcosa di diverso (conflitto risolto in revisione)">
              ≠ {s.document_code}
              {s.locator}
            </span>
          ))}
          {el.confidence > 0 && el.confidence < 0.6 && <Badge value="high" label={`confidenza ${el.confidence}`} />}
        </div>
      </div>
      <div className="actions">
        <button className="ghost" title="Modifica" onClick={() => setEditing(true)}>
          ✎
        </button>
        <button
          className="ghost"
          title={el.locked ? "Sblocca: i caricamenti potranno aggiornarlo" : "Blocca"}
          disabled={toggleLock.isPending}
          onClick={() => toggleLock.mutate(undefined)}
        >
          {el.locked ? "🔓" : "🔒"}
        </button>
        <button
          className="ghost danger"
          title="Rimuovi"
          disabled={remove.isPending}
          onClick={() => {
            if (confirm(`Rimuovere ${el.key}? Resta nello storico delle versioni.`)) remove.mutate(undefined);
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
    api.addElement(code, { section, text: text.trim(), kind: KIND_BY_SECTION[section] ?? "item" }),
  );
  if (!open)
    return (
      <button className="ghost small muted" onClick={() => setOpen(true)}>
        + Aggiungi
      </button>
    );
  return (
    <div style={{ padding: "6px 10px 6px 64px" }}>
      <textarea value={text} autoFocus onChange={(e) => setText(e.target.value)} placeholder="Nuovo elemento" />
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
          Aggiungi
        </button>
        <button onClick={() => setOpen(false)}>Annulla</button>
      </div>
      <ErrorBox error={add.error} />
    </div>
  );
}

function MetadataPanel({ detail }: { detail: SkillDetail }) {
  const doc = detail.document;
  const [title, setTitle] = useState(doc.title);
  const [trigger, setTrigger] = useState(doc.trigger_description);
  const [owner, setOwner] = useState(doc.owner);
  const [tests, setTests] = useState(detail.trigger_tests.join("\n"));
  const testList = tests.split("\n").map((t) => t.trim()).filter(Boolean);
  const changed: Record<string, unknown> = {};
  if (title.trim() !== doc.title) changed.title = title.trim();
  if (trigger.trim() !== doc.trigger_description) changed.trigger_description = trigger.trim();
  if (owner.trim() !== doc.owner) changed.owner = owner.trim();
  if (testList.join("\n") !== detail.trigger_tests.join("\n")) changed.trigger_tests = testList;
  const save = useSkillMutation(doc.code, () => api.patchSkill(doc.code, changed));
  const lockedLabel = (f: string) => detail.locked_fields.includes(f) && <Badge value="locked" label="bloccato" />;

  return (
    <div className="panel">
      <div className="panel-head">
        <h2>Metadati</h2>
        <button className="primary" disabled={!Object.keys(changed).length || save.isPending} onClick={() => save.mutate(undefined)}>
          Salva metadati
        </button>
      </div>
      <ErrorBox error={save.error} />
      <div className="grid2">
        <label>
          <span className="small muted">Titolo {lockedLabel("title")}</span>
          <input value={title} onChange={(e) => setTitle(e.target.value)} />
        </label>
        <label>
          <span className="small muted">Owner {lockedLabel("owner")}</span>
          <input value={owner} onChange={(e) => setOwner(e.target.value)} placeholder="es. Accounts Payable" />
        </label>
      </div>
      <label>
        <span className="small muted">
          Quando usarla (trigger letto dagli agenti per scegliere la skill) {lockedLabel("trigger_description")}
        </span>
        <textarea value={trigger} onChange={(e) => setTrigger(e.target.value)} />
      </label>
      <label>
        <span className="small muted">Frasi di test: richieste che devono ritrovare questa skill (una per riga) {lockedLabel("trigger_tests")}</span>
        <textarea value={tests} onChange={(e) => setTests(e.target.value)} />
      </label>
    </div>
  );
}

export function SkillEditorPage() {
  const { code = "" } = useParams();
  const [tab, setTab] = useState<"editor" | "md" | "versions">("editor");
  const [version, setVersion] = useState<string | null>(null);
  const detail = useQuery({ queryKey: ["skill", code], queryFn: () => api.skill(code) });
  const methodology = useQuery({ queryKey: ["methodology"], queryFn: api.methodology, staleTime: Infinity });
  const versionMd = useQuery({
    queryKey: ["skill-version", code, version],
    queryFn: () => api.skillVersion(code, version!),
    enabled: !!version,
  });

  if (detail.isLoading) return <Loading />;
  if (!detail.data) return <ErrorBox error={detail.error ?? "Skill non trovata"} />;
  const doc = detail.data.document;
  const sections = methodology.data?.skill.sections.map((s) => ({ id: s.id, heading: s.heading })) ??
    (Object.keys(SECTION_LABELS) as Section[]).map((id) => ({ id, heading: SECTION_LABELS[id] }));

  return (
    <>
      <PageHead
        title={doc.title}
        subtitle={
          <>
            <Link to="/skills">← Skills</Link> · <code>{doc.code}</code> · {TYPE_LABELS[doc.type] ?? doc.type} · v{doc.version} ·{" "}
            <Badge value={doc.status} /> · nodo{" "}
            <Link to="/taxonomy">
              {doc.primary_node.code} {doc.primary_node.name}
            </Link>
          </>
        }
      />
      <div className="tabs">
        <button className={tab === "editor" ? "active" : ""} onClick={() => setTab("editor")}>
          Editor
        </button>
        <button className={tab === "md" ? "active" : ""} onClick={() => setTab("md")}>
          SKILL.md
        </button>
        <button className={tab === "versions" ? "active" : ""} onClick={() => setTab("versions")}>
          Versioni ({detail.data.versions.length})
        </button>
      </div>

      {tab === "editor" && (
        <>
          <MetadataPanel key={doc.version} detail={detail.data} />
          <div className="panel">
            <p className="small muted" style={{ marginTop: 0 }}>
              Doppio clic su un elemento per modificarlo. Ogni modifica crea una nuova versione e resta nello storico.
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
                    <ElementRow key={`${el.key}-${el.text}-${el.locked}`} code={doc.code} el={el} />
                  ))}
                  {els.length === 0 && <div className="small muted" style={{ paddingLeft: 10 }}>—</div>}
                </div>
              );
            })}
          </div>
        </>
      )}

      {tab === "md" && (
        <div className="panel">
          <div className="panel-head">
            <span className="small muted">Vista generata dagli elementi strutturati (formato Agent Skills).</span>
            <button onClick={() => navigator.clipboard?.writeText(detail.data.markdown)}>Copia</button>
          </div>
          <pre className="md">{detail.data.markdown}</pre>
        </div>
      )}

      {tab === "versions" && (
        <div className="panel">
          <table>
            <thead>
              <tr>
                <th>Versione</th>
                <th>Data</th>
                <th>Autore</th>
                <th>Modifica</th>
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
                  <td className="small">{v.changelog}</td>
                  <td>
                    <button onClick={() => setVersion(v.version)}>Apri</button>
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
            <button onClick={() => setVersion(null)}>Chiudi</button>
          </div>
          {versionMd.isLoading ? <Loading /> : <pre className="md">{versionMd.data}</pre>}
        </Modal>
      )}
    </>
  );
}
