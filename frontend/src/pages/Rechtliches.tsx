// Impressum, Datenschutz und Kontakt (/impressum) — WEITGEHEND VOLLSTAENDIG,
// Anschrift noch offen.
//
// Oeffentlich erreichbar und bewusst ausserhalb der Guards: In Deutschland
// muessen Impressum und Datenschutzerklaerung von jeder Seite aus mit zwei
// Klicks erreichbar sein, auch ohne Anmeldung.
//
// Name (Nils Engel) und Kontakt-Mail (contact@saddlequest.de) stehen bewusst
// mit echten Daten — kein Platzhalter. NUR die Anschrift fehlt noch (TBA):
// die Privatadresse soll nicht oeffentlich stehen (Nutzerentscheidung
// 07.10.2026), eine ladungsfaehige Alternative (virtuelle Geschaeftsadresse)
// ist in Arbeit. Sobald die steht, ersetzt sie `legal.openAddress`.
//
// Ebenso ist der Datenschutz-Teil eine ehrliche Bestandsaufnahme dessen, was
// die App tatsaechlich verarbeitet, keine Rechtsberatung. Vor dem Release
// gehoert beides von jemandem geprueft, der das darf.

import { Link } from "react-router-dom";
import { useT } from "../i18n";

export default function Rechtliches() {
  const t = useT();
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

      <div className="sq-legal">
        <h1 id="impressum">{t("legal.imprintTitle")}</h1>
        <p>{t("legal.imprintBasis")}</p>

        <h3>{t("legal.providerTitle")}</h3>
        <dl className="profil">
          <dt>{t("legal.name")}</dt>
          <dd>{t("legal.openName")}</dd>
          <dt>{t("legal.address")}</dt>
          <dd>{t("legal.openAddress")}</dd>
          <dt>{t("legal.email")}</dt>
          <dd>{t("legal.openEmail")}</dd>
          <dt>{t("legal.vat")}</dt>
          <dd>{t("legal.openVat")}</dd>
        </dl>

        <h3>{t("legal.responsibleTitle")}</h3>
        <p>{t("legal.responsibleText")}</p>

        <h3>{t("legal.disputeTitle")}</h3>
        <p>{t("legal.disputeText")}</p>

        <h2 id="datenschutz">{t("legal.privacyTitle")}</h2>
        <p>{t("legal.privacyIntro")}</p>

        <h3>{t("legal.accountTitle")}</h3>
        <p>{t("legal.accountText")}</p>

        <h3>{t("legal.ridesTitle")}</h3>
        <p>{t("legal.ridesText")}</p>

        <h3>{t("legal.cookiesTitle")}</h3>
        <p>
          {t("legal.cookiesTextA")}
          <code>sq_session</code>
          {t("legal.cookiesTextB")}
        </p>

        <h3>{t("legal.thirdTitle")}</h3>
        <p>{t("legal.thirdText")}</p>

        <h3>{t("legal.rightsTitle")}</h3>
        <p>{t("legal.rightsText")}</p>

        <h2 id="kontakt">{t("legal.contactTitle")}</h2>
        <p>{t("legal.contactText")}</p>
      </div>
    </section>
  );
}
