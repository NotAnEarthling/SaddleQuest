// Impressum, Datenschutz und Kontakt (/impressum) — PROVISORISCH.
//
// Oeffentlich erreichbar und bewusst ausserhalb der Guards: In Deutschland
// muessen Impressum und Datenschutzerklaerung von jeder Seite aus mit zwei
// Klicks erreichbar sein, auch ohne Anmeldung.
//
// WICHTIG: Hier steht absichtlich KEINE erfundene Anschrift und kein
// erfundener Name. Ein Impressum mit Platzhaltern ist unfertig; ein Impressum
// mit ausgedachten Daten waere falsch — und genau das, was ein Impressum
// verhindern soll. Was fehlt, ist als solches markiert.
//
// Ebenso ist der Datenschutz-Teil eine ehrliche Bestandsaufnahme dessen, was
// die App tatsaechlich verarbeitet, keine Rechtsberatung. Vor dem Release
// gehoert beides von jemandem geprueft, der das darf.

import { Link } from "react-router-dom";

export default function Rechtliches() {
  return (
    <section className="sq-landing">
      <div className="sq-landing-row">
        <Link to="/" className="sq-brand" style={{ padding: 0 }}>
          <span aria-hidden>🚴</span> Saddlequest
        </Link>
        <Link to="/" style={{ fontSize: 15, fontWeight: 600 }}>
          ← zurück
        </Link>
      </div>

      <div className="sq-legal">
        <div className="sq-legal-warn">
          <strong>Entwurf.</strong> Diese Seite ist ein Gerüst für den Release. Die mit
          <em> [offen] </em>
          markierten Angaben müssen vor der Veröffentlichung eingetragen und die Texte
          rechtlich geprüft werden. Bis dahin ist Saddlequest ein privates Projekt ohne
          öffentliches Angebot.
        </div>

        <h1 id="impressum">Impressum</h1>
        <p>Angaben gemäß § 5 DDG (bis 2024: § 5 TMG).</p>

        <h3>Diensteanbieter</h3>
        <dl className="profil">
          <dt>Name</dt>
          <dd>[offen]</dd>
          <dt>Anschrift</dt>
          <dd>[offen — ladungsfähige Anschrift, kein Postfach]</dd>
          <dt>E-Mail</dt>
          <dd>[offen]</dd>
          <dt>Telefon</dt>
          <dd>[offen — oder ein zweiter schneller Kontaktweg]</dd>
          <dt>USt-IdNr.</dt>
          <dd>[offen — nur falls vorhanden]</dd>
        </dl>

        <h3>Verantwortlich für den Inhalt</h3>
        <p>Nach § 18 Abs. 2 MStV: [offen — Name und Anschrift wie oben].</p>

        <h3>Streitbeilegung</h3>
        <p>
          Zur Teilnahme an einem Streitbeilegungsverfahren vor einer
          Verbraucherschlichtungsstelle: [offen — Angabe erst nötig, sobald es ein
          kostenpflichtiges Angebot gibt].
        </p>

        <h2 id="datenschutz">Datenschutz</h2>
        <p>
          Was Saddlequest heute tatsächlich verarbeitet — als Bestandsaufnahme, damit die
          spätere Erklärung nichts vergisst. Keine Rechtsberatung.
        </p>

        <h3>Konto</h3>
        <p>
          Beim Registrieren: Benutzername, E-Mail-Adresse und ein Passwort. Das Passwort wird
          nur als Hash gespeichert, nie im Klartext. Dazu die Angaben, ohne die das
          Leistungsmodell nicht rechnen kann: Gewicht, Radgewicht, Radtyp sowie Geschlecht und
          Geburtsjahr — die beiden letzten ausschließlich für die faire Einstufung
          (Age-Grading), nie für die Wattberechnung.
        </p>

        <h3>Fahrten</h3>
        <p>
          Hochgeladene GPX-, FIT- und TCX-Dateien werden ausgewertet und als verdichtete
          Zeitreihe gespeichert: Position, Zeit, Höhe, Geschwindigkeit und — falls die Datei sie
          enthält — Herzfrequenz und Leistung. GPS-Spuren sind Standortdaten und zeigen
          typischerweise, wo jemand wohnt und wann er unterwegs ist. Sie gehören zu den
          sensibelsten Daten hier.
        </p>

        <h3>Cookies</h3>
        <p>
          Ein einziges Cookie (<code>sq_session</code>) hält die Anmeldung. Es ist httponly,
          technisch notwendig und braucht darum keine Einwilligung. Kein Tracking, keine
          Analyse, keine Werbe-Cookies.
        </p>

        <h3>Dienste Dritter</h3>
        <p>
          Beim Untergrund-Abgleich fragt der Server — nicht dein Browser — OpenStreetMap über
          Overpass nach den befahrenen Wegen; die Ergebnisse werden zwischengespeichert.
          Kartenkacheln laufen ebenfalls über den eigenen Server, damit der Kachel-Anbieter
          keine IP-Adressen der Nutzer sieht. Schriften werden lokal ausgeliefert, nicht von
          Google geladen. Der Abgleich lässt sich beim Upload abschalten.
        </p>

        <h3>Deine Rechte</h3>
        <p>
          Auskunft, Berichtigung, Löschung, Einschränkung, Datenübertragbarkeit und Widerspruch
          (Art. 15–21 DSGVO). Das Löschen funktioniert schon heute selbst: unter „Profil“ →
          Konto löschen. Damit verschwinden Konto, Fahrten und Tracks unwiderruflich. Für alles
          Weitere: [offen — Kontaktadresse].
        </p>

        <h2 id="kontakt">Kontakt</h2>
        <p>[offen — E-Mail-Adresse für Rückfragen, Datenschutz und Missbrauchsmeldungen.]</p>

        <h3>Was vor dem Release noch fehlt</h3>
        <ul>
          <li>Ladungsfähige Anschrift und Name des Betreibers</li>
          <li>Erreichbare Kontaktadresse (E-Mail plus ein zweiter Weg)</li>
          <li>Rechtsgrundlagen je Verarbeitung (Art. 6 DSGVO) und Speicherfristen</li>
          <li>Auftragsverarbeiter und Hosting benennen</li>
          <li>Hinweis auf das Beschwerderecht bei der Aufsichtsbehörde samt Zuständigkeit</li>
          <li>Gesundheitsbezug prüfen: Herzfrequenz kann als Gesundheitsdatum gelten (Art. 9)</li>
          <li>Beides von jemandem gegenlesen lassen, der Rechtsberatung erbringen darf</li>
        </ul>
      </div>
    </section>
  );
}
