import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  api,
  type LlmProvider,
  type LlmSettings,
  type LlmSettingsInput,
} from "../../api";
import { t, tr } from "../../i18n";
import { ErrorBox, Loading, PageHead } from "../../ui";

const SUGGESTED_MODELS = ["qwen2.5:7b", "llama3.1:8b", "mistral-nemo"];

function currentLabel(s: LlmSettings): string {
  if (!s.ready) return t("Nessun modello configurato");
  return s.provider === "ollama"
    ? `Ollama · ${s.ollama_model}`
    : "Claude (Anthropic)";
}

function KeyStatus({ s }: { s: LlmSettings }) {
  if (!s.anthropic_key_set)
    return <span className="muted">{t("Nessuna chiave configurata.")}</span>;
  const where =
    s.anthropic_key_source === "app"
      ? t("inserita in questa pagina")
      : t("dal file .env del server");
  return (
    <span>
      {t("Chiave configurata")}
      {s.anthropic_key_hint && (
        <>
          {" "}
          ({t("termina con")} <code>{s.anthropic_key_hint}</code>)
        </>
      )}
      , {where}.
    </span>
  );
}

function OllamaModelPicker({
  url,
  value,
  onChange,
}: {
  url: string;
  value: string;
  onChange: (v: string) => void;
}) {
  const models = useQuery({
    queryKey: ["ollama-models", url],
    queryFn: () => api.ollamaModels(url),
    enabled: url.trim().length > 0,
    retry: false,
  });
  const installed = models.data ?? [];
  const known =
    value && !installed.includes(value) ? [value, ...installed] : installed;
  return (
    <label>
      <span className="small muted">{t("Modello")}</span>
      <div className="row">
        {models.isSuccess && installed.length > 0 ? (
          <select
            className="grow"
            value={value}
            onChange={(e) => onChange(e.target.value)}
          >
            <option value="">— {t("scegli un modello installato")} —</option>
            {known.map((m) => (
              <option key={m} value={m}>
                {m}
                {!installed.includes(m) ? ` (${t("non installato")})` : ""}
              </option>
            ))}
          </select>
        ) : (
          <input
            className="grow"
            value={value}
            onChange={(e) => onChange(e.target.value)}
            placeholder={`${t("es.")} ${SUGGESTED_MODELS[0]}`}
          />
        )}
        <button
          type="button"
          onClick={() => models.refetch()}
          disabled={models.isFetching}
        >
          {models.isFetching ? t("Lettura…") : t("Aggiorna elenco")}
        </button>
      </div>
      {models.isError && (
        <>
          <span className="small" style={{ color: "var(--danger)" }}>
            {tr((models.error as Error).message)}
          </span>
          <OllamaHelp />
        </>
      )}
      {models.isSuccess && installed.length === 0 && (
        <span className="small muted">
          {t(
            "Ollama risponde ma non ha modelli installati. Installane uno dal terminale del server, per esempio",
          )}{" "}
          <code>ollama pull {SUGGESTED_MODELS[0]}</code>.
        </span>
      )}
    </label>
  );
}

/** What is missing when Ollama does not answer: it is a separate program, not part of the app. */
function OllamaHelp() {
  return (
    <div className="alert warn small">
      <b>{t("Cosa serve per usare Ollama")}</b>
      <p style={{ margin: "4px 0" }}>
        {t(
          "Ollama è un programma separato dall'APP: va installato e avviato sul server dove gira l'APP. Il codespace non lo include, perché l'installazione automatica prepara solo l'APP e il database.",
        )}
      </p>
      <ol style={{ margin: "4px 0", paddingLeft: 20 }}>
        <li>
          {t("Installare Ollama (Linux):")}{" "}
          <code>curl -fsSL https://ollama.com/install.sh | sh</code>
        </li>
        <li>
          {t("Avviarlo in un terminale separato, da lasciare aperto:")}{" "}
          <code>ollama serve</code>
        </li>
        <li>
          {t("Scaricare un modello (diversi GB: serve spazio su disco):")}{" "}
          <code>ollama pull {SUGGESTED_MODELS[0]}</code>
        </li>
        <li>
          {t("Indicare qui sopra l'indirizzo, di solito")}{" "}
          <code>http://localhost:11434</code>
          {t(", poi «Aggiorna elenco» e scegliere il modello.")}
        </li>
      </ol>
      <p style={{ margin: "4px 0" }}>
        {t(
          "Senza GPU l'estrazione è lenta: anche mezz'ora per un documento breve. Per le prove conviene Claude.",
        )}
      </p>
    </div>
  );
}

