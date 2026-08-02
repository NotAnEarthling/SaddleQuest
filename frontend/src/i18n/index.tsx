// Leichtgewichtiges i18n ohne Fremd-Bibliothek (§17: wenige Abhängigkeiten).
//
// Warum selbstgebaut statt react-i18next: Der Bedarf ist überschaubar (String-
// Nachschlag + Interpolation), eine eigene ~50-Zeilen-Lösung spart eine
// Abhängigkeit samt Bundle-Gewicht und läuft ohne Netz beim Build. Die
// Architektur bleibt „Frontend übersetzt alles": das Backend liefert Schlüssel
// und Zahlen, hier wird daraus Text — an EINER Stelle je Sprache.
//
// Neue Sprache hinzufügen = eine Datei unter locales/ anlegen und in DICTS +
// LANGS eintragen. Fehlt ein Schlüssel, fällt t() auf Englisch, dann Deutsch
// zurück — nie ein leerer Text.

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { de } from "./locales/de";
import { en } from "./locales/en";
import { es } from "./locales/es";
import { fr } from "./locales/fr";
import { ru } from "./locales/ru";
import { tr } from "./locales/tr";
import { uk } from "./locales/uk";

export type Dict = Record<string, unknown>;

//: Alle Sprachen mit gefüllter Übersetzungsdatei. Weitere folgen hier.
const DICTS: Record<string, Dict> = { de, en, es, fr, uk, ru, tr };

export interface LangMeta {
  code: string;
  label: string; // Eigenbezeichnung (in der jeweiligen Sprache)
  flag: string;
}

//: Reihenfolge = Anzeige im Umschalter. Nur Sprachen mit vorhandener Datei.
export const LANGS: LangMeta[] = [
  { code: "de", label: "Deutsch", flag: "🇩🇪" },
  { code: "en", label: "English", flag: "🇬🇧" },
  { code: "es", label: "Español", flag: "🇪🇸" },
  { code: "fr", label: "Français", flag: "🇫🇷" },
  { code: "uk", label: "Українська", flag: "🇺🇦" },
  { code: "ru", label: "Русский", flag: "🇷🇺" },
  { code: "tr", label: "Türkçe", flag: "🇹🇷" },
];

const STORAGE_KEY = "sq_lang";
const FALLBACK = "en";

//: BCP-47-Tag je Sprachcode — für Intl/Datum-Formatierung.
const LOCALE_TAGS: Record<string, string> = {
  de: "de-DE",
  en: "en-GB",
  es: "es-ES",
  fr: "fr-FR",
  uk: "uk-UA",
  ru: "ru-RU",
  tr: "tr-TR",
};

/** BCP-47-Tag zum Sprachcode (für toLocaleDateString & Co.). */
export function localeTag(lang: string): string {
  return LOCALE_TAGS[lang] ?? "en-GB";
}

function detectLang(): string {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved && DICTS[saved]) return saved;
  } catch {
    // localStorage gesperrt — dann eben Browsersprache.
  }
  const nav = (navigator.languages ?? [navigator.language]).map((l) => l.slice(0, 2).toLowerCase());
  for (const code of nav) {
    if (DICTS[code]) return code;
  }
  return FALLBACK;
}

/** Pfad-Nachschlag „a.b.c" in einem verschachtelten Wörterbuch. */
function lookup(dict: Dict, key: string): string | undefined {
  let cur: unknown = dict;
  for (const part of key.split(".")) {
    if (cur && typeof cur === "object" && part in (cur as Dict)) {
      cur = (cur as Dict)[part];
    } else {
      return undefined;
    }
  }
  return typeof cur === "string" ? cur : undefined;
}

function interpolate(text: string, params?: Record<string, string | number>): string {
  if (!params) return text;
  return text.replace(/\{\{(\w+)\}\}/g, (_, name: string) =>
    name in params ? String(params[name]) : `{{${name}}}`,
  );
}

/**
 * Übersetzung AUSSERHALB von React (z. B. in api.ts, wo kein Hook läuft): liest
 * die aktive Sprache aus dem Speicher (von setLang synchron gehalten) und macht
 * denselben Nachschlag wie `t` — Sprache → EN → DE. Gibt es den Schlüssel
 * nirgends, kommt `fallback` (falls gesetzt) oder der Schlüssel selbst zurück.
 */
export function translateStandalone(
  key: string,
  params?: Record<string, string | number>,
  fallback?: string,
): string {
  const lang = detectLang();
  const text =
    lookup(DICTS[lang] ?? {}, key) ?? lookup(DICTS[FALLBACK], key) ?? lookup(de, key);
  if (text === undefined) return fallback ?? key;
  return interpolate(text, params);
}

export type TFunc = (key: string, params?: Record<string, string | number>) => string;

interface I18nValue {
  lang: string;
  setLang: (code: string) => void;
  t: TFunc;
}

const I18nContext = createContext<I18nValue | null>(null);

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<string>(detectLang);

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  const setLang = useCallback((code: string) => {
    if (!DICTS[code]) return;
    setLangState(code);
    try {
      localStorage.setItem(STORAGE_KEY, code);
    } catch {
      // nicht speicherbar — gilt dann nur für diese Sitzung.
    }
  }, []);

  const t = useCallback<TFunc>(
    (key, params) => {
      const text =
        lookup(DICTS[lang] ?? {}, key) ??
        lookup(DICTS[FALLBACK], key) ??
        lookup(de, key) ??
        key; // letzter Ausweg: der Schlüssel selbst (fällt beim Testen auf)
      return interpolate(text, params);
    },
    [lang],
  );

  const value = useMemo(() => ({ lang, setLang, t }), [lang, setLang, t]);
  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n(): I18nValue {
  const ctx = useContext(I18nContext);
  if (!ctx) throw new Error("useI18n muss innerhalb von <I18nProvider> genutzt werden");
  return ctx;
}

/** Kurzform, wenn nur die t-Funktion gebraucht wird. */
export function useT(): TFunc {
  return useI18n().t;
}
