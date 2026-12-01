import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { api } from "../../api";
import { Badge, Empty, ErrorBox, Loading, PageHead, TYPE_LABELS, formatDate } from "../../ui";

export function SkillsListPage() {
  const navigate = useNavigate();
  const [input, setInput] = useState("");
  const [q, setQ] = useState("");
  useEffect(() => {
    const t = setTimeout(() => setQ(input.trim()), 300);
    return () => clearTimeout(t);
  }, [input]);
  const list = useQuery({ queryKey: ["skills", { q }], queryFn: () => api.skills({ q }) });

  return (
    <>
      <PageHead
        title="Skills"
        subtitle="Ogni skill è legata a un nodo della tassonomia. Le modifiche manuali bloccano gli elementi modificati."
        actions={
          <a className="btn" href="/api/skills/export.zip">
            Esporta (Agent Skills .zip)
          </a>
        }
      />
      <div className="panel">
        <input
          placeholder="Cerca come farebbe un agente, es. «chi approva una richiesta da 60.000 euro»"
          value={input}
          onChange={(e) => setInput(e.target.value)}
        />
      </div>
      <ErrorBox error={list.error} />
      {list.isLoading ? (
        <Loading />
      ) : list.data?.length ? (
        <div className="panel">
          <table>
            <thead>
              <tr>
                <th>Codice</th>
                <th>Skill</th>
                <th>Nodo</th>
                <th>Tipo</th>
                <th>Versione</th>
                <th>Elementi</th>
                <th>{q ? "Pertinenza" : "Aggiornata"}</th>
              </tr>
            </thead>
            <tbody>
              {list.data.map((s) => (
                <tr key={s.code} className="clickable" onClick={() => navigate(`/skills/${s.code}`)}>
                  <td>
                    <code>{s.code}</code>
                  </td>
                  <td>
                    {s.title} {s.status !== "published" && <Badge value={s.status} />}
                  </td>
                  <td className="small muted">{s.node_code}</td>
                  <td className="small">{TYPE_LABELS[s.type] ?? s.type}</td>
                  <td className="small">{s.version}</td>
                  <td className="small">
                    {s.elements}
                    {s.locked_elements > 0 && <span className="muted"> · {s.locked_elements} bloccati</span>}
                  </td>
                  <td className="small muted">{q ? s.score?.toFixed(2) : formatDate(s.updated_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <Empty>{q ? "Nessuna skill pertinente." : "Nessuna skill: carica e approva un documento."}</Empty>
      )}
    </>
  );
}
