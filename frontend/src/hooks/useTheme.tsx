// Hell/Dunkel als EINE globale Entscheidung, nicht pro Screen.
//
// Die Design-Entwuerfe schalten ueber die Klasse `.sq-dark`: alle Farben stehen
// als CSS-Variablen in styles.css, `.sq-dark` ueberschreibt sie. Darum setzt
// dieser Hook nur diese eine Klasse am <html> — er kennt keine einzige Farbe.
//
// Persistenz in localStorage, damit die Wahl den Reload ueberlebt. Ohne
// gespeicherte Wahl entscheidet die Systemeinstellung des Nutzers.

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

export type Theme = "light" | "dark";

const STORAGE_KEY = "saddlequest.theme";
const DARK_CLASS = "sq-dark";

// Hell/Dunkel-Umschaltung vorerst deaktiviert: Das Hell-Design ist noch nicht
// fertig (u. a. ignoriert die Neon-Karte es). Solange dieses Flag false ist,
// bleibt die App fest dunkel — egal was gespeichert oder als Systemeinstellung
// gewählt ist —, und der Umschalter ist aus den Einstellungen ausgeblendet.
// Auf true setzen (und die Karte in Einstellungen.tsx wieder einhängen), sobald
// das Hell-Design steht.
const THEME_SWITCH_ENABLED = false;

interface ThemeApi {
  theme: Theme;
  setTheme: (theme: Theme) => void;
  toggle: () => void;
}

const ThemeContext = createContext<ThemeApi | null>(null);

function readStoredTheme(): Theme {
  if (!THEME_SWITCH_ENABLED) return "dark"; // fest dunkel, solange deaktiviert
  try {
    const stored = window.localStorage.getItem(STORAGE_KEY);
    if (stored === "light" || stored === "dark") return stored;
  } catch {
    // Privater Modus o. ae. — dann eben die Systemeinstellung.
  }
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setTheme] = useState<Theme>(readStoredTheme);

  useEffect(() => {
    document.documentElement.classList.toggle(DARK_CLASS, theme === "dark");
    try {
      window.localStorage.setItem(STORAGE_KEY, theme);
    } catch {
      // Nicht speichern zu koennen darf die App nicht anhalten.
    }
  }, [theme]);

  const toggle = useCallback(() => {
    setTheme((current) => (current === "dark" ? "light" : "dark"));
  }, []);

  const value = useMemo<ThemeApi>(() => ({ theme, setTheme, toggle }), [theme, toggle]);

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useTheme(): ThemeApi {
  const context = useContext(ThemeContext);
  if (!context) throw new Error("useTheme() braucht einen ThemeProvider darueber.");
  return context;
}
