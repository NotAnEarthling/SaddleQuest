// Rechtstexte: Impressum (/impressum), Datenschutzerklärung (/datenschutz) und
// Nutzungsbedingungen (/nutzungsbedingungen).
//
// Öffentlich erreichbar und bewusst außerhalb der Guards: In Deutschland müssen
// Impressum und Datenschutzerklärung von jeder Seite aus leicht erreichbar sein,
// auch ohne Anmeldung.
//
// Die Texte selbst liegen in src/legal/ und sind NUR auf Deutsch — die deutsche
// Fassung ist die rechtlich maßgebliche. In anderen Sprachen steht oben ein
// kurzer übersetzter Hinweis darauf (legal.germanOnly). Stammdaten (Name,
// Anschrift, Kontakt, Fassung) kommen aus src/legal/meta.ts.

import { useEffect, type ReactNode } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import { useI18n, useT } from "../i18n";
import Datenschutz from "../legal/Datenschutz";
import Impressum from "../legal/Impressum";
import Nutzungsbedingungen from "../legal/Nutzungsbedingungen";

export type LegalKind = "imprint" | "privacy" | "terms";

export default function Rechtliches({ kind = "imprint" }: { kind?: LegalKind }) {
  const t = useT();
  const { lang } = useI18n();
  const { hash } = useLocation();
  const navigate = useNavigate();

  // Alte Links (/impressum#datenschutz, z. B. aus Mails oder Lesezeichen) auf die
  // neue eigene Seite umbiegen.
  useEffect(() => {
    if (kind === "imprint" && hash === "#datenschutz") navigate("/datenschutz", { replace: true });
  }, [kind, hash, navigate]);

  useEffect(() => {
    if (hash) document.getElementById(hash.slice(1))?.scrollIntoView();
    else window.scrollTo(0, 0);
  }, [kind, hash]);

  let body: ReactNode;
  if (kind === "privacy") body = <Datenschutz />;
  else if (kind === "terms") body = <Nutzungsbedingungen />;
  else body = <Impressum />;

  return (
    <section className="sq-landing">
      <div className="sq-landing-row">
        <Link to="/" className="sq-brand" style={{ padding: 0 }}>
          <span aria-hidden>🚴</span> Saddlequest
        </Link>
        <Link to="/" style={{ fontSize: 15, fontWeight: 600 }}>
          {t("legal.back")}
        </Link>
      </div>

      <nav className="sq-legal-tabs" aria-label={t("legal.tabsLabel")}>
        <NavLink to="/impressum">{t("legal.tabImprint")}</NavLink>
        <NavLink to="/datenschutz">{t("legal.tabPrivacy")}</NavLink>
        <NavLink to="/nutzungsbedingungen">{t("legal.tabTerms")}</NavLink>
      </nav>

      <div className="sq-legal" lang="de">
        {lang !== "de" && (
          <p className="sq-legal-note" lang={lang}>
            {t("legal.germanOnly")}
          </p>
        )}
        {body}
      </div>
    </section>
  );
}
