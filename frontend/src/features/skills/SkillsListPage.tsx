import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { api } from "../../api";
import { t } from "../../i18n";
import { useHasRole } from "../auth/auth";
import { NewSkillForm } from "./NewSkill";
import {
  Badge,
  Empty,
  ErrorBox,
  Loading,
  PageHead,
  formatDate,
  typeLabel,
} from "../../ui";

export function SkillsListPage() {
  const navigate = useNavigate();
  const canEdit = useHasRole("ai_engineer");
  const [creating, setCreating] = useState(false);
  const [input, setInput] = useState("");
  const [q, setQ] = useState("");
  useEffect(() => {
    const timer = setTimeout(() => setQ(input.trim()), 300);
    return () => clearTimeout(timer);
  }, [input]);
  const list = useQuery({
    queryKey: ["skills", { q }],
    queryFn: () => api.skills({ q }),
  });

  return (
    <>
      <PageHead
        title="Skills"
        subtitle={t(
          "Ogni skill è legata a un nodo della tassonomia. Le modifiche manuali bloccano gli elementi modificati.",
        )}
        actions={
          <>
            {canEdit && !creating && (
              <button className="primary" onClick={() => setCreating(true)}>
                + {t("Nuova skill")}
              </button>
            )}
            <a className="btn" href="/api/skills/export.zip">
              {t("Esporta (Agent Skills .zip)")}
            </a>
          </>
        }
      />
      {creating && (
        <div className="panel">
          <h3>{t("Nuova skill")}</h3>
          <NewSkillForm onCancel={() => setCreating(false)} />
        </div>
      )}
      <div className="panel">
        <input
          placeholder={t(
            "Cerca come farebbe un agente, es. «chi approva una richiesta da 60.000 euro»",
          )}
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
                <th>{t("Codice")}</th>
                <th>Skill</th>
                <th>{t("Nodo")}</th>
                <th>{t("Tipo")}</th>
                <th>{t("Versione")}</th>
                <th>{t("Elementi")}</th>
                <th>{q ? t("Pertinenza") : t("Aggiornata")}</th>
              </tr>
            </thead>
            <tbody>
              {list.data.map((s) => (
                <tr
                  key={s.code}
                  className="clickable"
                  onClick={() => navigate(`/skills/${s.code}`)}
                >
                  <td>
                    <code>{s.code}</code>
                  </td>
                  <td>
                    {s.title}{" "}
                    {s.status !== "published" && <Badge value={s.status} />}
                    {!s.usage.execute && (
                      <Badge value="validation" label={t("solo validazione")} />
                    )}
                  </td>
                  <td className="small muted">{s.node_code}</td>
                  <td className="small">{typeLabel(s.type)}</td>
                  <td className="small">{s.version}</td>
                  <td className="small">
                    {s.elements}
                    {s.locked_elements > 0 && (
                      <span className="muted">
                        {" "}
                        · {t("{n} bloccati", { n: s.locked_elements })}
                      </span>
                    )}
                  </td>
                  <td className="small muted">
                    {q ? s.score?.toFixed(2) : formatDate(s.updated_at)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <Empty>
          {q
            ? t("Nessuna skill pertinente.")
            : t("Nessuna skill: carica e approva un documento.")}
        </Empty>
      )}
    </>
  );
}
