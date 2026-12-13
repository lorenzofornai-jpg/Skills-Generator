import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type BestPracticeResult } from "../../api";
import { t } from "../../i18n";
import { Empty, ErrorBox, Loading, PageHead, formatDate } from "../../ui";

function asText(r: BestPracticeResult): string {
  const lines = [
    `Best practice delle skills — verifica del ${formatDate(r.checked_at)} (metodologia ${r.methodology_version})`,
    r.source_url,
    "",
    r.summary,
    "",
    ...r.proposals.flatMap((p, i) => [
      `${i + 1}. ${p.topic} [${p.where}]`,
      `   Guida: ${p.guide_says}`,
      `   Oggi: ${p.app_does}`,
      `   Modifica: ${p.change}`,
    ]),
  ];
  return lines.join("\n");
}

function Result({ r }: { r: BestPracticeResult }) {
  return (
    <div className="panel">
      <div className="row" style={{ alignItems: "baseline" }}>
        <h2 className="grow">
          {t("Verifica del {date}", { date: formatDate(r.checked_at) })}
        </h2>
        <span className="small muted">
          {t("metodologia {v}", { v: r.methodology_version })}
        </span>
      </div>
      <p className="small">
        {r.first_check
          ? t(
              "Prima verifica: la versione attuale della guida è stata registrata.",
            )
          : r.changed
            ? t("La guida è cambiata dall'ultima verifica.")
            : t("La guida non è cambiata dall'ultima verifica.")}{" "}
        <a href={r.source_url} target="_blank" rel="noreferrer">
          {t("Apri la guida")}
        </a>
      </p>
      {!r.analysed && (
        <div className="alert warn">
          {t(
            "Nessun modello linguistico configurato: è stato verificato solo se la guida è cambiata. Configura Claude in Impostazioni per avere le proposte.",
          )}
        </div>
      )}
      {r.summary && <p>{r.summary}</p>}
      {r.analysed && r.proposals.length === 0 && (
        <Empty>
          {t("Nessuna modifica proposta: la metodologia segue la guida.")}
        </Empty>
      )}
      {r.proposals.length > 0 && (
        <>
          <h3>{t("Modifiche proposte alla metodologia")}</h3>
          <ol className="proposals">
            {r.proposals.map((p, i) => (
              <li key={i}>
                <b>{p.topic}</b> <code className="small">{p.where}</code>
                <div className="small">
                  <b>{t("La guida chiede")}:</b> {p.guide_says}
                </div>
                <div className="small">
                  <b>{t("Oggi l'app")}:</b> {p.app_does}
                </div>
                <div className="small">
                  <b>{t("Modifica")}:</b> {p.change}
                </div>
              </li>
            ))}
          </ol>
          <div className="row">
            <button onClick={() => navigator.clipboard?.writeText(asText(r))}>
              {t("Copia come testo")}
            </button>
            <span className="small muted">
              {t(
                "Le proposte non cambiano nulla da sole: diventano una nuova versione della metodologia, da approvare.",
              )}
            </span>
          </div>
        </>
      )}
    </div>
  );
}

export function ImprovementPage() {
  const qc = useQueryClient();
  const last = useQuery({
    queryKey: ["best-practices"],
    queryFn: api.bestPractices,
  });
  const check = useMutation({
    mutationFn: api.checkBestPractices,
    onSuccess: (r) => qc.setQueryData(["best-practices"], r),
  });
  return (
    <>
      <PageHead
        title={t("Miglioramento")}
        subtitle={t(
          "Allineamento della metodologia alle best practice di Anthropic per le skills.",
        )}
      />
      <div className="panel">
        <b>{t("Best practice delle skills")}</b>
        <p className="small muted">
          {t(
            "Ogni nuova skill viene già controllata con le regole della guida (nome, descrizione d'uso, lunghezza, date, frasi di test): gli scostamenti compaiono in Revisione. Quando vuoi, l'app rilegge la guida e propone come aggiornare la metodologia. Non parte mai da sola.",
          )}
        </p>
        <button
          className="primary"
          disabled={check.isPending}
          onClick={() => check.mutate()}
        >
          {check.isPending
            ? t("Lettura della guida e confronto…")
            : t("Verifica best practice")}
        </button>
        <ErrorBox error={check.error ?? last.error} />
      </div>
      {last.isLoading ? (
        <Loading />
      ) : last.data ? (
        <Result r={last.data} />
      ) : null}
    </>
  );
}
