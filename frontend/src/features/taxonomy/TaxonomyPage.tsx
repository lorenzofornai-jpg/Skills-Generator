import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api, type TaxonomyNode } from "../../api";
import { Badge, Empty, ErrorBox, Loading, PageHead, TYPE_LABELS } from "../../ui";

interface TreeNode extends TaxonomyNode {
  children: TreeNode[];
}

function buildTree(nodes: TaxonomyNode[]): TreeNode[] {
  const byCode = new Map<string, TreeNode>(nodes.map((n) => [n.code, { ...n, children: [] }]));
  const roots: TreeNode[] = [];
  for (const n of byCode.values()) {
    const parent = n.parent_code ? byCode.get(n.parent_code) : undefined;
    (parent ? parent.children : roots).push(n);
  }
  return roots;
}

function Branch({ nodes, selected, onSelect }: { nodes: TreeNode[]; selected: string | null; onSelect: (c: string) => void }) {
  return (
    <ul>
      {nodes.map((n) => (
        <li key={n.code}>
          <div className={`node ${selected === n.code ? "selected" : ""}`} onClick={() => onSelect(n.code)}>
            <span className="code">{n.code}</span>
            <span className="grow">{n.name}</span>
            {n.locked_fields.includes("name") && <Badge value="locked" label="nome bloccato" />}
            <span className="small muted">{n.skills} skill</span>
          </div>
          {n.children.length > 0 && <Branch nodes={n.children} selected={selected} onSelect={onSelect} />}
        </li>
      ))}
    </ul>
  );
}

function NodePanel({ node }: { node: TaxonomyNode }) {
  const qc = useQueryClient();
  const [name, setName] = useState(node.name);
  const skills = useQuery({ queryKey: ["skills", { node: node.code }], queryFn: () => api.skills({ node: node.code }) });
  const rename = useMutation({
    mutationFn: () => api.renameNode(node.code, name.trim()),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["taxonomy"] });
      qc.invalidateQueries({ queryKey: ["skills"] });
    },
  });
  return (
    <div className="panel">
      <h3>{node.code}</h3>
      <div className="row" style={{ margin: "8px 0" }}>
        <input value={name} onChange={(e) => setName(e.target.value)} />
        <button
          className="primary"
          disabled={!name.trim() || name.trim() === node.name || rename.isPending}
          onClick={() => rename.mutate()}
        >
          Rinomina
        </button>
      </div>
      <ErrorBox error={rename.error} />
      {node.description && <p className="muted">{node.description}</p>}
      {node.aliases.length > 0 && (
        <p className="small">
          <b>Alias:</b> {node.aliases.join(", ")}
        </p>
      )}
      <p className="small muted">
        Rinominando, il vecchio nome resta come alias e il nome viene bloccato: le riorganizzazioni automatiche non
        lo cambieranno.
      </p>
      <h3 style={{ marginTop: 16 }}>Skills nel ramo</h3>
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
                <td className="small muted">{TYPE_LABELS[s.type] ?? s.type}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <Empty>Nessuna skill.</Empty>
      )}
    </div>
  );
}

export function TaxonomyPage() {
  const tax = useQuery({ queryKey: ["taxonomy"], queryFn: api.taxonomy });
  const [selected, setSelected] = useState<string | null>(null);
  const tree = useMemo(() => buildTree(tax.data ?? []), [tax.data]);
  const node = tax.data?.find((n) => n.code === selected);
  return (
    <>
      <PageHead
        title="Tassonomia"
        subtitle="Ricavata dai documenti caricati. Gli ID dei nodi restano stabili anche quando la struttura cambia."
      />
      <ErrorBox error={tax.error} />
      {tax.isLoading ? (
        <Loading />
      ) : tree.length ? (
        <div className="grid2">
          <div className="panel tree">
            <Branch nodes={tree} selected={selected} onSelect={setSelected} />
          </div>
          {node ? <NodePanel key={node.code + node.name} node={node} /> : <Empty>Seleziona un nodo.</Empty>}
        </div>
      ) : (
        <Empty>
          La tassonomia è vuota: <Link to="/uploads">carica un documento</Link>.
        </Empty>
      )}
    </>
  );
}
