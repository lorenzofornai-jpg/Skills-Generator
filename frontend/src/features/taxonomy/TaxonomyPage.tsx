import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import {
  api,
  type DomainInput,
  type NodeKind,
  type TaxonomyNode,
} from "../../api";
import { t } from "../../i18n";
import { useHasRole } from "../auth/auth";
import { NewSkillForm } from "../skills/NewSkill";
import { Badge, Empty, ErrorBox, Loading, PageHead, typeLabel } from "../../ui";

const KIND_LABELS: Record<NodeKind, string> = {
  domain: "Dominio",
  process: "Processo",
  subprocess: "Sottoprocesso",
};

interface TreeNode extends TaxonomyNode {
  children: TreeNode[];
  branchSkills: number; // skills of the node and of everything below it
}

function buildTree(nodes: TaxonomyNode[]): TreeNode[] {
  const branchSkills = (node: TaxonomyNode) =>
    nodes
      .filter((n) => n.path === node.path || n.path.startsWith(node.path + "."))
      .reduce((sum, n) => sum + n.skills, 0);
  const byCode = new Map<string, TreeNode>(
    nodes.map((n) => [
      n.code,
      { ...n, children: [], branchSkills: branchSkills(n) },
    ]),
  );
  const roots: TreeNode[] = [];
  for (const n of byCode.values()) {
    const parent = n.parent_code ? byCode.get(n.parent_code) : undefined;
    (parent ? parent.children : roots).push(n);
  }
  // domains first, in the order the user created them
  return roots.sort(
    (a, b) => Number(b.kind === "domain") - Number(a.kind === "domain"),
  );
}

function Branch({
  nodes,
  selected,
  onSelect,
}: {
  nodes: TreeNode[];
  selected: string | null;
  onSelect: (c: string) => void;
}) {
  return (
    <ul>
      {nodes.map((n) => (
        <li key={n.code}>
          <div
            className={`node ${n.kind} ${selected === n.code ? "selected" : ""}`}
            onClick={() => onSelect(n.code)}
          >
            <span className="code">{n.code}</span>
            <span className="grow">{n.name}</span>
            <span className={`kind kind-${n.kind}`}>
              {t(KIND_LABELS[n.kind])}
            </span>
            {n.locked_fields.includes("name") && (
              <Badge value="locked" label={t("nome bloccato")} />
            )}
            {n.branchSkills > 0 && (
              <Link
                className="small"
                to={`/skills?node=${encodeURIComponent(n.code)}`}
                onClick={(e) => e.stopPropagation()}
                title={t("Apri le skills di questo ramo")}
              >
                {t("{n} skill", { n: n.branchSkills })}
              </Link>
            )}
          </div>
          {n.children.length > 0 && (
            <Branch
              nodes={n.children}
              selected={selected}
              onSelect={onSelect}
            />
          )}
        </li>
      ))}
    </ul>
  );
}

function useInvalidate() {
  const qc = useQueryClient();
  return () => {
    qc.invalidateQueries({ queryKey: ["taxonomy"] });
    qc.invalidateQueries({ queryKey: ["skills"] });
  };
}