export function SettingsPage() {
  const qc = useQueryClient();
  const settings = useQuery({
    queryKey: ["llm-settings"],
    queryFn: api.llmSettings,
  });
  const [provider, setProvider] = useState<LlmProvider>("claude");
  const [newKey, setNewKey] = useState("");
  const [ollamaUrl, setOllamaUrl] = useState("");
  const [ollamaModel, setOllamaModel] = useState("");
  const [result, setResult] = useState<{ ok: boolean; message: string } | null>(
    null,
  );

  useEffect(() => {
    if (!settings.data) return;
    setProvider(settings.data.provider);
    setOllamaUrl(settings.data.ollama_url);
    setOllamaModel(settings.data.ollama_model);
  }, [settings.data]);

  const input = (): LlmSettingsInput => ({
    provider,
    anthropic_api_key: newKey.trim() ? newKey.trim() : undefined,
    ollama_url: ollamaUrl,
    ollama_model: ollamaModel,
  });
  const onSaved = (s: LlmSettings) => {
    qc.setQueryData(["llm-settings"], s);
    setNewKey("");
  };
  const save = useMutation({
    mutationFn: () => api.saveLlmSettings(input()),
    onSuccess: (s) => {
      onSaved(s);
      setResult({
        ok: s.ready,
        message: s.ready
          ? t("Impostazioni salvate.")
          : t("Salvate, ma la configurazione è incompleta."),
      });
    },
  });
  const removeKey = useMutation({
    mutationFn: () =>
      api.saveLlmSettings({ ...input(), anthropic_api_key: "" }),
    onSuccess: (s) => {
      onSaved(s);
      setResult({ ok: true, message: t("Chiave rimossa.") });
    },
  });
  const test = useMutation({
    mutationFn: () => api.testLlmSettings(input()),
    onSuccess: setResult,
  });

  if (settings.isLoading) return <Loading />;
  if (settings.isError || !settings.data)
    return <ErrorBox error={settings.error} />;
  const s = settings.data;
  const busy = save.isPending || test.isPending || removeKey.isPending;

  return (
    <>
      <PageHead
        title={t("Impostazioni")}
        subtitle={t(
          "Il modello linguistico che legge i documenti, compone le skills e confronta gli aggiornamenti.",
        )}
      />
      <div className="panel">
        <div className="panel-head">
          <b>{t("Modello linguistico")}</b>
          <span className={`pill-status ${s.ready ? "ok" : "ko"}`}>
            {t("In uso:")} {currentLabel(s)}
          </span>
        </div>

        <div className="choices" role="radiogroup">
          <label
            className={`choice ${provider === "claude" ? "selected" : ""}`}
          >
            <input
              type="radio"
              checked={provider === "claude"}
              onChange={() => setProvider("claude")}
            />
            <b>Claude (Anthropic)</b>
            <span className="small muted">
              {t(
                "Massima qualità e velocità. I brani dei documenti vengono inviati ad Anthropic tramite la tua chiave API.",
              )}
            </span>
          </label>
          <label
            className={`choice ${provider === "ollama" ? "selected" : ""}`}
          >
            <input
              type="radio"
              checked={provider === "ollama"}
              onChange={() => setProvider("ollama")}
            />
            <b>Ollama on-prem</b>
            <span className="small muted">
              {t(
                "Modello open-source sul tuo server: i documenti non escono dall'azienda. Senza GPU l'estrazione è lenta.",
              )}
            </span>
          </label>
        </div>

        {provider === "claude" ? (
          <>
            <p>
              <KeyStatus s={s} />
            </p>
            <label>
              <span className="small muted">
                {s.anthropic_key_set
                  ? t("Sostituisci la chiave API")
                  : t("Chiave API di Claude")}
              </span>
              <input
                type="password"
                autoComplete="off"
                value={newKey}
                onChange={(e) => setNewKey(e.target.value)}
                placeholder="sk-ant-…"
              />
            </label>
            <p className="small muted">
              {t(
                "La chiave viene salvata cifrata e non viene più mostrata. Si crea su console.anthropic.com → API Keys.",
              )}
            </p>
          </>
        ) : (
          <>
            <label>
              <span className="small muted">
                {t("Indirizzo del server Ollama")}
              </span>
              <input
                value={ollamaUrl}
                onChange={(e) => setOllamaUrl(e.target.value)}
                placeholder="http://localhost:11434"
              />
            </label>
            <OllamaModelPicker
              url={ollamaUrl}
              value={ollamaModel}
              onChange={setOllamaModel}
            />
            <p className="small muted">
              {t(
                "Consigliati per l'estrazione: modelli da 7–14 miliardi di parametri con buon supporto all'italiano e al JSON ({models}). La chiave di Claude, se presente, resta salvata: puoi tornare a Claude in qualsiasi momento.",
                { models: SUGGESTED_MODELS.join(", ") },
              )}
            </p>
          </>
        )}

        {result && (
          <div className={`alert ${result.ok ? "info" : "error"}`}>
            {tr(result.message)}
          </div>
        )}
        {(save.isError || removeKey.isError) && (
          <ErrorBox error={save.error ?? removeKey.error} />
        )}

        <div className="row">
          <button type="button" onClick={() => test.mutate()} disabled={busy}>
            {test.isPending ? t("Verifica…") : t("Verifica connessione")}
          </button>
          <button
            type="button"
            className="primary"
            onClick={() => save.mutate()}
            disabled={busy}
          >
            {save.isPending ? t("Salvataggio…") : t("Salva")}
          </button>
          <span className="grow" />
          {provider === "claude" && s.anthropic_key_source === "app" && (
            <button
              type="button"
              onClick={() => removeKey.mutate()}
              disabled={busy}
            >
              {t("Rimuovi chiave")}
            </button>
          )}
        </div>
        <p className="small muted" style={{ marginTop: 12 }}>
          {t(
            "Le modifiche valgono dal prossimo caricamento: un'elaborazione già in corso termina con il modello precedente.",
          )}
        </p>
      </div>
    </>
  );
}
