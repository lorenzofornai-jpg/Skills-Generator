import { useEffect, useRef, useState, type DragEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api, type Job } from "../../api";
import { t, tr } from "../../i18n";
import { Badge, Empty, ErrorBox, PageHead, formatDate } from "../../ui";
import { ActiveJobsBanner, Spinner, phaseLabel, useJobs } from "./jobProgress";

const JOB_LABELS: Record<Job["status"], string> = {
  queued: "in coda",
  running: "in corso",
  done: "completato",
  duplicate: "già caricato",
  failed: "errore",
};

function JobRow({ job }: { job: Job }) {
  const qc = useQueryClient();
  const active = job.status === "queued" || job.status === "running";
  const { data } = useQuery({
    queryKey: ["job", job.id],
    queryFn: () => api.job(job.id),
    initialData: job,
    refetchInterval: (q) =>
      q.state.data && ["queued", "running"].includes(q.state.data.status)
        ? 1000
        : false,
  });
  const current = data ?? job;
  useEffect(() => {
    if (!active && current.status === "done") {
      qc.invalidateQueries({ queryKey: ["documents"] });
      qc.invalidateQueries({ queryKey: ["changesets"] });
    }
  }, [current.status, active, qc]);
  const pct = current.total
    ? Math.round((current.done / current.total) * 100)
    : 0;
  return (
    <tr>
      <td>{current.filename}</td>
      <td>
        <span className="row" style={{ gap: 6 }}>
          {active && <Spinner />}
          <Badge
            value={
              current.status === "done"
                ? "applied"
                : current.status === "failed"
                  ? "rejected"
                  : "pending"
            }
            label={t(JOB_LABELS[current.status])}
          />
        </span>
        {current.status === "running" && current.phase === "extracting" && (
          <div
            className="progress"
            title={t("{done}/{total} brani", {
              done: current.done,
              total: current.total,
            })}
          >
            <div style={{ width: `${pct}%` }} />
          </div>
        )}
      </td>
      <td className="small">
        {current.status === "queued" || current.status === "running"
          ? `${phaseLabel(current)}…`
          : tr(current.message)}
      </td>
      <td>
        {current.changeset_id && (
          <Link to={`/review/${current.changeset_id}`}>{t("Rivedi →")}</Link>
        )}
      </td>
    </tr>
  );
}

export function UploadsPage() {
  const qc = useQueryClient();
  const [file, setFile] = useState<File | null>(null);
  const [golden, setGolden] = useState<File | null>(null);
  const [over, setOver] = useState(false);
  const docs = useQuery({ queryKey: ["documents"], queryFn: api.documents });
  const jobs = useJobs();
  // A double tap must not send the file twice: the ref blocks a second call before React re-renders.
  const sending = useRef(false);
  const [inputKey, setInputKey] = useState(0);
  const upload = useMutation({
    mutationFn: () => api.upload(file!, golden),
    onSuccess: () => {
      setFile(null);
      setGolden(null);
      setInputKey((k) => k + 1); // clears the file pickers
      qc.invalidateQueries({ queryKey: ["jobs"] });
    },
    onSettled: () => {
      sending.current = false;
    },
  });
  const send = () => {
    if (sending.current || !file) return;
    sending.current = true;
    upload.mutate();
  };

  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setOver(false);
    if (e.dataTransfer.files[0]) setFile(e.dataTransfer.files[0]);
  };

  return (
    <>
      <PageHead
        title={t("Caricamenti")}
        subtitle={t(
          "Ogni documento caricato genera un changeset da rivedere: nulla viene pubblicato senza approvazione.",
        )}
      />
      <ActiveJobsBanner />
      <div className="panel">
        <div
          className={`drop ${over ? "over" : ""}`}
          onDragOver={(e) => {
            e.preventDefault();
            setOver(true);
          }}
          onDragLeave={() => setOver(false)}
          onDrop={onDrop}
        >
          <p>
            <b>{t("Trascina qui un documento")}</b>{" "}
            {t("(SOP, policy, manuale: .md, .txt, .pdf, .docx, .pptx)")}
          </p>
          <input
            key={inputKey}
            type="file"
            style={{ maxWidth: 360 }}
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          />
          {file && (
            <p className="small">
              {t("Selezionato:")} {file.name}
            </p>
          )}
        </div>
        <details style={{ marginTop: 12 }}>
          <summary className="small muted">
            {t(
              "Opzioni avanzate: estrazione di riferimento (golden YAML) al posto dell'LLM",
            )}
          </summary>
          <input
            key={inputKey}
            type="file"
            accept=".yaml,.yml"
            onChange={(e) => setGolden(e.target.files?.[0] ?? null)}
          />
        </details>
        <div className="row" style={{ marginTop: 12 }}>
          <button
            className="primary"
            disabled={!file || upload.isPending}
            onClick={send}
          >
            {upload.isPending ? t("Invio del file…") : t("Carica ed estrai")}
          </button>
          <ErrorBox error={upload.error} />
        </div>
      </div>

      <div className="panel">
        <div className="panel-head">
          <h2>{t("Elaborazioni recenti")}</h2>
        </div>
        {jobs.data?.length ? (
          <table>
            <thead>
              <tr>
                <th>File</th>
                <th>{t("Stato")}</th>
                <th>{t("Esito")}</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {jobs.data.map((j) => (
                <JobRow key={j.id} job={j} />
              ))}
            </tbody>
          </table>
        ) : (
          <Empty>
            {t("Nessuna elaborazione in questa sessione del server.")}
          </Empty>
        )}
      </div>

      <div className="panel">
        <div className="panel-head">
          <h2>{t("Documenti")}</h2>
        </div>
        <ErrorBox error={docs.error} />
        {docs.data?.length ? (
          <table>
            <thead>
              <tr>
                <th>{t("Codice")}</th>
                <th>{t("Titolo")}</th>
                <th>{t("Tipo")}</th>
                <th>{t("Autorevolezza")}</th>
                <th>{t("Versioni")}</th>
              </tr>
            </thead>
            <tbody>
              {docs.data.map((d) => (
                <tr key={d.id}>
                  <td>
                    <code>{d.code || "—"}</code>
                  </td>
                  <td>{d.title}</td>
                  <td>{d.doc_type}</td>
                  <td>{d.authority_rank}</td>
                  <td className="small">
                    {d.versions.map((v) => (
                      <div key={v.version + v.uploaded_at}>
                        v{v.version} · {t("{n} brani", { n: v.chunks })} ·{" "}
                        {formatDate(v.uploaded_at)}
                      </div>
                    ))}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          !docs.isLoading && <Empty>{t("Nessun documento caricato.")}</Empty>
        )}
      </div>
    </>
  );
}
