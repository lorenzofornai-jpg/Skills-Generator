import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, type Decision, type OperationView } from "../../api";
import { t, tr } from "../../i18n";
import {
  Badge,
  Empty,
  ErrorBox,
  Loading,
  PageHead,
  describeCondition,
  formatDate,
} from "../../ui";

const FILTERS = [
  { value: "in_review", label: "In revisione" },
  { value: "applied", label: "Applicati" },
  { value: "", label: "Tutti" },
]; // labels translated when rendered

export function ReviewListPage() {
  const [status, setStatus] = useState("in_review");
  const navigate = useNavigate();
  const list = useQuery({
    queryKey: ["changesets", status],
    queryFn: () => api.changesets(status || undefined),
  });
  return (
    <>
      <PageHead
        title={t("Revisione")}
        subtitle={t(
          "Changeset prodotti dai caricamenti e dalle modifiche manuali.",
        )}
      />
      <div className="tabs">
        {FILTERS.map((f) => (
          <button
            key={f.value}
            className={status === f.value ? "active" : ""}
            onClick={() => setStatus(f.value)}
          >
            {t(f.label)}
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
                <th>{t("Data")}</th>
                <th>{t("Origine")}</th>
                <th>{t("Sintesi")}</th>
                <th>{t("Stato")}</th>
                <th>{t("Da decidere")}</th>
              </tr>
            </thead>
            <tbody>
              {list.data.map((cs) => (
                <tr
                  key={cs.id}
                  className="clickable"
                  onClick={() => navigate(`/review/${cs.id}`)}
                >
                  <td className="small">{formatDate(cs.created_at)}</td>
                  <td className="small">
                    {cs.origin === "upload"
                      ? (cs.document ?? t("caricamento"))
                      : `${t("modifica")} · ${cs.created_by}`}
                  </td>
                  <td>
                    {tr(cs.summary)}
                    {cs.notes.length > 0 && (
                      <span
                        className="small"
                        style={{ color: "var(--warn)", marginLeft: 8 }}
                      >
                        ⚠{" "}
                        {cs.notes.length === 1
                          ? t("1 controllo da verificare")
                          : t("{n} controlli da verificare", {
                              n: cs.notes.length,
                            })}
                      </span>
                    )}
                  </td>
                  <td>
                    <Badge value={cs.status} />
                  </td>
                  <td>
                    {cs.counts.pending > 0 ? (
                      <>
                        {cs.counts.pending}
                        {cs.counts.high_risk_pending > 0 && (
                          <span className="muted small">
                            {" "}
                            (
                            {t("{n} rischio alto", {
                              n: cs.counts.high_risk_pending,
                            })}
                            )
                          </span>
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
        <Empty>{t("Nessun changeset.")}</Empty>
      )}
    </>
  );
}

const OP_LABELS: Record<string, string> = {
  create_node: "nuovo nodo",
  create_skill: "nuova skill",
  add_element: "nuovo elemento",
  update_element: "modifica",
  suggest_element_change: "suggerimento",
  update_element_source: "fonte",
  deprecate_element: "obsoleto",
  flag_conflict: "conflitto",
  update_skill: "metadati",
  rename_node: "rinomina",
  move_node: "spostamento",
  deprecate_node: "eliminazione",
  deprecate_skill: "eliminazione",
};

type Candidate = {
  text: string;
  structured?: Record<string, unknown> | null;
  sources?: SourceRefLite[];
};
type SourceRefLite = {
  document_code: string;
  version?: string;
  locator: string;
};

function ConflictChoice({
  op,
  editable,
  onResolve,
}: {
  op: OperationView;
  editable: boolean;
  onResolve: (r: "candidate" | "existing") => void;
}) {
  const p = op.payload as {
    candidate: Candidate;
    candidate_rank: number;
    existing_rank: number;
    existing_sources: Record<string, string>;
    recommendation: string;
    resolution: string;
  };
  const before = (op.before ?? {}) as {
    text?: string;
    structured?: Record<string, unknown> | null;
  };
  const side = (
    key: "existing" | "candidate",
    title: string,
    text: string,
    structured: unknown,
    sources: string,
    rank: number,
  ) => (
    <div className={`choice ${p.resolution === key ? "chosen" : ""}`}>
      <div className="row">
        <b className="grow">{title}</b>
        {p.recommendation === key && (
          <Badge value="approved" label={t("consigliata")} />
        )}
      </div>
      <div style={{ margin: "6px 0" }}>{text}</div>
      {structured &&
      typeof structured === "object" &&
      "condition" in (structured as object) ? (
        <div className="cond">
          {t("SE")}{" "}
          {describeCondition((structured as Record<string, unknown>).condition)}
        </div>
      ) : null}
      <div className="small muted">
        {sources} · {t("autorevolezza")} {rank}
      </div>
      {editable && (
        <button
          className={p.resolution === key ? "on" : ""}
          style={{ marginTop: 6 }}
          onClick={() => onResolve(key)}
        >
          {p.resolution === key ? t("✓ scelta") : t("Scegli")}
        </button>
      )}
    </div>
  );
  return (
    <div className="conflict">
      {side(
        "existing",
        t("Versione attuale"),
        before.text ?? "",
        before.structured,
        Object.entries(p.existing_sources)
          .map(([d, v]) => `${d} v${v}`)
          .join(", ") || t("modifica manuale"),
        p.existing_rank,
      )}
      {side(
        "candidate",
        t("Nuova fonte"),
        p.candidate.text,
        p.candidate.structured,
        (p.candidate.sources ?? [])
          .map((s) => `${s.document_code}${s.locator}`)
          .join(", "),
        p.candidate_rank,
      )}
    </div>
  );
}

function OperationDetails({ op }: { op: OperationView }) {
  const p = op.payload;
  const sources =
    (p.sources as { document_code: string; locator: string }[] | undefined) ??
    [];
  const structured = p.structured as Record<string, unknown> | null | undefined;
  const condition =
    structured && "condition" in structured
      ? describeCondition(structured.condition)
      : null;
  return (
    <div className="small muted" style={{ marginTop: 4 }}>
      {tr(op.rationale)}
      {op.confidence < 0.6 && (
        <span className="badge high" style={{ marginLeft: 6 }}>
          {t("confidenza")} {op.confidence}
        </span>
      )}
      {condition && (
        <div className="cond">
          {t("SE")} {condition} → {String(structured?.outcome ?? "")}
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
      {op.before && op.op_type !== "flag_conflict" && (
        <div className="before">
          {t("prima:")}{" "}
          {typeof op.before.text === "string"
            ? op.before.text
            : Object.entries(op.before)
                .map(([k, v]) => `${k}: ${JSON.stringify(v)}`)
                .join(" · ")}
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
  const detail = useQuery({
    queryKey: ["changeset", id],
    queryFn: () => api.changeset(id),
  });

  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["changeset", id] });
    qc.invalidateQueries({ queryKey: ["changesets"] });
  };
  const decide = useMutation({
    mutationFn: (body: {
      decision: Decision;
      operation_ids?: string[];
      only_risk?: "low" | "high";
    }) => api.decide(id, body),
    onSuccess: refresh,
  });
  const resolve = useMutation({
    mutationFn: ({
      opId,
      resolution,
    }: {
      opId: string;
      resolution: "candidate" | "existing";
    }) => api.resolve(id, opId, resolution),
    onSuccess: refresh,
  });
  const apply = useMutation({
    mutationFn: (approveAll: boolean) => api.apply(id, approveAll),
    onSuccess: (r) => {
      setMessage(
        t("Applicate {n} operazioni.", { n: r.applied }) +
          (r.created_skills.length
            ? " " +
              t("Nuove skills: {list}.", { list: r.created_skills.join(", ") })
            : "") +
          (r.updated_skills.length
            ? " " +
              t("Aggiornate: {list}.", { list: r.updated_skills.join(", ") })
            : "") +
          (r.pending
            ? " " + t("Restano {n} operazioni da decidere.", { n: r.pending })
            : ""),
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
  if (!detail.data)
    return <ErrorBox error={detail.error ?? t("Changeset non trovato")} />;
  const cs = detail.data;
  const editable = cs.status !== "applied" && cs.status !== "rejected";
  const busy = decide.isPending || apply.isPending || resolve.isPending;

  return (
    <>
      <PageHead
        title={cs.document ?? t("Modifica manuale")}
        subtitle={
          <>
            <Link to="/review">← {t("Revisione")}</Link> ·{" "}
            {formatDate(cs.created_at)} · {cs.created_by} ·{" "}
            <Badge value={cs.status} />
          </>
        }
      />
      <div className="panel">
        <div className="panel-head">
          <div className="stats">
            <div className="stat">
              <b>{cs.counts.total}</b>
              <span>{t("operazioni")}</span>
            </div>
            <div className="stat">
              <b>{cs.counts.pending}</b>
              <span>{t("da decidere")}</span>
            </div>
            <div className="stat">
              <b>{cs.counts.high_risk_pending}</b>
              <span>{t("rischio alto da decidere")}</span>
            </div>
            <div className="stat">
              <b>{cs.counts.rejected}</b>
              <span>{t("respinte")}</span>
            </div>
            <div className="stat">
              <b>{cs.counts.applied}</b>
              <span>{t("applicate")}</span>
            </div>
          </div>
          {editable && (
            <div className="row">
              <button
                disabled={busy}
                onClick={() =>
                  decide.mutate({ decision: "approved", only_risk: "low" })
                }
              >
                {t("Approva rischio basso")}
              </button>
              <button disabled={busy} onClick={() => apply.mutate(false)}>
                {t("Applica approvate")}
              </button>
              <button
                className="primary"
                disabled={busy}
                onClick={() => apply.mutate(true)}
              >
                {t("Approva tutto e applica")}
              </button>
            </div>
          )}
        </div>
        <p className="muted" style={{ margin: 0 }}>
          {tr(cs.summary)}
        </p>
      </div>
      {message && <div className="alert info">{message}</div>}
      <ErrorBox error={decide.error || apply.error || resolve.error} />
      {cs.notes.length > 0 && (
        <div className="alert warn">
          <b>{t("Controlli sull'estrazione")}</b> —{" "}
          {t("confronta questi punti con il documento prima di approvare:")}
          <ul style={{ margin: "6px 0 0", paddingLeft: 18 }}>
            {cs.notes.map((n) => (
              <li key={n}>{tr(n)}</li>
            ))}
          </ul>
        </div>
      )}

      {groups.map(([group, ops]) => {
        const isOpen = open[group] ?? groups.length <= 3;
        const pending = ops.filter((o) => o.decision === "pending").length;
        const high = ops.filter(
          (o) => o.risk === "high" && o.decision === "pending",
        ).length;
        return (
          <div className="group" key={group}>
            <header onClick={() => setOpen({ ...open, [group]: !isOpen })}>
              <span>{isOpen ? "▾" : "▸"}</span>
              <h2 className="grow">{tr(group)}</h2>
              <span className="small muted">
                {ops.length === 1
                  ? t("1 operazione")
                  : t("{n} operazioni", { n: ops.length })}
                {pending ? ` · ${t("{n} da decidere", { n: pending })}` : ""}
              </span>
              {high > 0 && (
                <Badge
                  value="high"
                  label={t("{n} rischio alto", { n: high })}
                />
              )}
              {editable && pending > 0 && (
                <button
                  className="small"
                  disabled={busy}
                  onClick={(e) => {
                    e.stopPropagation();
                    // only the pending ones: a rejection taken one by one is not overridden
                    decide.mutate({
                      decision: "approved",
                      operation_ids: ops
                        .filter((o) => o.decision === "pending")
                        .map((o) => o.id),
                    });
                  }}
                >
                  {t("Approva gruppo")}
                </button>
              )}
            </header>
            {isOpen &&
              ops.map((op) => (
                <div key={op.id} className={`op ${op.decision}`}>
                  <div>
                    <Badge
                      value={op.risk}
                      label={op.risk === "high" ? t("alto") : t("basso")}
                    />
                    <div className="small muted" style={{ marginTop: 4 }}>
                      {OP_LABELS[op.op_type]
                        ? t(OP_LABELS[op.op_type])
                        : op.op_type}
                    </div>
                  </div>
                  <div>
                    <div className="op-label">{tr(op.label)}</div>
                    <OperationDetails op={op} />
                    {op.op_type === "flag_conflict" && (
                      <ConflictChoice
                        op={op}
                        editable={editable && !op.applied}
                        onResolve={(resolution) =>
                          resolve.mutate({ opId: op.id, resolution })
                        }
                      />
                    )}
                  </div>
                  <div className="row">
                    {op.applied ? (
                      <Badge value="applied" label={t("applicata")} />
                    ) : editable ? (
                      <>
                        <button
                          className={op.decision === "approved" ? "on" : ""}
                          disabled={busy}
                          title={t("Approva")}
                          onClick={() =>
                            decide.mutate({
                              decision:
                                op.decision === "approved"
                                  ? "pending"
                                  : "approved",
                              operation_ids: [op.id],
                            })
                          }
                        >
                          ✓
                        </button>
                        <button
                          className={op.decision === "rejected" ? "off" : ""}
                          disabled={busy}
                          title={t("Respingi")}
                          onClick={() =>
                            decide.mutate({
                              decision:
                                op.decision === "rejected"
                                  ? "pending"
                                  : "rejected",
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
