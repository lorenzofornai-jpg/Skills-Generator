import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { api, type NewSkillInput } from "../../api";
import { t } from "../../i18n";
import { ErrorBox, typeLabel } from "../../ui";

const TYPES: NewSkillInput["type"][] = [
  "procedural",
  "decisional",
  "reference",
];

const TYPE_HINTS: Record<NewSkillInput["type"], string> = {
  procedural: "passi da eseguire in ordine",
  decisional: "regole e soglie per decidere",
  reference: "informazioni da consultare",
};

/** An empty skill written by hand: the user picks where it lives, then fills it in the editor. */
export function NewSkillForm({
  nodeCode,
  onCancel,
}: {
  nodeCode?: string; // fixed when opened from a taxonomy node
  onCancel: () => void;
}) {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const tax = useQuery({
    queryKey: ["taxonomy"],
    queryFn: api.taxonomy,
    enabled: !nodeCode,
  });
  const [form, setForm] = useState<NewSkillInput>({
    node_code: nodeCode ?? "",
    title: "",
    type: "procedural",
    trigger_description: "",
  });
  const create = useMutation({
    mutationFn: () => api.createSkill(form),
    onSuccess: ({ code }) => {
      qc.invalidateQueries({ queryKey: ["skills"] });
      qc.invalidateQueries({ queryKey: ["taxonomy"] });
      navigate(`/skills/${code}`);
    },
  });
  const nodes = (tax.data ?? []).filter((n) => n.kind !== "domain");
  return (
    <div className="stack" style={{ gap: 8 }}>
      {!nodeCode && (
        <label className="stack">
          <span className="small muted">
            {t("Processo o sottoprocesso a cui appartiene")}
          </span>
          <select
            value={form.node_code}
            onChange={(e) => setForm({ ...form, node_code: e.target.value })}
          >
            <option value="">{t("Scegli il nodo…")}</option>
            {nodes.map((n) => (
              <option key={n.code} value={n.code}>
                {"  ".repeat(n.depth - 1)}
                {n.code} · {n.name}
              </option>
            ))}
          </select>
        </label>
      )}
      <label className="stack">
        <span className="small muted">{t("Titolo")}</span>
        <input
          placeholder={t("Un'attività, es. «Valutare un reso»")}
          value={form.title}
          onChange={(e) => setForm({ ...form, title: e.target.value })}
        />
      </label>
      <label className="stack">
        <span className="small muted">{t("Tipo")}</span>
        <select
          value={form.type}
          onChange={(e) =>
            setForm({ ...form, type: e.target.value as NewSkillInput["type"] })
          }
        >
          {TYPES.map((ty) => (
            <option key={ty} value={ty}>
              {typeLabel(ty)} — {t(TYPE_HINTS[ty])}
            </option>
          ))}
        </select>
      </label>
      <label className="stack">
        <span className="small muted">
          {t("Descrizione per gli agenti (facoltativa)")}
        </span>
        <textarea
          rows={3}
          placeholder={t(
            "Cosa fa e quando usarla, in terza persona: «Guida… Da usare quando…». Se la lasci vuota l'app ne propone una.",
          )}
          value={form.trigger_description}
          onChange={(e) =>
            setForm({ ...form, trigger_description: e.target.value })
          }
        />
      </label>
      <div className="row">
        <button
          className="primary"
          disabled={!form.node_code || !form.title.trim() || create.isPending}
          onClick={() => create.mutate()}
        >
          {create.isPending ? t("Creazione…") : t("Crea skill")}
        </button>
        <button onClick={onCancel}>{t("Annulla")}</button>
      </div>
      <ErrorBox error={create.error} />
      <p className="small muted">
        {t(
          "La skill nasce vuota: dopo la creazione si apre l'editor, dove aggiungi passi, regole ed eccezioni. Titolo e descrizione restano bloccati: i caricamenti successivi non li cambiano.",
        )}
      </p>
    </div>
  );
}
