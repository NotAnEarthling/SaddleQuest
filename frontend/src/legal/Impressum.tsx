// Impressum nach § 5 DDG und § 18 Abs. 2 MStV. Nur Deutsch (maßgebliche Fassung).
// Keine Rechtsberatung — vor dem Start von jemandem prüfen lassen, der das darf.

import { Link } from "react-router-dom";
import { PROVIDER } from "./meta";

export default function Impressum() {
  return (
    <>
      <h1 id="impressum">Impressum</h1>
      <p>Angaben gemäß § 5 Digitale-Dienste-Gesetz (DDG)</p>

      <h3>Diensteanbieter</h3>
      <p>
        {PROVIDER.name}
        <br />
        {PROVIDER.street}
        <br />
        {PROVIDER.city}
        <br />
        {PROVIDER.country}
      </p>

      <h3 id="kontakt">Kontakt</h3>
      <p>
        E-Mail: <a href={`mailto:${PROVIDER.email}`}>{PROVIDER.email}</a>
      </p>
      <p>
        Diese Adresse ist auch die zentrale Kontaktstelle für Behörden und für Nutzerinnen
        und Nutzer nach Art. 11 und 12 der Verordnung (EU) 2022/2065 (Digital Services Act).
        Kommunikation ist auf Deutsch und Englisch möglich.
      </p>

      <h3>Verantwortlich für den Inhalt nach § 18 Abs. 2 MStV</h3>
      <p>
        {PROVIDER.name}, {PROVIDER.street}, {PROVIDER.city}
      </p>

      <h3>Art des Angebots</h3>
      <p>
        Saddlequest ist ein privat betriebenes, kostenloses Hobbyprojekt ohne
        Gewinnerzielungsabsicht. Es gibt keine Werbung und keine kostenpflichtigen Inhalte.
        Eine Umsatzsteuer-Identifikationsnummer besteht nicht.
      </p>

      <h3>Verbraucherstreitbeilegung</h3>
      <p>
        Wir sind nicht bereit und nicht verpflichtet, an Streitbeilegungsverfahren vor einer
        Verbraucherschlichtungsstelle teilzunehmen.
      </p>

      <h3>Inhalte von Nutzerinnen und Nutzern melden</h3>
      <p>
        Rechtswidrige Inhalte (z. B. Namen, Ausfahrt-Beschreibungen oder Orte) können direkt
        in der App über „Melden“ oder per E-Mail an{" "}
        <a href={`mailto:${PROVIDER.email}`}>{PROVIDER.email}</a> gemeldet werden. Details
        stehen in den <Link to="/nutzungsbedingungen">Nutzungsbedingungen</Link>.
      </p>

      <h3>Haftung für Links</h3>
      <p>
        Für Inhalte externer Seiten, auf die wir verlinken, sind deren Betreiber
        verantwortlich. Bei Bekanntwerden von Rechtsverletzungen entfernen wir solche Links
        umgehend.
      </p>

      <p style={{ marginTop: 24 }}>
        <Link to="/datenschutz">→ Datenschutzerklärung</Link>
        <br />
        <Link to="/nutzungsbedingungen">→ Nutzungsbedingungen</Link>
      </p>
    </>
  );
}
