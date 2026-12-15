import {
  createContext,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { ApiError, api, type Me, type Role } from "../../api";
import { LangSwitch, t } from "../../i18n";
import { ErrorBox, Loading } from "../../ui";

type Auth = { me: Me; mode: "local" | "oidc" | "off"; logout: () => void };

const AuthContext = createContext<Auth | null>(null);

export function useAuth(): Auth {
  const auth = useContext(AuthContext);
  if (!auth) throw new Error("useAuth outside AuthGate");
  return auth;
}

export function useHasRole(role: Role): boolean {
  return useAuth().me.roles.includes(role);
}

export const ROLE_LABELS: Record<Role, string> = {
  ai_engineer: "AI Engineer",
  ai_approver: "AI Approver",
  admin: "Amministratore",
};

/** Shows the first-run, login or the app, depending on who is signed in. */
export function AuthGate({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const status = useQuery({
    queryKey: ["auth"],
    queryFn: api.authStatus,
    retry: false,
  });
  useEffect(() => {
    const expired = () => qc.invalidateQueries({ queryKey: ["auth"] });
    window.addEventListener("sg-unauthorized", expired);
    return () => window.removeEventListener("sg-unauthorized", expired);
  }, [qc]);

  if (status.isLoading) return <Loading />;
  if (!status.data) return <ErrorBox error={status.error} />;
  const { mode, setup_required, user } = status.data;
  // Drop the data of the previous user, then ask the server who is signed in.
  // (qc.clear() would also remove the "auth" query, so nothing would refetch
  // and the page would stay where it is.)
  const refresh = () => {
    qc.removeQueries({ predicate: (q) => q.queryKey[0] !== "auth" });
    return qc.refetchQueries({ queryKey: ["auth"] });
  };
  const signedIn = () => {
    navigate("/uploads", { replace: true }); // every user starts from the uploads page
    void refresh();
  };
  if (setup_required) return <SetupPage onDone={signedIn} />;
  if (!user) return <LoginPage onDone={signedIn} />;
  const logout = () => {
    api.logout().finally(() => {
      void refresh();
    });
  };
  return (
    <AuthContext.Provider value={{ me: user, mode, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

function Centered({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="auth-page">
      <div className="auth-lang">
        <LangSwitch />
      </div>
      <div className="panel auth-card">
        <div className="brand-dark">
          Skills Generator
          <small>{t("process skills per agenti AI")}</small>
        </div>
        <h1>{title}</h1>
        {children}
      </div>
    </div>
  );
}

function LoginPage({ onDone }: { onDone: () => void }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    api
      .login(username, password)
      .then(onDone)
      .catch(setError)
      .finally(() => setBusy(false));
  };
  return (
    <Centered title={t("Accedi")}>
      <form onSubmit={submit} className="stack">
        <label className="stack">
          <span className="small muted">{t("Nome utente")}</span>
          <input
            autoComplete="username"
            autoCapitalize="none"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
          />
        </label>
        <label className="stack">
          <span className="small muted">{t("Password")}</span>
          <input
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </label>
        <ErrorBox error={error} />
        <button className="primary" disabled={busy || !username || !password}>
          {busy ? t("Accesso…") : t("Accedi")}
        </button>
      </form>
    </Centered>
  );
}

function SetupPage({ onDone }: { onDone: () => void }) {
  const [form, setForm] = useState({
    username: "",
    display_name: "",
    email: "",
    password: "",
    repeat: "",
  });
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const set =
    (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) =>
      setForm({ ...form, [k]: e.target.value });
  const mismatch = form.repeat !== "" && form.repeat !== form.password;
  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    if (busy) return; // a double tap must not send the form twice
    setBusy(true);
    api
      .setup({
        username: form.username,
        display_name: form.display_name,
        email: form.email,
        password: form.password,
      })
      .then(onDone)
      // 409: the administrator was created meanwhile (e.g. by the first of two taps): go to the login
      .catch((err) =>
        err instanceof ApiError && err.status === 409
          ? onDone()
          : setError(err),
      )
      .finally(() => setBusy(false));
  };
  return (
    <Centered title={t("Primo accesso: crea l'amministratore")}>
      <p className="small muted">
        {t(
          "Nessun utente esiste ancora. Il primo utente è amministratore e ha tutti i ruoli (AI Engineer, AI Approver, Amministratore): potrai poi creare gli altri utenti e cambiare i ruoli dalla pagina Utenti.",
        )}
      </p>
      <form onSubmit={submit} className="stack">
        <label className="stack">
          <span className="small muted">{t("Nome utente")}</span>
          <input
            autoComplete="username"
            autoCapitalize="none"
            value={form.username}
            onChange={set("username")}
          />
        </label>
        <label className="stack">
          <span className="small muted">
            {t("Nome e cognome (firma delle modifiche)")}
          </span>
          <input value={form.display_name} onChange={set("display_name")} />
        </label>
        <label className="stack">
          <span className="small muted">{t("Email (facoltativa)")}</span>
          <input type="email" value={form.email} onChange={set("email")} />
        </label>
        <label className="stack">
          <span className="small muted">
            {t("Password (almeno 10 caratteri)")}
          </span>
          <input
            type="password"
            autoComplete="new-password"
            value={form.password}
            onChange={set("password")}
          />
        </label>
        <label className="stack">
          <span className="small muted">{t("Ripeti la password")}</span>
          <input
            type="password"
            autoComplete="new-password"
            value={form.repeat}
            onChange={set("repeat")}
          />
        </label>
        {mismatch && (
          <div className="alert error">
            {t("Le due password non coincidono.")}
          </div>
        )}
        <ErrorBox error={error} />
        <button
          className="primary"
          disabled={
            busy ||
            !form.username ||
            !form.display_name ||
            form.password.length < 10 ||
            form.password !== form.repeat
          }
        >
          {busy ? t("Creazione…") : t("Crea l'amministratore ed entra")}
        </button>
      </form>
    </Centered>
  );
}