/** Level 1 belongs to the user: offered as the methodology's three standard domains, editable later. */
function DomainSetup() {
  const invalidate = useInvalidate();
  const defaults = useQuery({
    queryKey: ["default-domains"],
    queryFn: api.defaultDomains,
  });
  const [custom, setCustom] = useState<DomainInput>({
    code: "",
    name: "",
    description: "",
  });
  const createAll = useMutation({
    mutationFn: async () => {
      for (const d of defaults.data ?? []) await api.createDomain(d);
    },
    onSuccess: invalidate,
  });
  const createOne = useMutation({
    mutationFn: () => api.createDomain(custom),
    onSuccess: () => {
      setCustom({ code: "", name: "", description: "" });
      invalidate();
    },
  });
  return (
    <div className="panel">
      <h3>{t("Livello 1: i domini dei processi")}</h3>
      <p className="muted">
        {t(
          "Il primo livello della tassonomia lo decidi tu. Ogni processo ricavato dai documenti viene proposto sotto il dominio il cui cliente finale coincide con chi riceve il risultato del processo; i livelli successivi (processi e sottoprocessi) li costruisce l'app. Puoi rinominare i domini e cambiarne la descrizione quando vuoi.",
        )}
      </p>
      {defaults.data && defaults.data.length > 0 && (
        <>
          <table>
            <tbody>
              {defaults.data.map((d) => (
                <tr key={d.code}>
                  <td>
                    <code>{d.code}</code>
                  </td>
                  <td>
                    <b>{d.name}</b>
                    <div className="small muted">{d.description}</div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="row" style={{ marginTop: 10 }}>
            <button
              className="primary"
              onClick={() => createAll.mutate()}
              disabled={createAll.isPending}
            >
              {createAll.isPending
                ? t("Creazione…")
                : t("Usa questi tre domini")}
            </button>
          </div>
          <ErrorBox error={createAll.error} />
        </>
      )}
      <details style={{ marginTop: 14 }}>
        <summary className="small">
          {t("Oppure definisci un dominio diverso")}
        </summary>
        <DomainForm value={custom} onChange={setCustom} />
        <button
          onClick={() => createOne.mutate()}
          disabled={
            !custom.code.trim() || !custom.name.trim() || createOne.isPending
          }
        >
          {t("Aggiungi dominio")}
        </button>
        <ErrorBox error={createOne.error} />
      </details>
    </div>
  );
}

function DomainForm({
  value,
  onChange,
}: {
  value: DomainInput;
  onChange: (v: DomainInput) => void;
}) {
  return (
    <div
      style={{
        display: "grid",
        gridTemplateColumns: "90px 1fr",
        gap: 8,
        margin: "10px 0",
      }}
    >
      <input
        placeholder={t("Codice")}
        maxLength={4}
        value={value.code}
        onChange={(e) =>
          onChange({ ...value, code: e.target.value.toUpperCase() })
        }
      />
      <input
        placeholder={t("Nome, es. Processi core")}
        value={value.name}
        onChange={(e) => onChange({ ...value, name: e.target.value })}
      />
      <span />
      <textarea
        rows={2}
        placeholder={t(
          "Cliente finale e cosa comprende: serve all'app per collocare i processi",
        )}
        value={value.description}
        onChange={(e) => onChange({ ...value, description: e.target.value })}
      />
    </div>
  );
}

function AddDomain() {
  const invalidate = useInvalidate();
  const [open, setOpen] = useState(false);
  const [value, setValue] = useState<DomainInput>({
    code: "",
    name: "",
    description: "",
  });
  const create = useMutation({
    mutationFn: () => api.createDomain(value),
    onSuccess: () => {
      setOpen(false);
      setValue({ code: "", name: "", description: "" });
      invalidate();
    },
  });
  if (!open)
    return (
      <button
        className="small"
        onClick={() => setOpen(true)}
        style={{ marginTop: 10 }}
      >
        + {t("Aggiungi dominio")}
      </button>
    );
  return (
    <div style={{ marginTop: 10 }}>
      <DomainForm value={value} onChange={setValue} />
      <div className="row">
        <button
          className="primary"
          onClick={() => create.mutate()}
          disabled={!value.code || !value.name || create.isPending}
        >
          {t("Aggiungi")}
        </button>
        <button onClick={() => setOpen(false)}>{t("Annulla")}</button>
      </div>
      <ErrorBox error={create.error} />
    </div>
  );
}

function DeleteNode({
  node,
  nodes,
  onDeleted,
}: {
  node: TaxonomyNode;
  nodes: TaxonomyNode[];
  onDeleted: () => void;
}) {
  const invalidate = useInvalidate();
  const branch = nodes.filter(
    (n) => n.path === node.path || n.path.startsWith(node.path + "."),
  );
  const skills = branch.reduce((sum, n) => sum + n.skills, 0);
  const remove = useMutation({
    mutationFn: () => api.deleteNode(node.code),
    onSuccess: () => {
      invalidate();
      onDeleted();
    },
  });
  const ask = () => {
    const what = t("Eliminare «{name}» ({code})?", {
      name: node.name,
      code: node.code,
    });
    const branchNote =
      branch.length > 1 || skills > 0
        ? " " +
          t(
            "Insieme al nodo vengono eliminati {nodes} nodi figli e {skills} skills del ramo.",
            {
              nodes: branch.length - 1,
              skills,
            },
          )
        : "";
    const keep =
      " " + t("Lo storico resta e i codici non vengono riassegnati.");
    if (confirm(what + branchNote + keep)) remove.mutate();
  };
  return (
    <>
      <h3 style={{ marginTop: 16 }}>{t("Elimina")}</h3>
      <div className="row" style={{ gap: 8, alignItems: "center" }}>
        <button className="danger" disabled={remove.isPending} onClick={ask}>
          {t("Elimina nodo")}
        </button>
        <span className="small muted">
          {branch.length > 1 || skills > 0
            ? t("Elimina anche {nodes} nodi figli e {skills} skills.", {
                nodes: branch.length - 1,
                skills,
              })
            : t("Il nodo è vuoto.")}
        </span>
      </div>
      <ErrorBox error={remove.error} />
    </>
  );
}

/** A process under a domain, a sub-process under a process: written by hand. */
function AddChild({
  node,
  onCreated,
}: {
  node: TaxonomyNode;
  onCreated: (code: string) => void;
}) {
  const invalidate = useInvalidate();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const label =
    node.kind === "domain"
      ? t("Aggiungi processo")
      : t("Aggiungi sottoprocesso");
  const create = useMutation({
    mutationFn: () =>
      api.createChildNode(node.code, {
        name: name.trim(),
        description: description.trim(),
      }),
    onSuccess: (created) => {
      invalidate();
      onCreated(created.code);
    },
  });
  if (!open)
    return (
      <button className="small" onClick={() => setOpen(true)}>
        + {label}
      </button>
    );
  return (
    <div className="stack" style={{ gap: 8 }}>
      <input
        placeholder={t("Nome")}
        value={name}
        onChange={(e) => setName(e.target.value)}
      />
      <textarea
        rows={2}
        placeholder={t("Descrizione (facoltativa)")}
        value={description}
        onChange={(e) => setDescription(e.target.value)}
      />
      <div className="row">
        <button
          className="primary"
          disabled={!name.trim() || create.isPending}
          onClick={() => create.mutate()}
        >
          {label}
        </button>
        <button onClick={() => setOpen(false)}>{t("Annulla")}</button>
      </div>
      <ErrorBox error={create.error} />
    </div>
  );
}

function AddSkill({ node }: { node: TaxonomyNode }) {
  const [open, setOpen] = useState(false);
  if (node.kind === "domain") return null;
  return open ? (
    <NewSkillForm nodeCode={node.code} onCancel={() => setOpen(false)} />
  ) : (
    <button className="small" onClick={() => setOpen(true)}>
      + {t("Nuova skill")}
    </button>
  );
}

function MoveNode({
  node,
  nodes,
  onMoved,
}: {
  node: TaxonomyNode;
  nodes: TaxonomyNode[];
  onMoved: (code: string) => void;
}) {
  const invalidate = useInvalidate();
  const [parent, setParent] = useState("");
  // not itself, not its descendants, not its current parent
  const targets = nodes.filter(
    (n) =>
      n.code !== node.code &&
      n.code !== node.parent_code &&
      !(n.path === node.path || n.path.startsWith(node.path + ".")),
  );
  const move = useMutation({
    mutationFn: () => api.moveNode(node.code, parent || null),
    onSuccess: (moved) => {
      invalidate();
      onMoved(moved.code);
    },
  });
  if (node.kind === "domain") return null;
  return (
    <>
      <h3 style={{ marginTop: 16 }}>{t("Sposta")}</h3>
      <div className="row" style={{ gap: 8, alignItems: "center" }}>
        <select
          value={parent}
          onChange={(e) => setParent(e.target.value)}
          style={{ flex: 1 }}
        >
          <option value="">{t("Scegli il nuovo padre…")}</option>
          {targets.map((n) => (
            <option key={n.code} value={n.code}>
              {"\u00a0\u00a0".repeat(n.depth - 1)}
              {n.code} · {n.name}
            </option>
          ))}
        </select>
        <button
          disabled={!parent || move.isPending}
          onClick={() => move.mutate()}
        >
          {t("Sposta")}
        </button>
      </div>
      <ErrorBox error={move.error} />
      <p className="small muted">
        {t(
          "Il nodo si sposta con tutti i suoi figli e le skills collegate. I codici vengono ricalcolati; i vecchi codici restano come alias, quindi profili MCP e agenti che li usano continuano a funzionare.",
        )}
      </p>
    </>
  );
}

function NodePanel({
  node,
  nodes,
  onMoved,
}: {
  node: TaxonomyNode;
  nodes: TaxonomyNode[];
  onMoved: (code: string) => void;
}) {
  const invalidate = useInvalidate();
  const canEdit = useHasRole("ai_engineer");
  const [name, setName] = useState(node.name);
  const [description, setDescription] = useState(node.description);
  const skills = useQuery({
    queryKey: ["skills", { node: node.code }],
    queryFn: () => api.skills({ node: node.code }),
  });
  const save = useMutation({
    mutationFn: () =>
      api.patchNode(node.code, {
        name: name.trim() !== node.name ? name.trim() : undefined,
        description:
          description.trim() !== node.description
            ? description.trim()
            : undefined,
      }),
    onSuccess: invalidate,
  });
  const changed =
    (name.trim() && name.trim() !== node.name) ||
    description.trim() !== node.description;
  return (
    <div className="panel">
      <h3>
        {node.code}{" "}
        <span className={`kind kind-${node.kind}`}>
          {t(KIND_LABELS[node.kind])}
        </span>
      </h3>
      <label>
        <span className="small muted">{t("Nome")}</span>
        <input value={name} onChange={(e) => setName(e.target.value)} />
      </label>
      <label>
        <span className="small muted">
          {t("Descrizione")}
          {node.kind === "domain" &&
            ` ${t("(chi è il cliente finale: l'app la usa per collocare i processi)")}`}
        </span>
        <textarea
          rows={3}
          value={description}
          onChange={(e) => setDescription(e.target.value)}
        />
      </label>
      <div className="row" style={{ margin: "8px 0" }}>
        <button
          className="primary"
          disabled={!changed || save.isPending}
          onClick={() => save.mutate()}
        >
          {t("Salva")}
        </button>
      </div>
      <ErrorBox error={save.error} />
      {node.aliases.length > 0 && (
        <p className="small">
          <b>Alias:</b> {node.aliases.join(", ")}
        </p>
      )}
      <p className="small muted">
        {t(
          "Rinominando, il vecchio nome resta come alias e nome e descrizione vengono bloccati: le riorganizzazioni automatiche non li cambieranno.",
        )}
      </p>
      {canEdit && (
        <>
          <h3 style={{ marginTop: 16 }}>{t("Aggiungi")}</h3>
          <div className="stack" style={{ gap: 8, alignItems: "flex-start" }}>
            <AddChild node={node} onCreated={onMoved} />
            <AddSkill node={node} />
          </div>
        </>
      )}
      <MoveNode node={node} nodes={nodes} onMoved={onMoved} />
      <DeleteNode node={node} nodes={nodes} onDeleted={() => onMoved("")} />
      <h3 style={{ marginTop: 16 }}>{t("Skills nel ramo")}</h3>
      {skills.data?.length ? (
        <table>
          <tbody>
            {skills.data.map((s) => (
              <tr key={s.code}>
                <td>
                  <code>{s.code}</code>
                </td>
                <td>
                  <Link to={`/skills/${s.code}`}>{s.title}</Link>
                </td>
                <td className="small muted">{typeLabel(s.type)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <Empty>{t("Nessuna skill.")}</Empty>
      )}
    </div>
  );
}

export function TaxonomyPage() {
  const tax = useQuery({ queryKey: ["taxonomy"], queryFn: api.taxonomy });
  const [selected, setSelected] = useState<string | null>(null);
  const tree = useMemo(() => buildTree(tax.data ?? []), [tax.data]);
  const node = tax.data?.find((n) => n.code === selected);
  const domains = (tax.data ?? []).filter((n) => n.kind === "domain");
  const orphans = tree.filter((n) => n.kind !== "domain");
  return (
    <>
      <PageHead
        title={t("Tassonomia")}
        subtitle={t(
          "Livello 1 definito da te; processi e sottoprocessi ricavati dai documenti. Gli ID restano stabili anche quando la struttura cambia.",
        )}
      />
      <ErrorBox error={tax.error} />
      {tax.isLoading ? (
        <Loading />
      ) : (
        <>
          {domains.length === 0 && <DomainSetup />}
          {domains.length > 0 && orphans.length > 0 && (
            <div className="alert warn">
              {orphans.length === 1
                ? t(
                    "Un processo è stato creato prima dei domini e si trova fuori dal livello 1: selezionalo e usa «Sposta» per collocarlo sotto un dominio. I documenti caricati da ora in poi vengono collocati nei domini automaticamente.",
                  )
                : t(
                    "{n} processi sono stati creati prima dei domini e si trovano fuori dal livello 1: selezionali e usa «Sposta» per collocarli sotto un dominio. I documenti caricati da ora in poi vengono collocati nei domini automaticamente.",
                    { n: orphans.length },
                  )}
            </div>
          )}
          {tree.length > 0 && (
            <div className="grid2">
              <div className="panel tree">
                <Branch
                  nodes={tree}
                  selected={selected}
                  onSelect={setSelected}
                />
                {domains.length > 0 && <AddDomain />}
              </div>
              {node ? (
                <NodePanel
                  key={node.code + node.name + node.description}
                  node={node}
                  nodes={tax.data ?? []}
                  onMoved={setSelected}
                />
              ) : (
                <Empty>{t("Seleziona un nodo.")}</Empty>
              )}
            </div>
          )}
          {domains.length > 0 &&
            (tax.data ?? []).every((n) => n.kind === "domain") && (
              <Empty>
                {t("Nessun processo ancora:")}{" "}
                <Link to="/uploads">{t("carica un documento")}</Link>.
              </Empty>
            )}
        </>
      )}
    </>
  );
}
