import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { NavLink, Navigate, Route, Routes } from "react-router-dom";
import { api, currentUser, setCurrentUser } from "./api";
import {
  McpProfileDetailPage,
  McpProfilesPage,
} from "./features/mcp/McpProfilesPage";
import {
  ReviewDetailPage,
  ReviewListPage,
} from "./features/review/ReviewPages";
import { SettingsPage } from "./features/settings/SettingsPage";
import { SkillEditorPage } from "./features/skills/SkillEditorPage";
import { SkillsListPage } from "./features/skills/SkillsListPage";
import { TaxonomyPage } from "./features/taxonomy/TaxonomyPage";
import { UploadsPage } from "./features/uploads/UploadsPage";
import { Spinner, isActive, useJobs } from "./features/uploads/jobProgress";
import { LangSwitch, t } from "./i18n";
import { Empty, PageHead } from "./ui";

function Placeholder({ title, text }: { title: string; text: string }) {
  return (
    <>
      <PageHead title={title} />
      <Empty>{text}</Empty>
    </>
  );
}

export function App() {
  const [user, setUser] = useState(currentUser());
  const pending = useQuery({
    queryKey: ["changesets", "in_review"],
    queryFn: () => api.changesets("in_review"),
    refetchInterval: 15000,
  });
  const toReview = pending.data?.length ?? 0;
  const running = useJobs().data?.filter(isActive).length ?? 0;

  return (
    <div className="layout">
      <nav className="sidebar">
        <div className="brand">
          Skills Generator
          <small>{t("process skills per agenti AI")}</small>
        </div>
        <NavLink
          to="/uploads"
          title={running ? t("Elaborazione in corso") : undefined}
        >
          {t("Caricamenti")} {running > 0 && <Spinner light />}
        </NavLink>
        <NavLink to="/review">
          {t("Revisione")}{" "}
          {toReview > 0 && <span className="pill">{toReview}</span>}
        </NavLink>
        <NavLink to="/taxonomy">{t("Tassonomia")}</NavLink>
        <NavLink to="/skills">Skills</NavLink>
        <NavLink to="/mcp-profiles">{t("Profili MCP")}</NavLink>
        <NavLink to="/improvement">{t("Miglioramento")}</NavLink>
        <NavLink to="/settings">{t("Impostazioni")}</NavLink>
        <div className="spacer" />
        <label htmlFor="user">{t("Utente (firma delle modifiche)")}</label>
        <input
          id="user"
          value={user}
          onChange={(e) => {
            setUser(e.target.value);
            setCurrentUser(e.target.value);
          }}
        />
      </nav>
      <main>
        <div className="topbar">
          <LangSwitch />
        </div>
        <Routes>
          <Route path="/" element={<Navigate to="/skills" replace />} />
          <Route path="/uploads" element={<UploadsPage />} />
          <Route path="/review" element={<ReviewListPage />} />
          <Route path="/review/:id" element={<ReviewDetailPage />} />
          <Route path="/taxonomy" element={<TaxonomyPage />} />
          <Route path="/skills" element={<SkillsListPage />} />
          <Route path="/skills/:code" element={<SkillEditorPage />} />
          <Route path="/mcp-profiles" element={<McpProfilesPage />} />
          <Route path="/mcp-profiles/:id" element={<McpProfileDetailPage />} />
          <Route
            path="/improvement"
            element={
              <Placeholder
                title={t("Auto-miglioramento")}
                text={t(
                  "Proposte, eval e approvazioni della metodologia: milestone M4.",
                )}
              />
            }
          />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="*" element={<Empty>{t("Pagina non trovata.")}</Empty>} />
        </Routes>
      </main>
    </div>
  );
}
