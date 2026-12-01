import type { ReactNode } from "react";
import { ApiError } from "./api";

export const SECTION_LABELS: Record<string, string> = {
  scope: "Scopo e perimetro",
  prerequisites: "Prerequisiti e input",
  procedure: "Procedura",
  rules: "Regole e vincoli",
  outputs: "Output",
  exceptions: "Eccezioni ed escalation",
  controls: "Controlli e KPI",
  related: "Skill collegate",
  resources: "Risorse",
  glossary: "Glossario",
};

export const STATUS_LABELS: Record<string, string> = {
  pending: "da decidere",
  approved: "approvata",
  auto_approved: "auto-approvata",
  rejected: "respinta",
  in_review: "in revisione",
  applied: "applicato",
  open: "aperto",
  rolled_back: "annullato",
  published: "pubblicata",
  draft: "bozza",
  review: "in revisione",
  deprecated: "deprecata",
  high: "rischio alto",
  low: "rischio basso",
};

export const TYPE_LABELS: Record<string, string> = {
  procedural: "procedurale",
  decisional: "decisionale",
  reference: "riferimento",
  composite: "composita",
};

export function Badge({ value, label }: { value: string; label?: string }) {
  return <span className={`badge ${value}`}>{label ?? STATUS_LABELS[value] ?? value}</span>;
}

export function ErrorBox({ error }: { error: unknown }) {
  if (!error) return null;
  const msg = error instanceof ApiError ? error.message : error instanceof Error ? error.message : String(error);
  return <div className="alert error">{msg}</div>;
}

export function Loading({ what = "Caricamento" }: { what?: string }) {
  return <div className="empty">{what}…</div>;
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="empty">{children}</div>;
}

export function PageHead({ title, subtitle, actions }: { title: string; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="page-head">
      <div>
        <h1>{title}</h1>
        {subtitle && <p>{subtitle}</p>}
      </div>
      {actions && <div className="row">{actions}</div>}
    </div>
  );
}

export function formatDate(value: string): string {
  return new Date(value).toLocaleString("it-IT", { dateStyle: "short", timeStyle: "short" });
}

export function Modal({ onClose, children }: { onClose: () => void; children: ReactNode }) {
  return (
    <div className="modal-bg" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        {children}
      </div>
    </div>
  );
}

/** Human-readable form of a structured condition (rules). */
export function describeCondition(c: unknown): string {
  if (!c || typeof c !== "object") return "";
  const o = c as Record<string, unknown>;
  const ops: Record<string, string> = {
    eq: "=", ne: "≠", gt: ">", gte: "≥", lt: "<", lte: "≤", in: "in", not_in: "non in", contains: "contiene", exists: "esiste",
  };
  if (Array.isArray(o.all)) return o.all.map(describeCondition).join(" E ");
  if (Array.isArray(o.any)) return "(" + o.any.map(describeCondition).join(" O ") + ")";
  if (o.not) return "NON " + describeCondition(o.not);
  return `${o.field} ${ops[String(o.op)] ?? o.op} ${JSON.stringify(o.value)}`;
}
