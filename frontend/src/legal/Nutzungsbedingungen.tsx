// Nutzungsbedingungen. Nur Deutsch (maßgebliche Fassung).
//
// Enthält die Pflichtangaben eines Hosting-Dienstes nach dem Digital Services Act
// (Art. 14: Moderationsregeln, Art. 16: Meldeverfahren, Art. 17: Begründung).
// Keine Rechtsberatung — vor dem Start von jemandem prüfen lassen, der das darf.

import { Link } from "react-router-dom";
import { PROVIDER, TERMS_DATE_DE } from "./meta";

export default function Nutzungsbedingungen() {
  const mail = <a href={`mailto:${PROVIDER.email}`}>{PROVIDER.email}</a>;
  return (
    <>
      <h1 id="nutzungsbedingungen">Nutzungsbedingungen</h1>
      <p>Stand: {TERMS_DATE_DE}</p>

      <h2>1. Anbieter und Geltung</h2>
      <p>
        Saddlequest (Website {PROVIDER.site} und Android-App) wird von {PROVIDER.name},{" "}
        {PROVIDER.street}, {PROVIDER.city} betrieben („wir“). Diese Bedingungen gelten für die
        Nutzung von Saddlequest. Mit der Registrierung erklärst du dich mit ihnen
        einverstanden. Wie wir mit deinen Daten umgehen, steht in der{" "}
        <Link to="/datenschutz">Datenschutzerklärung</Link>.
      </p>

      <h2>2. Was Saddlequest ist</h2>
      <p>
        Saddlequest ist ein kostenloses Hobbyprojekt: ein Rollenspiel rund ums Radfahren, das
        aus deinen Fahrten Werte, Fortschritt, Quests und Vorschläge berechnet. Es gibt keine
        kostenpflichtigen Inhalte. „Gold“ und andere Spielwährungen haben keinen Geldwert,
        lassen sich nicht auszahlen und begründen keinen Anspruch.
      </p>

      <h2>3. Mindestalter</h2>
      <p>
        Du musst mindestens <b>16 Jahre</b> alt sein. Wenn du jünger bist, darfst du
        Saddlequest nur mit Zustimmung deiner Eltern bzw. Erziehungsberechtigten nutzen. Mit
        der Registrierung bestätigst du, dass das auf dich zutrifft. Wir dürfen Konten löschen,
        bei denen das nicht der Fall ist.
      </p>

      <h2>4. Dein Konto</h2>
      <ul>
        <li>Pro Person ist ein Konto erlaubt. Deine Angaben sollen zutreffen.</li>
        <li>
          Halte dein Passwort geheim. Wenn du vermutest, dass jemand anderes Zugriff hat, ändere
          es und schreib uns.
        </li>
        <li>
          Du kannst dein Konto jederzeit selbst in den Einstellungen löschen. Damit endet
          dieser Nutzungsvertrag.
        </li>
      </ul>

      <h2>5. Sicherheit beim Radfahren</h2>
      <p>
        Saddlequest ist ein Spiel und ersetzt weder dein eigenes Urteil noch ärztlichen Rat.
      </p>
      <ul>
        <li>
          Beachte immer die Straßenverkehrsordnung und die Situation vor Ort. Vorgeschlagene
          Routen, Quests und entdeckbare Orte stammen zum Teil automatisch aus
          OpenStreetMap-Daten und können ungeeignet, gesperrt, privat oder gefährlich sein.
        </li>
        <li>Bediene dein Handy nicht während der Fahrt.</li>
        <li>
          Trainingsvorschläge und Leistungswerte sind Schätzungen, keine medizinische Beratung.
          Passe die Belastung deiner Gesundheit an und frag bei Zweifeln eine Ärztin oder einen
          Arzt.
        </li>
        <li>
          Gemeinsame Ausfahrten organisieren die Nutzer selbst und in eigener Verantwortung.
          Wir sind nicht Veranstalter und prüfen weder Teilnehmer noch Strecken. Triff dich
          mit Fremden möglichst an belebten Orten.
        </li>
      </ul>

      <h2>6. Deine Inhalte und Verhaltensregeln</h2>
      <p>
        Manche Inhalte sind für andere sichtbar: dein Nutzername, Titel, Beschreibung und
        Treffpunkt öffentlicher Ausfahrten sowie Namen von Orten, die du der Karte hinzufügst.
        Für diese Inhalte bist du verantwortlich. Nicht erlaubt sind insbesondere:
      </p>
      <ul>
        <li>rechtswidrige Inhalte, z. B. Beleidigung, Bedrohung, Volksverhetzung;</li>
        <li>
          Belästigung, Diskriminierung, sexuelle oder gewaltverherrlichende Inhalte,
          Werbung/Spam;
        </li>
        <li>
          Nutzernamen, die andere Personen, Saddlequest selbst oder Organisationen nachahmen
          oder beleidigend sind;
        </li>
        <li>
          personenbezogene Daten anderer ohne deren Einverständnis (z. B. Wohnadressen als
          Treffpunkt oder Ort);
        </li>
        <li>
          das Verfälschen von Fahrten (z. B. Fahrten mit Auto oder Motorrad, manipulierte
          Dateien), um Spielvorteile zu erlangen;
        </li>
        <li>
          Angriffe auf den Dienst, automatisiertes Auslesen, das Umgehen von Sperren oder
          Begrenzungen sowie eine Belastung, die den Betrieb beeinträchtigt.
        </li>
      </ul>
      <p>
        Für Inhalte, die du anderen zeigst (Ausfahrten, Orte), räumst du uns das einfache,
        unentgeltliche Recht ein, sie im Rahmen von Saddlequest zu speichern und anderen
        Nutzern anzuzeigen. Orte, die du der Karte hinzufügst, dürfen nach dem Löschen deines
        Kontos ohne Bezug zu dir weiter angezeigt werden. Deine Fahrten bleiben privat und
        gehören dir.
      </p>

      <h2 id="melden">7. Inhalte melden und Moderation</h2>
      <p>
        Wenn du einen Inhalt für rechtswidrig oder regelwidrig hältst, melde ihn bitte — direkt
        über „Melden“ an der jeweiligen Stelle in der App oder per E-Mail an {mail}. Damit wir
        die Meldung prüfen können, sollte sie enthalten: wo der Inhalt steht (z. B. Nutzername,
        Ausfahrt oder Ort), warum er rechtswidrig bzw. regelwidrig ist, und deinen Namen und
        deine E-Mail-Adresse (außer bei Meldungen zu Darstellungen sexuellen Missbrauchs von
        Kindern) sowie die Erklärung, dass deine Angaben nach bestem Wissen richtig und
        vollständig sind.
      </p>
      <p>
        Wir bestätigen den Eingang, prüfen jede Meldung zeitnah, sorgfältig und von Hand —
        automatisierte Moderation setzen wir nicht ein — und teilen dir das Ergebnis mit. Je
        nach Schwere können wir Inhalte entfernen oder unsichtbar machen, Nutzernamen ändern
        lassen, Funktionen einschränken oder Konten vorübergehend oder dauerhaft sperren bzw.
        löschen. Dabei berücksichtigen wir die Umstände und die Interessen aller Beteiligten.
        Bei schweren Straftaten, die Leib oder Leben gefährden, informieren wir die Behörden.
      </p>
      <p>
        Wenn wir gegen einen deiner Inhalte oder dein Konto vorgehen, sagen wir dir per E-Mail
        und mit Begründung, was wir getan haben und warum. Du kannst dem per E-Mail
        widersprechen; wir prüfen die Entscheidung dann noch einmal. Der Rechtsweg bleibt dir
        unbenommen. Wer wiederholt offensichtlich unbegründete Meldungen schickt, dessen
        Meldungen dürfen wir nach Vorwarnung zeitweise nicht mehr bearbeiten.
      </p>

      <h2>8. Verfügbarkeit und Änderungen</h2>
      <p>
        Saddlequest läuft auf einem privaten Server und wird in der Freizeit betrieben. Wir
        bemühen uns um einen stabilen Betrieb, können aber keine bestimmte Verfügbarkeit
        zusagen. Funktionen und Spielregeln können sich ändern; Spielwerte können sich durch
        Verbesserungen des Rechenmodells verschieben. Wir können den Dienst ganz einstellen;
        darüber informieren wir mindestens 30 Tage vorher, damit du deine Daten herunterladen
        kannst.
      </p>

      <h2>9. Haftung</h2>
      <p>
        Da Saddlequest unentgeltlich ist, haften wir nur für Vorsatz und grobe Fahrlässigkeit.
        Unberührt bleibt die Haftung für Schäden aus der Verletzung des Lebens, des Körpers
        oder der Gesundheit, nach dem Produkthaftungsgesetz und für arglistig verschwiegene
        Mängel. Bitte sichere Fahrten, die dir wichtig sind, auch selbst (z. B. die
        Originaldateien deines Fahrradcomputers).
      </p>

      <h2>10. Sperrung und Kündigung</h2>
      <p>
        Du kannst den Vertrag jederzeit beenden, indem du dein Konto löschst. Wir können ihn mit
        einer Frist von 30 Tagen beenden, und ohne Frist, wenn ein wichtiger Grund vorliegt —
        insbesondere bei schweren oder wiederholten Verstößen gegen diese Bedingungen (siehe
        Abschnitt 7).
      </p>

      <h2>11. Änderungen dieser Bedingungen</h2>
      <p>
        Wenn wir diese Bedingungen wesentlich ändern, zeigen wir dir die neue Fassung in der App
        an und bitten dich um Zustimmung. Ohne Zustimmung kannst du dein Konto weiterhin
        löschen und deine Daten herunterladen.
      </p>

      <h2>12. Schlussbestimmungen</h2>
      <p>
        Es gilt deutsches Recht. Wenn du Verbraucher mit gewöhnlichem Aufenthalt in einem
        anderen EU-Staat bist, bleibt dir der Schutz der zwingenden Vorschriften deines
        Heimatrechts erhalten. Sollte eine Bestimmung unwirksam sein, bleiben die übrigen
        wirksam.
      </p>
    </>
  );
}
