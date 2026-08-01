// Sprach-Umschalter — eine Reihe Chips, einer je verfügbarer Sprache.
// Die Wahl wird im i18n-Provider gespeichert (localStorage) und wirkt sofort.

import { LANGS, useI18n } from "../i18n";

export default function LanguageSwitcher() {
  const { lang, setLang } = useI18n();
  return (
    <div className="sq-langs">
      {LANGS.map((l) => (
        <button
          key={l.code}
          type="button"
          className={`sq-lang${l.code === lang ? " on" : ""}`}
          aria-pressed={l.code === lang}
          onClick={() => setLang(l.code)}
        >
          <span aria-hidden>{l.flag}</span> {l.label}
        </button>
      ))}
    </div>
  );
}
