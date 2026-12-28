// Datenschutzerklärung (Art. 13/14 DSGVO). Nur Deutsch (maßgebliche Fassung).
//
// Grundlage ist eine Bestandsaufnahme des tatsächlichen Codes (Stand der Fassung,
// siehe meta.ts): welche Daten die App speichert und welche externen Dienste
// angesprochen werden. Wer einen neuen Dienst einbaut oder neue Daten erhebt,
// muss diesen Text mitziehen — sonst stimmt er nicht mehr.
// Keine Rechtsberatung — vor dem Start von jemandem prüfen lassen, der das darf.

import { Link } from "react-router-dom";
import { PROVIDER, TERMS_DATE_DE } from "./meta";

export default function Datenschutz() {
  const mail = <a href={`mailto:${PROVIDER.email}`}>{PROVIDER.email}</a>;
  return (
    <>
      <h1 id="datenschutz">Datenschutzerklärung</h1>
      <p>Stand: {TERMS_DATE_DE}</p>

      <h2>1. Kurz gesagt</h2>
      <ul>
        <li>
          Saddlequest ist ein privates, kostenloses Hobbyprojekt. Es gibt <b>kein Tracking,
          keine Analyse-Tools, keine Werbung</b>, und wir verkaufen keine Daten.
        </li>
        <li>
          Deine Fahrten und GPS-Spuren sieht <b>nur du</b>. Freunde sehen nur die Werte,
          die du unter „Freunde“ → „Was sehen meine Freunde?“ freigibst.
        </li>
        <li>
          Du kannst <b>alle deine Daten selbst herunterladen</b> und dein{" "}
          <b>Konto selbst löschen</b> (Einstellungen).
        </li>
        <li>
          Externe Dienste, die Kartendaten, Wetter oder Höhen liefern, fragt unser{" "}
          <b>Server</b> an — nicht dein Gerät. Sie sehen deine IP-Adresse dadurch nicht.
        </li>
      </ul>

      <h2>2. Verantwortlicher</h2>
      <p>
        {PROVIDER.name}
        <br />
        {PROVIDER.street}, {PROVIDER.city}, {PROVIDER.country}
        <br />
        E-Mail: {mail}
      </p>
      <p>
        Ein Datenschutzbeauftragter ist nicht bestellt, weil die gesetzlichen Voraussetzungen
        dafür nicht vorliegen. Bei allen Fragen zum Datenschutz wende dich an die Adresse oben.
      </p>

      <h2>3. Aufruf der Website und der App</h2>
      <h3>3.1 Cloudflare (Verbindung und Schutz)</h3>
      <p>
        Die Website und die App sind über das Netzwerk von Cloudflare erreichbar (Cloudflare,
        Inc., 101 Townsend St., San Francisco, CA 94107, USA). Cloudflare stellt die
        verschlüsselte HTTPS-Verbindung her, leitet die Anfragen über einen gesicherten Tunnel
        an unseren Server weiter und schützt ihn vor Angriffen. Dabei verarbeitet Cloudflare
        zwangsläufig deine IP-Adresse, Datum und Uhrzeit, die aufgerufene Adresse, technische
        Angaben zu Browser und Gerät sowie die übertragenen Inhalte.
      </p>
      <p>
        Rechtsgrundlage ist unser berechtigtes Interesse an einem sicheren und erreichbaren
        Angebot, ohne dass wir zu Hause einen Netzwerk-Port öffnen müssen (Art. 6 Abs. 1
        lit. f DSGVO). Cloudflare handelt als Auftragsverarbeiter (Art. 28 DSGVO). Cloudflare
        ist nach dem EU-US Data Privacy Framework zertifiziert; damit besteht für die
        Übermittlung in die USA ein Angemessenheitsbeschluss (Art. 45 DSGVO). Zusätzlich
        gelten die EU-Standardvertragsklauseln.
      </p>
      <p>
        Cloudflare kann zur Abwehr automatisierter Angriffe technisch notwendige, kurzlebige
        Cookies setzen (z. B. <code>__cf_bm</code>); sie dienen nur der Sicherheit, nicht dem
        Tracking. Mehr dazu:{" "}
        <a href="https://www.cloudflare.com/privacypolicy/" target="_blank" rel="noreferrer">
          cloudflare.com/privacypolicy
        </a>
        .
      </p>

      <h3>3.2 Unser Server und Server-Protokolle</h3>
      <p>
        Saddlequest läuft auf einem eigenen Server des Anbieters in Deutschland. Es gibt keinen
        externen Hosting-Anbieter. Beim Aufruf protokolliert der Server technisch bedingt
        Zeitpunkt, aufgerufene Adresse, Statuscode und Browser-Kennung (User-Agent), um Fehler
        und Missbrauch erkennen zu können. Deine IP-Adresse wird nur kurzzeitig im
        Arbeitsspeicher verarbeitet, um Anmelde- und Registrierungsversuche zu begrenzen
        (Schutz vor dem Durchprobieren von Passwörtern), und nicht in den Protokolldateien
        gespeichert. Die Protokolle sind in ihrer Größe begrenzt; ältere Einträge werden
        automatisch überschrieben. Rechtsgrundlage: Art. 6 Abs. 1 lit. f DSGVO (Sicherheit und
        Betrieb des Angebots).
      </p>

      <h2>4. Dein Konto</h2>
      <p>
        Für die Registrierung brauchen wir <b>Nutzername, E-Mail-Adresse und Passwort</b>. Das
        Passwort wird nur als sicherer Hash gespeichert, nie im Klartext. Dazu kommen die
        Angaben, ohne die das Leistungsmodell nicht rechnen kann: <b>Körpergewicht,
        Radgewicht, Radtyp, Geschlecht und Geburtsjahr</b>. Geschlecht und Geburtsjahr dienen
        ausschließlich der fairen Einstufung (Altersausgleich), nie der Wattberechnung.
        Freiwillig kannst du ein Trainingsziel, ein Saisonziel (Name, Datum, Art), deine
        verfügbaren Wochentage, ein Zeitbudget pro Woche, das Aussehen deiner Spielfigur und
        weitere Räder angeben. In der <b>Werkstatt</b> kannst du
        außerdem Wartungen deiner Räder eintragen (Bauteil, Datum, Ergebnis, optional eine
        Notiz). Den Verschleiß berechnen wir aus deinen ohnehin gespeicherten Fahrten. Diese
        Angaben sind nur für dich sichtbar und werden mit dem Konto gelöscht. Die iOS- und die
        Android-App fragen ab und zu ab, ob etwas fällig ist, und zeigen dann eine Mitteilung
        auf dem Handy. Die Mitteilung entsteht auf dem Gerät selbst; es ist kein Push-Dienst
        (etwa von Apple oder Google) beteiligt. Abschalten kannst du das in der Werkstatt.
      </p>
      <p>
        Dein <b>Nutzername</b> ist zugleich dein Anzeigename und für Freunde sowie für andere
        Nutzer bei öffentlichen Ausfahrten sichtbar. Wähle darum keinen Nutzernamen, der deinen
        vollen bürgerlichen Namen verrät, wenn du das nicht möchtest.
      </p>
      <p>
        Zum Bestätigen der E-Mail-Adresse, zum Zurücksetzen des Passworts und zum Zusenden des
        Nutzernamens schicken wir dir E-Mails (siehe Abschnitt 9). Ein Konto, dessen
        E-Mail-Adresse nicht innerhalb von 7 Tagen bestätigt wird, löschen wir automatisch.
      </p>
      <p>
        Rechtsgrundlage ist die Erfüllung des Nutzungsvertrags (Art. 6 Abs. 1 lit. b DSGVO).
        Ohne diese Angaben können wir dir kein Konto anbieten.
      </p>

      <h2>5. Gesundheitsdaten (Art. 9 DSGVO)</h2>
      <p>
        Einige Daten können Rückschlüsse auf deine Gesundheit zulassen und sind deshalb
        besonders geschützt: dein <b>Körpergewicht</b> und — falls deine hochgeladenen Dateien
        sie enthalten — <b>Herzfrequenz</b> und <b>Leistungswerte</b> sowie daraus berechnete
        Kennzahlen (z. B. Fitness, Belastung, Ermüdung). Wir verarbeiten diese Daten nur mit
        deiner <b>ausdrücklichen Einwilligung</b> (Art. 9 Abs. 2 lit. a i. V. m. Art. 6 Abs. 1
        lit. a DSGVO), die du bei der Registrierung bzw. beim ersten Anmelden nach Einführung
        dieser Erklärung erteilst — und nur, um dir deine Auswertungen und den Spielfortschritt
        zu berechnen.
      </p>
      <p>
        Du kannst die Einwilligung jederzeit mit Wirkung für die Zukunft widerrufen, z. B. per
        E-Mail an {mail}. Weil die App ohne diese Daten nicht funktioniert, bedeutet ein
        Widerruf praktisch, dass wir dein Konto samt dieser Daten löschen (das kannst du auch
        selbst in den Einstellungen tun). Einzelne Fahrten mit Herzfrequenz kannst du
        alternativ einfach nicht hochladen bzw. vorher aus der Datei entfernen. Die
        Rechtmäßigkeit der bis zum Widerruf erfolgten Verarbeitung bleibt unberührt.
      </p>

      <h2>6. Fahrten, GPS-Spuren und Standort</h2>
      <p>
        Hochgeladene oder in der App aufgezeichnete Fahrten (GPX, FIT, TCX) werden ausgewertet
        und als verdichtete Zeitreihe gespeichert: Position, Zeit, Höhe, Geschwindigkeit und —
        falls vorhanden — Herzfrequenz und Leistung. Daraus berechnen wir
        Leistungswerte, Untergrund-Anteile, erkundete Gebiete und Spielwerte. <b>GPS-Spuren
        sind Standortdaten</b> und zeigen typischerweise, wo jemand wohnt und wann er unterwegs
        ist. Deine Spuren sind nur für dich sichtbar und werden an niemanden weitergegeben.
        Rechtsgrundlage: Art. 6 Abs. 1 lit. b DSGVO (für Gesundheitswerte siehe Abschnitt 5).
      </p>
      <p>
        <b>Standort deines Geräts:</b> Nur wenn du es auslöst (z. B. „Mein Standort“, „Ich bin
        hier — entdecken“, Navigation oder Aufzeichnung) und es in Browser bzw. App erlaubst,
        fragt Saddlequest deinen aktuellen Standort ab. Er dient dazu, die Karte zu zentrieren,
        Orte in der Nähe und Ausfahrten in deiner Region zu zeigen, Routen zu berechnen und
        beim Entdecken eines Ortes zu prüfen, ob du wirklich dort bist. Beim Entdecken
        speichern wir die gemeldete Position und Genauigkeit zusammen mit der Entdeckung. Die
        zuletzt bekannte Position merkt sich dein Gerät lokal (siehe Abschnitt 11). Die
        Android-App kann eine laufende Aufzeichnung auch bei gesperrtem Bildschirm fortsetzen;
        das geschieht nur, solange du aktiv aufzeichnest, und ist an einer Benachrichtigung
        erkennbar. Die Standortfreigabe kannst du jederzeit in den Einstellungen deines Geräts
        bzw. Browsers entziehen.
      </p>
      <p>
        <b>Automatische Fahrterkennung (iOS-App, nur wenn du sie einschaltest):</b> Die
        iOS-App kann Radfahrten von selbst erkennen. Dafür nutzt sie den Bewegungssensor deines
        iPhones („Bewegung &amp; Fitness“) und, mit der Freigabe „Standort: Immer“, die
        Standortbestimmung auch im Hintergrund. Erkennt das iPhone, dass du Rad fährst, zeichnet
        die App die Strecke auf (erkennbar an der Standort-Anzeige oben am Bildschirm). Damit
        der Beginn einer Fahrt nicht verloren geht, fragt die App im Hintergrund außerdem
        laufend einen groben Standort ab (Funkzelle/WLAN); dieser wird nicht gespeichert und
        verlässt dein Gerät nicht. Hast du der App den Lesezugriff auf Apple Health erlaubt,
        übernimmt sie für den Zeitraum der Fahrt Herzfrequenz und Leistung (z. B. von einer
        Apple Watch) und lädt sie mit der Fahrt hoch; für diese Gesundheitsdaten gilt
        Abschnitt 5. Diese
        Daten bleiben zunächst auf deinem Gerät. Erst wenn du die Frage „Fahrt speichern?“
        bestätigst, wird die Fahrt wie ein normaler Upload an uns übertragen (siehe oben).
        Verwirfst du sie oder antwortest sieben Tage nicht, löscht die App sie. Daten des
        Bewegungssensors übertragen wir nie. Ausschalten kannst du die Erkennung, indem du in den
        iPhone-Einstellungen bei SaddleQuest den Standort auf „Beim Verwenden“ oder „Nie“
        stellst. Rechtsgrundlage: Art. 6 Abs. 1 lit. a DSGVO (Einwilligung).
      </p>
      <p>
        <b>Automatische Fahrterkennung (Android-App, nur wenn du sie einschaltest):</b> Die
        Android-App kann Radfahrten ebenfalls von selbst erkennen. Dafür nutzt sie die
        Aktivitätserkennung deines Geräts (Berechtigung „Körperliche Aktivitäten“, bereitgestellt
        von den Google-Play-Diensten auf deinem Gerät) und, mit der Freigabe „Standort: Immer
        zulassen“, die Standortbestimmung auch im Hintergrund. Meldet dein Gerät, dass du Rad
        fährst, zeichnet die App die Strecke per GPS auf; solange das läuft, siehst du die
        Benachrichtigung „Fahrt wird aufgezeichnet“. Hast du der App in Health Connect den
        Lesezugriff auf Herzfrequenz und Leistung erlaubt, übernimmt sie für den Zeitraum der
        Fahrt diese Werte (z. B. von einer Sportuhr) und lädt sie mit der Fahrt hoch; für diese
        Gesundheitsdaten gilt Abschnitt 5. Den Zugriff kannst du in Health Connect jederzeit
        entziehen. Die Aufzeichnung bleibt zunächst auf deinem
        Gerät. Erst wenn du die Frage „Fahrt speichern?“ bestätigst, wird die Fahrt wie ein
        normaler Upload an uns übertragen (siehe oben). Verwirfst du sie oder antwortest sieben
        Tage nicht, löscht die App sie. Daten der Aktivitätserkennung übertragen wir nie. Für die
        Aktivitätserkennung und die Ortung selbst gelten die Einstellungen und Bedingungen deines
        Geräts bzw. von Google, auf die wir keinen Einfluss haben. Ausschalten kannst du die
        Erkennung in den Android-Einstellungen bei SaddleQuest, indem du „Körperliche
        Aktivitäten“ entziehst oder den Standort nicht mehr „Immer“ erlaubst. Rechtsgrundlage:
        Art. 6 Abs. 1 lit. a DSGVO (Einwilligung).
      </p>

      <h2>7. Fotos</h2>
      <p>
        Wenn du beim Entdecken eines Ortes ein Foto aufnimmst, speichern wir es auf unserem
        Server als deine „Trophäe“. Nur du kannst es abrufen. Fotos können je nach Gerät
        Metadaten wie Aufnahmeort und -zeit enthalten. Beim Löschen deines Kontos werden auch
        die Fotos gelöscht. Rechtsgrundlage: Art. 6 Abs. 1 lit. b DSGVO.
      </p>

      <h2>8. Soziale Funktionen und Inhalte, die andere sehen</h2>
      <ul>
        <li>
          <b>Freunde:</b> Über deinen Freundescode können andere dir eine Anfrage schicken.
          Bestätigte Freunde sehen deinen Nutzernamen und nur die Statistiken,
          die du unter „Freunde“ → „Was sehen meine Freunde?“ freigibst. Voreingestellt sind Level, Wochen-Aktivität,
          Erkundung und Abzeichen; Leistungswerte (FTP, W/kg) bleiben aus, bis du sie selbst
          freigibst. Deine einzelnen Fahrten und Spuren sehen sie nie.
        </li>
        <li>
          <b>Geplante Ausfahrten:</b> Eine <i>öffentliche</i> Ausfahrt (Titel, Beschreibung,
          Treffpunkt, Startzeit, Distanz und dein Nutzername als Organisator) ist für andere
          Nutzer in der Umgebung des Treffpunkts sichtbar, eine <i>private</i> nur für die
          Eingeladenen. Wer eine Ausfahrt sehen kann, sieht auch die Nutzernamen der
          Teilnehmer — wenn du einer öffentlichen Ausfahrt zusagst, ist dein Nutzername also für
          andere Nutzer in der Region sichtbar.
        </li>
        <li>
          <b>Selbst angelegte Orte:</b> Orte, die du der Karte hinzufügst (Name, Kategorie,
          Position), sind für alle Nutzer sichtbar. Sie bleiben auch nach dem Löschen deines
          Kontos bestehen, aber <b>ohne Bezug zu dir</b>.
        </li>
        <li>
          <b>Home-Bildschirm-Widget (nur wenn du es einschaltest):</b> Unter „Einstellungen“ →
          „Home-Bildschirm-Widget“ kannst du einen Feed einschalten, den ein Widget auf deinem
          Handy ohne Anmeldung lesen kann. Er ist unter deinem Nutzernamen <b>für jeden
          abrufbar</b>, der ihn kennt, und enthält nur deinen Nutzernamen, dein Level, deine
          aktuellen Quests und ein Bild deiner Figur, das deine App dafür erzeugt und hochlädt.
          Orte, Leistungswerte und Gesundheitsdaten enthält er nicht. Ausschalten beendet den Feed.
        </li>
        <li>
          <b>Bild deiner Figur für die App-Widgets:</b> Damit die Home-Bildschirm-Widgets der
          SaddleQuest-App deine Figur zeigen können, erzeugt die App ein Bild deiner Figur und
          speichert es in deinem Konto. Nur du kannst es angemeldet abrufen (öffentlich nur bei
          eingeschaltetem Widget-Feed, s. o.). Es wird mit deinem Konto gelöscht.
        </li>
      </ul>
      <p>Rechtsgrundlage: Art. 6 Abs. 1 lit. b DSGVO.</p>

      <h2>9. E-Mail-Versand (Resend)</h2>
      <p>
        Unsere automatischen E-Mails (Bestätigung der Adresse, Passwort zurücksetzen,
        Nutzername vergessen) verschicken wir über den Dienst Resend (Plus Five Five, Inc.,
        USA). Dafür erhält Resend deine E-Mail-Adresse, den Inhalt der Mail (inkl. deines
        Nutzernamens bzw. eines Einmal-Links) sowie technische Zustell-Informationen. Resend
        speichert diese Daten (z. B. Versandprotokolle) in den USA. Resend handelt als
        Auftragsverarbeiter (Art. 28 DSGVO) und ist nach dem EU-US Data Privacy Framework
        zertifiziert; damit besteht für die Übermittlung ein Angemessenheitsbeschluss (Art. 45
        DSGVO).
        Rechtsgrundlage: Art. 6 Abs. 1 lit. b DSGVO. Newsletter oder Werbe-Mails verschicken
        wir nicht.
      </p>

      <h2>10. Dienste, die unser Server anfragt</h2>
      <p>
        Für einige Funktionen holt <b>unser Server</b> Daten bei externen Diensten. Dein Gerät
        hat dabei keinen Kontakt zu diesen Diensten; sie sehen nur die Anfrage unseres Servers,
        nicht deine IP-Adresse, deinen Namen oder dein Konto. Übermittelt werden nur die für
        die Abfrage nötigen Orts- bzw. Suchangaben, die Ergebnisse werden zwischengespeichert:
      </p>
      <ul>
        <li>
          <b>OpenStreetMap / Overpass API</b> (overpass-api.de): Wege, Untergründe und
          Sehenswürdigkeiten im Bereich einer Fahrt oder des Kartenausschnitts. Der
          Untergrund-Abgleich lässt sich beim Hochladen abschalten.
        </li>
        <li>
          <b>Nominatim</b> der OpenStreetMap Foundation (Vereinigtes Königreich): Ortssuche für
          die Navigation — dein Suchbegriff und ein grob gerundeter Bereich (ca. 1 km).
        </li>
        <li>
          <b>Open-Meteo</b> (OpenMeteo GmbH, Schweiz; für die Schweiz besteht ein
          Angemessenheitsbeschluss): Wetter zu Fahrten und Wettervorhersage (Position
          auf ca. 10 km gerundet) sowie Geländehöhen in deiner Umgebung (auf ca. 1 km
          gerundet).
        </li>
        <li>
          <b>CARTO</b> (basemaps.cartocdn.com): Hintergrund-Kartenkacheln, die unser Server
          abholt und zwischenspeichert.
        </li>
        <li>
          <b>Kalender:</b> Wenn du freiwillig eine Kalender-Adresse (ICS-Link) hinterlegst,
          speichern wir sie und unser Server ruft deinen Kalender ab, um freie Zeiten für
          Vorschläge zu erkennen. Der abgerufene Kalender wird dafür bis zu 30 Minuten
          zwischengespeichert. Der Kalender-Anbieter sieht diese Abrufe unseres Servers. Du kannst die Verbindung jederzeit in den Einstellungen trennen.
        </li>
        <li>
          <b>intervals.icu</b> (Trainingsplattform, Betreiber und Sitz siehe deren
          Datenschutzerklärung): Wenn du freiwillig deinen intervals.icu-API-Schlüssel
          hinterlegst, speichern wir ihn und senden <b>nur auf deinen Tipp</b> die heutige
          Tages-Quest als geplantes Workout in deinen eigenen intervals.icu-Kalender: Titel,
          Datum und die Trainingsschritte (Dauer und Zielbereich als Prozent deiner Schwelle,
          keine Pulswerte oder Fahrten). Von dort reicht intervals.icu das Workout nach deinen
          dortigen Einstellungen an deine Geräte weiter. Den Schlüssel geben wir nie heraus,
          auch nicht im Datenexport. Du kannst die Verbindung jederzeit bei den Tages-Quests
          trennen; der Schlüssel wird dann gelöscht.
        </li>
      </ul>
      <p>
        Die Routenberechnung (BRouter) und die Vektor-Karten der Startseite laufen auf unserem
        eigenen Server. Schriftarten oder Skripte von Drittanbietern (z. B. Google Fonts) werden
        nicht geladen. Rechtsgrundlage: Art. 6 Abs. 1
        lit. b DSGVO (Bereitstellung der jeweiligen Funktion).
      </p>
      <p>
        <b>GitHub</b> (GitHub, Inc., USA) nutzen wir nur zur Verwaltung des Programmcodes und
        zum Bereitstellen von Updates der Android-App. Updates lädt unser Server bei GitHub und
        reicht sie an dein Gerät weiter; personenbezogene Daten der Nutzer werden dabei nicht
        an GitHub übermittelt.
      </p>

      <h2>11. Cookies und lokaler Speicher</h2>
      <p>
        Wir setzen <b>ein einziges eigenes Cookie</b>: <code>sq_session</code> hält dich
        angemeldet. Es ist technisch notwendig, nur für unseren Server lesbar (httponly) und
        gilt bis zum Schließen des Browsers bzw. — wenn du „angemeldet bleiben“ wählst — 30
        Tage. Außerdem speichert dein Browser bzw. die App lokal auf deinem Gerät Einstellungen
        wie Sprache, Farbschema und Einheiten, die zuletzt bekannte Position sowie eine
        laufende Aufzeichnung, bis sie hochgeladen ist. Diese Daten verlassen dein Gerät nicht
        von selbst.
      </p>
      <p>
        Weil all das unbedingt erforderlich ist, um den von dir gewünschten Dienst
        bereitzustellen, brauchen wir dafür keine Einwilligung (§ 25 Abs. 2 Nr. 2 TDDDG). Es
        gibt <b>keine Tracking-, Analyse- oder Werbe-Cookies</b> und deshalb auch kein
        Cookie-Banner.
      </p>

      <h2>12. Speicherdauer</h2>
      <ul>
        <li>Konto, Fahrten, Fotos und Spielstand: bis du dein Konto löschst.</li>
        <li>Unbestätigte Konten: werden nach 7 Tagen automatisch gelöscht.</li>
        <li>
          Anmelde-Sitzungen: 12 Stunden bzw. 30 Tage („angemeldet bleiben“); Links zum
          Bestätigen der E-Mail 48 Stunden, zum Zurücksetzen des Passworts 1 Stunde. Danach
          sind sie ungültig und werden in der folgenden Nacht gelöscht.
        </li>
        <li>
          Sicherungskopien (Backups) der Datenbank werden nachts erstellt und nach 14 Tagen
          überschrieben. Gelöschte Daten können deshalb noch bis zu 14 Tage in einem Backup
          enthalten sein; sie werden daraus nicht wiederhergestellt, außer zur Behebung eines
          Datenverlusts.
        </li>
        <li>
          Gemeldete Inhalte und die zugehörige Korrespondenz: so lange, wie es zur Bearbeitung
          und zur Abwehr von Ansprüchen nötig ist, in der Regel höchstens 6 Monate.
        </li>
      </ul>

      <h2>13. Deine Rechte</h2>
      <p>
        Du hast das Recht auf Auskunft (Art. 15), Berichtigung (Art. 16), Löschung (Art. 17),
        Einschränkung der Verarbeitung (Art. 18), Datenübertragbarkeit (Art. 20) und
        Widerspruch gegen Verarbeitungen auf Grundlage berechtigter Interessen (Art. 21
        DSGVO). Einwilligungen kannst du jederzeit mit Wirkung für die Zukunft widerrufen
        (Art. 7 Abs. 3 DSGVO).
      </p>
      <p>Vieles davon kannst du direkt selbst erledigen:</p>
      <ul>
        <li>
          <b>Daten herunterladen</b> (Auskunft/Übertragbarkeit): Einstellungen → „Meine Daten
          herunterladen“. Du bekommst eine ZIP-Datei mit allen gespeicherten Daten im
          JSON-Format und deinen Fotos.
        </li>
        <li>
          <b>Berichtigen:</b> Gewicht, Geschlecht, Geburtsjahr, E-Mail-Adresse und Passwort in
          den Einstellungen, deine Räder unter „Spiegel“ → „Dein Stall“.
        </li>
        <li>
          <b>Löschen:</b> Einstellungen → „Konto löschen“. Damit werden Konto, Fahrten,
          Spuren, Fotos, Freundschaften und deine Ausfahrten sofort und unwiderruflich
          gelöscht.
        </li>
      </ul>
      <p>Für alles Weitere genügt eine E-Mail an {mail}.</p>
      <p>
        Du hast außerdem das Recht, dich bei einer Datenschutz-Aufsichtsbehörde zu beschweren.
        Für uns zuständig ist: Die Landesbeauftragte für den Datenschutz und für das Recht auf
        Akteneinsicht Brandenburg, Stahnsdorfer Damm 77, 14532 Kleinmachnow.
      </p>

      <h2>14. Alter</h2>
      <p>
        Saddlequest richtet sich an Personen ab 16 Jahren. Jüngere dürfen es nur mit
        Zustimmung ihrer Eltern bzw. Erziehungsberechtigten nutzen (siehe{" "}
        <Link to="/nutzungsbedingungen">Nutzungsbedingungen</Link>). Erfahren wir, dass ein
        Konto ohne diese Zustimmung angelegt wurde, löschen wir es.
      </p>

      <h2>15. Keine automatisierten Entscheidungen</h2>
      <p>
        Die App berechnet automatisch Spielwerte, Einstufungen und Vorschläge. Diese haben
        keine rechtliche oder ähnlich erhebliche Wirkung für dich; eine automatisierte
        Entscheidung im Sinne von Art. 22 DSGVO findet nicht statt.
      </p>

      <h2>16. Änderungen</h2>
      <p>
        Wenn sich die App oder die Rechtslage ändert, passen wir diese Erklärung an. Bei
        wesentlichen Änderungen informieren wir dich in der App.
      </p>
    </>
  );
}
