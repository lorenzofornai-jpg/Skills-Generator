import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type PlatformPromptView } from "../../api";
import { lang, t } from "../../i18n";
import { Badge, ErrorBox, Loading } from "../../ui";

/** One prompt: draft from the template, or the user's locked text. */
function PromptBox({
  view,
  save,
  reset,
  draftNote,
}: {
  view: PlatformPromptView;
  draftNote: string;
  save: (text: string) => Promise<unknown>;
  reset: () => Promise<unknown>;
}) {
  const [text, setText] = useState(view.text);
  const [copied, setCopied] = useState(false);
  const saving = useMutation({ mutationFn: () => save(text) });
  const resetting = useMutation({ mutationFn: reset });
  const changed = text.trim() !== view.text.trim();
  return (
    <div className="stack" style={{ gap: 8 }}>
      <div className="row">
        <span className="grow">
          {view.locked ? (
            <Badge value="locked" label={t("testo tuo · bloccato")} />
          ) : (
            <Badge value="draft" label={t("bozza dal modello")} />
          )}
          {view.locked && view.updated_by && (
            <span className="small muted">
              {" "}
              {t("modificato da {who}", { who: view.updated_by })}
            </span>
          )}
        </span>
        <button
          onClick={() => {
            navigator.clipboard?.writeText(text);
            setCopied(true);
            setTimeout(() => setCopied(false), 1500);
          }}
        >
          {copied ? t("Copiato") : t("Copia")}
        </button>
      </div>
      {view.paste_hint && <p className="small muted">{view.paste_hint}</p>}
      <textarea
        rows={Math.min(24, Math.max(8, text.split("\n").length + 1))}
        style={{ fontFamily: "var(--mono, monospace)", fontSize: 13 }}
        value={text}
        onChange={(e) => setText(e.target.value)}
      />
      <div className="row">
        <button
          className="primary"
          disabled={!changed || !text.trim() || saving.isPending}
          onClick={() => saving.mutate()}
        >
          {t("Salva il mio testo")}
        </button>
        {changed && (
          <button onClick={() => setText(view.text)}>{t("Annulla")}</button>
        )}
        {view.locked && (
          <button
            disabled={resetting.isPending}
            onClick={() => resetting.mutate()}
          >
            {t("Ripristina bozza")}
          </button>
        )}
      </div>
      <ErrorBox error={saving.error ?? resetting.error} />
      <p className="small muted">
        {view.locked
          ? t(
              "Il testo è tuo: resta così anche se la skill cambia. «Ripristina bozza» torna al modello, aggiornato con i dati attuali.",
            )
          : draftNote}
      </p>
    </div>
  );
}

/** The prompts of one skill, one tab per platform. */
export function SkillPrompts({ code }: { code: string }) {
  const qc = useQueryClient();
  const key = ["skill-prompts", code, lang()];
  const prompts = useQuery({
    queryKey: key,
    queryFn: () => api.skillPrompts(code),
  });
  const [active, setActive] = useState(0);
  if (prompts.error) return <ErrorBox error={prompts.error} />;
  if (!prompts.data) return <Loading />;
  const view = prompts.data[active];
  if (!view) return null;
  const done = (data: PlatformPromptView[]) => qc.setQueryData(key, data);
  return (
    <div className="panel">
      <p className="small muted" style={{ marginTop: 0 }}>
        {t(
          "Testo da aggiungere alle istruzioni dell'agente perché trovi subito questa skill e la usi come previsto (esecuzione o validazione).",
        )}
      </p>
      <div className="tabs">
        {prompts.data.map((p, i) => (
          <button
            key={p.platform}
            className={i === active ? "active" : ""}
            onClick={() => setActive(i)}
          >
            {p.label}
            {p.locked ? " ●" : ""}
          </button>
        ))}
      </div>
      <PromptBox
        key={`${view.platform}-${view.locked}-${view.text}`}
        view={view}
        save={(text) =>
          api.putSkillPrompt(code, view.platform, text).then(done)
        }
        reset={() => api.resetSkillPrompt(code, view.platform).then(done)}
        draftNote={t(
          "La bozza si aggiorna da sola quando cambiano la skill o il suo uso. Se la modifichi e salvi, diventa tua e resta bloccata.",
        )}
      />
    </div>
  );
}

/** The instructions of the agent connected to an MCP profile. */
export function AgentPrompt({ profileId }: { profileId: string }) {
  const qc = useQueryClient();
  const key = ["agent-prompt", profileId, lang()];
  const prompt = useQuery({
    queryKey: key,
    queryFn: () => api.agentPrompt(profileId),
  });
  if (prompt.error) return <ErrorBox error={prompt.error} />;
  if (!prompt.data) return <Loading />;
  const done = (data: PlatformPromptView) => qc.setQueryData(key, data);
  const view = prompt.data;
  return (
    <PromptBox
      key={`${view.locked}-${view.text}`}
      view={view}
      save={(text) => api.putAgentPrompt(profileId, text).then(done)}
      reset={() => api.resetAgentPrompt(profileId).then(done)}
      draftNote={t(
        "La bozza si aggiorna da sola quando cambiano il profilo o le skills nel suo ambito. Se la modifichi e salvi, diventa tua e resta bloccata.",
      )}
    />
  );
}
