import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, type Job } from "../../api";

export const isActive = (j: Job) => j.status === "queued" || j.status === "running";

/** Human-readable description of what a running job is doing right now. */
export function phaseLabel(job: Job): string {
  if (job.status === "queued")
    return job.queue_position > 1
      ? `In coda (${job.queue_position}°): parte quando finiscono le elaborazioni precedenti`
      : "In coda: parte appena finisce l'elaborazione in corso";
  const model = job.llm_label || "Il modello";
  const who = job.uses_llm ? model : "L'estrazione di riferimento";
  switch (job.phase) {
    case "extracting":
      return job.total > 0
        ? `${who} sta leggendo il documento: brano ${Math.min(job.done + 1, job.total)} di ${job.total}`
        : `${who} sta leggendo il documento`;
    case "composing":
      return job.uses_llm
        ? `${model} sta componendo le skills e scrivendo nomi e descrizioni`
        : "Composizione delle skills";
    case "reconciling":
      return "Confronto con tassonomia e skills esistenti";
    case "saving":
      return "Salvataggio del changeset da rivedere";
    default:
      return "Avvio dell'elaborazione";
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
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, []);
  const s = Math.max(0, Math.floor((now - new Date(since).getTime()) / 1000));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

export function Spinner({ light = false }: { light?: boolean }) {
  return <span className={`spinner ${light ? "light" : ""}`} aria-hidden="true" />;
}

function ActiveJob({ job }: { job: Job }) {
  const elapsed = useElapsed(job.created_at);
  const pct =
    job.phase === "extracting" && job.total ? Math.round((job.done / job.total) * 100) : job.phase ? 100 : 0;
  return (
    <div className="job-banner" role="status" aria-live="polite">
      <Spinner />
      <div style={{ flex: 1 }}>
        <div>
          <b>{job.filename}</b> · {phaseLabel(job)}…
        </div>
        <div className={`progress ${job.phase !== "extracting" && job.phase ? "indeterminate" : ""}`}>
          <div style={{ width: `${pct}%` }} />
        </div>
        <div className="small muted">
          Tempo trascorso {elapsed}
          {job.uses_llm &&
            ` · ogni brano è una chiamata a ${job.llm_label || "un modello linguistico"}: ` +
              (job.llm_label.startsWith("Ollama")
                ? "senza GPU un documento lungo può richiedere più di mezz'ora"
                : "un documento lungo richiede qualche minuto")}
          {" · puoi cambiare pagina, l'elaborazione continua"}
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
