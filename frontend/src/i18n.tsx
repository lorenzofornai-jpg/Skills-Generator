/**
 * Interface language (Italian or English), chosen at the top right and remembered in the browser.
 *
 * Italian text is the key: `t("Revisione")` returns "Review" in English. Placeholders: `t("{n} operazioni",
 * { n: 3 })`. Text written by the server (summaries, notes, rationales, errors) goes through `tr()`, which
 * translates the fixed templates; what Claude writes (skills, rationales) stays in the content language
 * set by the methodology.
 */
import {
  Fragment,
  createContext,
  useContext,
  useState,
  type ReactNode,
} from "react";
import { EN, EN_SERVER } from "./i18n.en";

export type Lang = "it" | "en";
const KEY = "skillsgen.lang";

function initialLang(): Lang {
  try {
    const saved = localStorage.getItem(KEY);
    if (saved === "it" || saved === "en") return saved;
  } catch {
    /* storage unavailable: use the browser language */
  }
  return navigator.language?.toLowerCase().startsWith("it") ? "it" : "en";
}

let current: Lang = initialLang();

export function lang(): Lang {
  return current;
}

export function locale(): string {
  return current === "it" ? "it-IT" : "en-GB";
}

type Vars = Record<string, string | number>;

function fill(text: string, vars?: Vars): string {
  if (!vars) return text;
  return text.replace(/\{(\w+)\}/g, (m, k: string) =>
    k in vars ? String(vars[k]) : m,
  );
}

/** UI text: the Italian source string, or its English translation. */
export function t(it: string, vars?: Vars): string {
  if (current === "en") {
    const en = EN[it];
    return fill(en ?? it, vars);
  }
  return fill(it, vars);
}

/** Text produced by the server from fixed Italian templates. Unknown text is returned unchanged. */
export function tr(text: string | null | undefined): string {
  if (!text) return "";
  if (current === "it") return text;
  if (EN[text] !== undefined) return EN[text];
  let out = text;
  for (const [pattern, replacement] of EN_SERVER)
    out = out.replace(pattern, replacement);
  return out;
}

const LangContext = createContext<{ lang: Lang; setLang: (l: Lang) => void }>({
  lang: current,
  setLang: () => {},
});

export function LangProvider({ children }: { children: ReactNode }) {
  const [value, setValue] = useState<Lang>(current);
  const setLang = (l: Lang) => {
    current = l;
    document.documentElement.lang = l;
    try {
      localStorage.setItem(KEY, l);
    } catch {
      /* not remembered: fine */
    }
    setValue(l);
  };
  document.documentElement.lang = value;
  // the keyed fragment re-renders the whole interface in the new language
  return (
    <LangContext.Provider value={{ lang: value, setLang }}>
      <Fragment key={value}>{children}</Fragment>
    </LangContext.Provider>
  );
}

export function LangSwitch() {
  const { lang: active, setLang } = useContext(LangContext);
  return (
    <div className="lang-switch" role="group" aria-label="Lingua / Language">
      {(["it", "en"] as const).map((l) => (
        <button
          key={l}
          className={active === l ? "on" : ""}
          onClick={() => setLang(l)}
          aria-pressed={active === l}
        >
          {l.toUpperCase()}
        </button>
      ))}
    </div>
  );
}
