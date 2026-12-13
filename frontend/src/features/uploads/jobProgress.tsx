import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, type Job } from "../../api";
import { t } from "../../i18n";

export const isActive = (j: Job) =>
  j.status === "queued" || j.status === "running";

/** Human-readable description of what a running job is doing right now. */
export function phaseLabel(job: Job): string {
  if (job.status === "queued")
    return job.queue_position > 1
      ? t("In coda ({n}°): parte quando finiscono le elaborazioni precedenti", {
          n: job.queue_position,
        })
      : t("In coda: parte appena finisce l'elaborazione in corso");
  const model = job.llm_label || t("Il modello");
  const who = job.uses_llm ? model : t("L'estrazione di riferimento");
  switch (job.phase) {
    case "extracting":
      return job.total > 0
        ? t("{who} sta leggendo il documento: brano {i} di {n}", {
            who,
            i: Math.min(job.done + 1, job.total),
            n: job.total,
          })
        : t("{who} sta leggendo il documento", { who });
    case "composing":
      return job.uses_llm
        ? t("{model} sta componendo le skills e scrivendo nomi e descrizioni", {
            model,
          })
        : t("Composizione delle skills");
    case "reconciling":
      return t("Confronto con tassonomia e skills esistenti");
    case "saving":
      return t("Salvataggio del changeset da rivedere");
    default:
      return t("Avvio dell'elaborazione");
  }
}

/** Jobs list, refreshed every second while something is running. */
export function useJobs() {
  return useQuery({
    queryKey: ["jobs"],
    queryFn: api.jobs,
    refetchInterval: (q) => (q.state.data?.some(isActive) ? 1000 : 10000),
  });
}

function useElapsed(since: string): string {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  const s = Math.max(0, Math.floor((now - new Date(since).getTime()) / 1000));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

export function Spinner({ light = false }: { light?: boolean }) {
  return (
    <span className={`spinner ${light ? "light" : ""}`} aria-hidden="true" />
  );
}

function ActiveJob({ job }: { job: Job }) {
  const elapsed = useElapsed(job.created_at);
  const pct =
    job.phase === "extracting" && job.total
      ? Math.round((job.done / job.total) * 100)
      : job.phase
        ? 100
        : 0;
  return (
    <div className="job-banner" role="status" aria-live="polite">
      <Spinner />
      <div style={{ flex: 1 }}>
        <div>
          <b>{job.filename}</b> · {phaseLabel(job)}…
        </div>
        <div
          className={`progress ${job.phase !== "extracting" && job.phase ? "indeterminate" : ""}`}
        >
          <div style={{ width: `${pct}%` }} />
        </div>
        <div className="small muted">
          {t("Tempo trascorso")} {elapsed}
          {job.uses_llm &&
            " · " +
              t("ogni brano è una chiamata a {model}:", {
                model: job.llm_label || t("un modello linguistico"),
              }) +
              " " +
              (job.llm_label.startsWith("Ollama")
                ? t(
                    "senza GPU un documento lungo può richiedere più di mezz'ora",
                  )
                : t("un documento lungo richiede qualche minuto"))}
          {" · " + t("puoi cambiare pagina, l'elaborazione continua")}
        </div>
      </div>
    </div>
  );
}

/** Banner for every running job: what is happening, progress and elapsed time. */
export function ActiveJobsBanner() {
  const { data } = useJobs();
  const active = data?.filter(isActive) ?? [];
  if (!active.length) return null;
  return (
    <>
      {active.map((j) => (
        <ActiveJob key={j.id} job={j} />
      ))}
    </>
  );
}
