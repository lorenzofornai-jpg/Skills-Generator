import type { ComponentType } from "react";

type Feature = { path: string; label: string; Page: ComponentType };

function placeholder(title: string, description: string): ComponentType {
  return function Placeholder() {
    return (
      <section>
        <h1>{title}</h1>
        <p>{description}</p>
      </section>
    );
  };
}

// Each feature becomes its own folder (features/<name>/) as it is implemented.
export const features: Feature[] = [
  {
    path: "/uploads",
    label: "Caricamenti",
    Page: placeholder("Caricamenti", "Carica documenti e nuove versioni; ogni caricamento genera un changeset."),
  },
  {
    path: "/review",
    label: "Revisione",
    Page: placeholder("Revisione changeset", "Diff delle operazioni proposte, ordinate per rischio."),
  },
  {
    path: "/taxonomy",
    label: "Tassonomia",
    Page: placeholder("Tassonomia", "Albero dei processi con alias, blocchi e storico delle operazioni."),
  },
  {
    path: "/skills",
    label: "Skills",
    Page: placeholder("Skills", "Editor per sezioni ed elementi, con fonti e campi bloccati."),
  },
  {
    path: "/mcp-profiles",
    label: "Profili MCP",
    Page: placeholder("Profili MCP", "Connessioni per Claude.ai, ChatGPT, Copilot Studio, n8n, LLaMA."),
  },
  {
    path: "/improvement",
    label: "Miglioramento",
    Page: placeholder("Auto-miglioramento", "Proposte, risultati delle eval e approvazioni."),
  },
];
