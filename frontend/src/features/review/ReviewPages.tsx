import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, type Decision, type OperationView } from "../../api";
import { Badge, Empty, ErrorBox, Loading, PageHead, describeCondition, formatDate } from "../../ui";

const FILTERS = [
  { value: "in_review", label: "In revisione" },
  { value: "applied", label: "Applicati" },
  { value: "", label: "Tutti" },
];

export function ReviewListPage() {
  const [status, setStatus] = useState("in_review");
  const navigate = useNavigate();
  const list = useQuery({ queryKey: ["changesets", status], queryFn: () => api.changesets(status || undefined) });
  return (
    <>
      <PageHead title="Revisione" subtitle="Changeset prodotti dai caricamenti e dalle modifiche manuali." />
      <div className="tabs">
        {FILTERS.map((f) => (
          <button key={f.value} className={status === f.value ? "active" : ""} onClick={() => setStatus(f.value)}>
            {f.label}
          </button>
        ))}
      </div>
      <ErrorBox error={list.error} />
      {list.isLoading ? (
        <Loading />
      ) : list.data?.length ? (
        <div className="panel">
          <table>
            <thead>
              <tr>
                <th>Data</th>
                <th>Origine</th>
                <th>Sintesi</th>
                <th>Stato</th>
                <th>Da decidere</th>
              </tr>
            </thead>
            <tbody>
              {list.data.map((cs) => (
                <tr key={cs.id} className="clickable" onClick={() => navigate(`/review/${cs.id}`)}>
                  <td className="small">{formatDate(cs.created_at)}</td>
                  <td className="small">
                    {cs.origin === "upload" ? cs.document ?? "caricamento" : `modifica · ${cs.created_by}`}
                  </td>
                  <td>{cs.summary}</td>
                  <td>
                    <Badge value={cs.status} />
                  </td>
                  <td>
                    {cs.counts.pending > 0 ? (
                      <>
                        {cs.counts.pending}
                        {cs.counts.high_risk_pending > 0 && (
                          <span className="muted small"> ({cs.counts.high_risk_pending} rischio alto)</span>
                        )}
                      </>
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
        <Empty>Nessun changeset.</Empty>
      )}
    </>
  );
}

function OperationDetails({ op }: { op: OperationView }) {
  const p = op.payload;
  const sources = (p.sources as { document_code: string; locator: string }[] | undefined) ?? [];
  const structured = p.structured as Record<string, unknown> | null | undefined;
  const condition = structured && "condition" in structured ? describeCondition(structured.condition) : null;
  return (
    <div className="small muted" style={{ marginTop: 4 }}>
      {op.rationale}
      {op.confidence < 0.6 && <span className="badge high" style={{ marginLeft: 6 }}>confidenza {op.confidence}</span>}
      {condition && (
        <div className="cond">
          SE {condition} → {String(structured?.outcome ?? "")}
        </div>
      )}
      {sources.length > 0 && (
        <div className="sources">
          {sources.map((s, i) => (
            <span key={i} className="src">
              {s.document_code}
              {s.locator}
            </span>
          ))}
        </div>
      )}
      {op.before && (
        <div className="cond">
          prima: {Object.entries(op.before).map(([k, v]) => `${k}: ${typeof v === "string" ? v : JSON.stringify(v)}`).join(" · ")}
        </div>
      )}
    </div>
  );
}

export function ReviewDetailPage() {
  const { id = "" } = useParams();
  const qc = useQueryClient();
  const [open, setOpen] = useState<Record<string, boolean>>({});
  const [message, setMessage] = useState<string | null>(null);
  const detail = useQuery({ queryKey: ["changeset", id], queryFn: () => api.changeset(id) });

  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["changeset", id] });
    qc.invalidateQueries({ queryKey: ["changesets"] });
  };
  const decide = useMutation({
    mutationFn: (body: { decision: Decision; operation_ids?: string[]; only_risk?: "low" | "high" }) =>
      api.decide(id, body),
    onSuccess: refresh,
  });
  const apply = useMutation({
    mutationFn: (approveAll: boolean) => api.apply(id, approveAll),
    onSuccess: (r) => {
      setMessage(
        `Applicate ${r.applied} operazioni.` +
          (r.created_skills.length ? ` Nuove skills: ${r.created_skills.join(", ")}.` : "") +
          (r.updated_skills.length ? ` Aggiornate: ${r.updated_skills.join(", ")}.` : "") +
          (r.pending ? ` Restano ${r.pending} operazioni da decidere.` : ""),
      );
      refresh();
      qc.invalidateQueries({ queryKey: ["skills"] });
      qc.invalidateQueries({ queryKey: ["taxonomy"] });
    },
  });

  const groups = useMemo(() => {
    const map = new Map<string, OperationView[]>();
    for (const op of detail.data?.operations ?? []) {
      if (!map.has(op.group)) map.set(op.group, []);
      map.get(op.group)!.push(op);
    }
    return [...map.entries()];
  }, [detail.data]);

  if (detail.isLoading) return <Loading />;
  if (!detail.data) return <ErrorBox error={detail.error ?? "Changeset non trovato"} />;
  const cs = detail.data;
  const editable = cs.status !== "applied" && cs.status !== "rejected";
  const busy = decide.isPending || apply.isPending;

  return (
    <>
      <PageHead
        title={cs.document ?? "Modifica manuale"}
        subtitle={
          <>
            <Link to="/review">← Revisione</Link> · {formatDate(cs.created_at)} · {cs.created_by} · <Badge value={cs.status} />
          </>
        }
      />
      <div className="panel">
        <div className="panel-head">
          <div className="stats">
            <div className="stat">
              <b>{cs.counts.total}</b>
              <span>operazioni</span>
            </div>
            <div className="stat">
              <b>{cs.counts.pending}</b>
              <span>da decidere</span>
            </div>
            <div className="stat">
              <b>{cs.counts.high_risk_pending}</b>
              <span>rischio alto da decidere</span>
            </div>
            <div className="stat">
              <b>{cs.counts.rejected}</b>
              <span>respinte</span>
            </div>
            <div className="stat">
              <b>{cs.counts.applied}</b>
              <span>applicate</span>
            </div>
          </div>
          {editable && (
            <div className="row">
              <button disabled={busy} onClick={() => decide.mutate({ decision: "approved", only_risk: "low" })}>
                Approva rischio basso
              </button>
              <button disabled={busy} onClick={() => apply.mutate(false)}>
                Applica approvate
              </button>
              <button className="primary" disabled={busy} onClick={() => apply.mutate(true)}>
                Approva tutto e applica
              </button>
            </div>
          )}
        </div>
        <p className="muted" style={{ margin: 0 }}>
          {cs.summary}
        </p>
      </div>
      {message && <div className="alert info">{message}</div>}
      <ErrorBox error={decide.error || apply.error} />

      {groups.map(([group, ops]) => {
        const isOpen = open[group] ?? groups.length <= 3;
        const pending = ops.filter((o) => o.decision === "pending").length;
        const high = ops.filter((o) => o.risk === "high" && o.decision === "pending").length;
        return (
          <div className="group" key={group}>
            <header onClick={() => setOpen({ ...open, [group]: !isOpen })}>
              <span>{isOpen ? "▾" : "▸"}</span>
              <h2 className="grow">{group}</h2>
              <span className="small muted">
                {ops.length} operazioni{pending ? ` · ${pending} da decidere` : ""}
              </span>
              {high > 0 && <Badge value="high" label={`${high} rischio alto`} />}
              {editable && pending > 0 && (
                <button
                  className="small"
                  disabled={busy}
                  onClick={(e) => {
                    e.stopPropagation();
                    decide.mutate({ decision: "approved", operation_ids: ops.map((o) => o.id) });
                  }}
                >
                  Approva gruppo
                </button>
              )}
            </header>
            {isOpen &&
              ops.map((op) => (
                <div key={op.id} className={`op ${op.decision}`}>
                  <div>
                    <Badge value={op.risk} label={op.risk === "high" ? "alto" : "basso"} />
                  </div>
                  <div>
                    <div className="op-label">{op.label}</div>
                    <OperationDetails op={op} />
                  </div>
                  <div className="row">
                    {op.applied ? (
                      <Badge value="applied" label="applicata" />
                    ) : editable ? (
                      <>
                        <button
                          className={op.decision === "approved" ? "on" : ""}
                          disabled={busy}
                          title="Approva"
                          onClick={() =>
                            decide.mutate({
                              decision: op.decision === "approved" ? "pending" : "approved",
                              operation_ids: [op.id],
                            })
                          }
                        >
                          ✓
                        </button>
                        <button
                          className={op.decision === "rejected" ? "off" : ""}
                          disabled={busy}
                          title="Respingi"
                          onClick={() =>
                            decide.mutate({
                              decision: op.decision === "rejected" ? "pending" : "rejected",
                              operation_ids: [op.id],
                            })
                          }
                        >
                          ✗
                        </button>
                      </>
                    ) : (
                      <Badge value={op.decision} />
                    )}
                  </div>
                </div>
              ))}
          </div>
        );
      })}
    </>
  );
}
