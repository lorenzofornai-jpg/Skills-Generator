import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type AppUser, type Role } from "../../api";
import { t } from "../../i18n";
import { Empty, ErrorBox, Loading, PageHead, formatDate } from "../../ui";
import { ROLE_LABELS, useAuth } from "../auth/auth";

const ROLES: Role[] = ["ai_engineer", "ai_approver", "admin"];

const ROLE_HELP: Record<Role, string> = {
  ai_engineer:
    "Prende in carico le skills, le rifinisce e ne propone la pubblicazione; carica documenti e decide in Revisione.",
  ai_approver: "Approva o respinge la pubblicazione delle skills proposte.",
  admin: "Gestisce impostazioni, modello linguistico, profili MCP e utenti.",
};

function RoleChecks({
  value,
  onChange,
}: {
  value: Role[];
  onChange: (roles: Role[]) => void;
}) {
  return (
    <div className="row" style={{ gap: 12, flexWrap: "wrap" }}>
      {ROLES.map((r) => (
        <label key={r} className="check" title={t(ROLE_HELP[r])}>
          <input
            type="checkbox"
            checked={value.includes(r)}
            onChange={() =>
              onChange(
                value.includes(r)
                  ? value.filter((x) => x !== r)
                  : [...value, r],
              )
            }
          />
          {t(ROLE_LABELS[r])}
        </label>
      ))}
    </div>
  );
}

function NewUser({ onDone }: { onDone: () => void }) {
  const qc = useQueryClient();
  const [form, setForm] = useState({
    username: "",
    display_name: "",
    email: "",
    password: "",
  });
  const [roles, setRoles] = useState<Role[]>(["ai_engineer"]);
  const create = useMutation({
    mutationFn: () => api.createUser({ ...form, roles }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["users"] });
      onDone();
    },
  });
  const set =
    (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) =>
      setForm({ ...form, [k]: e.target.value });
  return (
    <div className="panel stack">
      <h2>{t("Nuovo utente")}</h2>
      <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
        <input
          placeholder={t("Nome utente")}
          autoCapitalize="none"
          value={form.username}
          onChange={set("username")}
        />
        <input
          placeholder={t("Nome e cognome")}
          value={form.display_name}
          onChange={set("display_name")}
        />
        <input
          placeholder={t("Email (facoltativa)")}
          type="email"
          value={form.email}
          onChange={set("email")}
        />
        <input
          placeholder={t("Password iniziale (almeno 10 caratteri)")}
          type="password"
          autoComplete="new-password"
          value={form.password}
          onChange={set("password")}
        />
      </div>
      <RoleChecks value={roles} onChange={setRoles} />
      <p className="small muted">
        {t(
          "Comunica tu la password iniziale alla persona: potrà essere cambiata da un amministratore.",
        )}
      </p>
      <ErrorBox error={create.error} />
      <div className="row">
        <button
          className="primary"
          disabled={
            create.isPending ||
            !form.username ||
            !form.display_name ||
            form.password.length < 10
          }
          onClick={() => create.mutate()}
        >
          {t("Crea utente")}
        </button>
        <button onClick={onDone}>{t("Annulla")}</button>
      </div>
    </div>
  );
}

function UserRow({ user }: { user: AppUser }) {
  const qc = useQueryClient();
  const { me } = useAuth();
  const [roles, setRoles] = useState<Role[]>(user.roles);
  const [password, setPassword] = useState("");
  const patch = useMutation({
    mutationFn: (body: Parameters<typeof api.patchUser>[1]) =>
      api.patchUser(user.id, body),
    onSuccess: (u) => {
      setRoles(u.roles);
      setPassword("");
      qc.invalidateQueries({ queryKey: ["users"] });
      if (u.id === me.id) qc.invalidateQueries({ queryKey: ["auth"] });
    },
    onError: () => setRoles(user.roles),
  });
  const changed =
    roles.slice().sort().join() !== user.roles.slice().sort().join();
  return (
    <tr className={user.active ? "" : "muted"}>
      <td>
        <b>{user.display_name}</b>
        <div className="small muted">
          {user.username}
          {user.email && ` · ${user.email}`}
          {user.id === me.id && ` · ${t("sei tu")}`}
        </div>
      </td>
      <td>
        <RoleChecks value={roles} onChange={setRoles} />
        {changed && (
          <button
            className="small"
            disabled={patch.isPending}
            onClick={() => patch.mutate({ roles })}
          >
            {t("Salva ruoli")}
          </button>
        )}
        <ErrorBox error={patch.error} />
      </td>
      <td className="small">
        {user.last_login_at ? formatDate(user.last_login_at) : "—"}
      </td>
      <td>
        <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
          <input
            type="password"
            placeholder={t("Nuova password")}
            autoComplete="new-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            style={{ width: 150 }}
          />
          <button
            disabled={password.length < 10 || patch.isPending}
            onClick={() => patch.mutate({ password })}
          >
            {t("Reimposta")}
          </button>
          {user.id !== me.id && (
            <button
              className={user.active ? "danger" : ""}
              disabled={patch.isPending}
              onClick={() => patch.mutate({ active: !user.active })}
            >
              {user.active ? t("Disattiva") : t("Riattiva")}
            </button>
          )}
        </div>
      </td>
    </tr>
  );
}

export function UsersPage() {
  const users = useQuery({ queryKey: ["users"], queryFn: api.users });
  const [creating, setCreating] = useState(false);
  return (
    <>
      <PageHead
        title={t("Utenti")}
        subtitle={t(
          "Chi usa l'app e con quali ruoli. Ogni modifica è firmata con il nome dell'utente.",
        )}
        actions={
          !creating && (
            <button className="primary" onClick={() => setCreating(true)}>
              {t("Nuovo utente")}
            </button>
          )
        }
      />
      {creating && <NewUser onDone={() => setCreating(false)} />}
      <div className="panel small muted">
        {ROLES.map((r) => (
          <div key={r}>
            <b>{t(ROLE_LABELS[r])}</b>: {t(ROLE_HELP[r])}
          </div>
        ))}
      </div>
      {users.isLoading ? (
        <Loading />
      ) : users.data?.length ? (
        <div className="panel">
          <table>
            <thead>
              <tr>
                <th>{t("Utente")}</th>
                <th>{t("Ruoli")}</th>
                <th>{t("Ultimo accesso")}</th>
                <th>{t("Password e stato")}</th>
              </tr>
            </thead>
            <tbody>
              {users.data.map((u) => (
                <UserRow key={u.id + u.roles.join() + u.active} user={u} />
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <Empty>{t("Nessun utente.")}</Empty>
      )}
      <ErrorBox error={users.error} />
    </>
  );
}
