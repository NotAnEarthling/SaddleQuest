// Die drei Pflicht-Häkchen für Registrierung und Zustimmungs-Fenster:
//   1. Nutzungsbedingungen akzeptiert + Datenschutzerklärung gelesen
//   2. ausdrückliche Einwilligung in Gesundheitsdaten (Art. 9 Abs. 2 lit. a DSGVO)
//   3. mindestens 16 Jahre ODER Zustimmung der Eltern (Art. 8 DSGVO / ToS §3)
// Die Checkboxen sind `required` — der Browser lässt das Formular ohne sie nicht
// abschicken. Der Server speichert die Zustimmung nur, wenn alle drei kommen.

import { Link } from "react-router-dom";
import { useT } from "../i18n";

//: Ab diesem rechnerischen Alter (Jahr − Geburtsjahr) zeigen wir den Eltern-Hinweis
//: deutlicher. Nur ein Hinweis — das Häkchen selbst gilt für alle.
const MIN_AGE = 16;

export default function ConsentChecks({ birthYear }: { birthYear?: number | null }) {
  const t = useT();
  const age = birthYear ? new Date().getFullYear() - birthYear : null;
  const maybeMinor = age !== null && age <= MIN_AGE;
  return (
    <div className="sq-consent">
      <label className="sq-checkline">
        <input type="checkbox" name="accept_terms" required />
        <span>{t("consent.terms")}</span>
      </label>
      <label className="sq-checkline">
        <input type="checkbox" name="health_consent" required />
        <span>{t("consent.health")}</span>
      </label>
      <label className="sq-checkline">
        <input type="checkbox" name="age_confirmed" required />
        <span>{t("consent.age")}</span>
      </label>
      {maybeMinor && <p className="sq-consent-hint">{t("consent.minorHint")}</p>}
      <p className="sq-consent-links">
        <Link to="/nutzungsbedingungen" target="_blank">
          {t("legal.tabTerms")}
        </Link>
        {" · "}
        <Link to="/datenschutz" target="_blank">
          {t("legal.tabPrivacy")}
        </Link>
      </p>
    </div>
  );
}

/** Liest die drei Häkchen aus einem Formular. */
export function consentFromForm(data: FormData) {
  return {
    accept_terms: data.get("accept_terms") === "on",
    health_consent: data.get("health_consent") === "on",
    age_confirmed: data.get("age_confirmed") === "on",
  };
}
