# PROJECT.md — Saddlequest (Arbeitstitel)

> **Name-Status:** „Saddlequest" gewählt. Web-Recherche zeigte keinen Radsport-Konflikt. **Vor
> finaler Festlegung noch prüfen:** DPMA + EUIPO (Klassen 9 & 42, auch ähnlich klingende Marken),
> Domains (.com/.de/.app), App-Store-Kollisionen (Apple/Google direkt suchen).
>
> Dieses Dokument ist die **Design-Bibel** des Projekts. Es beschreibt Vision, Prinzipien,
> Mechaniken, technische Architektur und Roadmap. Es ist als Kontext-Dokument für Claude Code
> gedacht: Bei Unsicherheit über *Was* und *Warum* ist dieses Dokument die Referenz.
> Code-Details ändern sich; die **Prinzipien** in Abschnitt 3 ändern sich nicht.

---

## 1. Vision in einem Satz

Eine App/Website, die echte Outdoor-Radfahrten (Gravel & Rennrad) in eine RPG-Heldenreise
verwandelt, die den Fahrer **spielerisch, fair und gesund tatsächlich fitter macht** — mit
einem Charakter, der kein Fantasie-Avatar ist, sondern ein **ehrlicher Spiegel des echten
Menschen**.

**Positionierungssatz:** *„Strava sagt dir, wie schnell du warst. Wir verwandeln deine echten
Touren in eine Heldenreise, die dich tatsächlich besser macht — auch wenn du gerade erst
anfängst."*

**Der Spiegel-Gedanke (Kern der ganzen App):** Andere RPGs bieten Eskapismus — du wirst jemand
anderes. Hier ist der Charakter *du selbst, sichtbar gemacht*. Deine echten Berge, deine echte
Ausdauer, dein echtes Wachstum, in eine Gestalt gegossen. Das ist der Grund, warum alle anderen
Design-Entscheidungen (Fairness, Ehrlichkeit, kein Pay-to-Win, gesundes Coaching) zusammenpassen
statt sich zu widersprechen.

---

## 2. Marktlücke & Wettbewerb

Recherche-Ergebnis: Die genaue Kombination existiert noch nicht. Bausteine sind verstreut:

| Anbieter        | Was sie können                                   | Wo sie aufhören / unsere Chance                        |
|-----------------|--------------------------------------------------|--------------------------------------------------------|
| **Zwift**       | Cycling-„MMO", Avatar-Leveling, Unlockables      | Nur **indoor**, teure Hardware. Wir besitzen Outdoor.  |
| **RIDO**        | Outdoor-Gamification, Coins/km, Challenges       | Coin-/Rabatt-System, **kein** RPG, kein Coaching.      |
| **Wandrer**     | Outdoor-Gamification, Strava/Garmin-Import       | Reines **Exploration**-Spiel, kein Training, kein RPG. |
| **Squadrats**   | Territorium-/Karten-Füll-Spiel                    | Kein Coaching, kein Charakter-Wachstum.                |
| **Strava**      | Tracking, Segmente/KOM, Trainingsmetriken        | KOM belohnt die ohnehin Fitten; kein RPG-Layer.        |
| **Gym-RPGs**    | Workout Quest, LEVELING, Habitica, BITLETICS     | Für Krafttraining; Cycling nur am Rande.               |

**Unsere Lücke (drei Dinge zusammen, die keiner hat):**
Outdoor-GPS-Tracking **+** echtes RPG-Charakter-Leveling **+** Quests als getarnter,
strukturierter Trainingsplan (Coach).

**Anti-KOM-Prinzip:** „KOM" (King/Queen of the Mountain) = Stravas schnellste Zeit auf einem
Segment. Belohnt strukturell die Fittesten und demotiviert Einsteiger. Wir belohnen stattdessen
**relativ zu dir selbst** und messen in **Ligen gleich-gegen-gleich**.

---

## 3. Eiserne Design-Prinzipien (NICHT verhandelbar)

Diese Prinzipien überschreiben im Zweifel jede Feature-Idee.

1. **Belohnung relativ zu dir selbst.** Effort wird gegen die *eigene* Schwelle gemessen, nie
   absolut. Der Einsteiger, der sich am Berg zerlegt, verdient so viel wie der Profi auf lockerer
   Runde. Das ist der Kern der Inklusion.
2. **Der Charakter ist ein ehrlicher Spiegel.** Er zeigt echte Fitness — auch Rückschläge
   (Detraining nach Pausen), gerahmt als *Kapitel der Reise*, nie als Versagen. Ein Spiegel, der
   nur schmeichelt, verliert Glaubwürdigkeit; einer, der bestraft, verliert den Menschen.
3. **Geld kauft Ausdruck, niemals Vorteil.** Zwei strikt getrennte Ökonomien (siehe §11).
   Leistung/Rang/Fitness sind unkäuflich. Nur Kosmetik darf je Geld kosten.
4. **Gesundes Coaching ist Pflicht, nicht Option.** Die App bremst Übertraining aktiv (Tages-XP-Cap,
   erzwungene Erholungsfenster). Ruhetage sind belohnter Teil des Spiels, kein Streak-Bruch. Eine
   App, die zu „nur noch eine Einheit" treibt, wäre schlechtes Coaching UND potenziell schädlich.
5. **Ehrlichkeit über Grenzen.** GPS-only ist eine *Schätzung* (±15–20 %). Die App coacht und
   motiviert; sie ersetzt keine Leistungsdiagnostik und keinen Sportmediziner. Das gehört auch in
   die Außenkommunikation.
6. **Anti-Features (bewusst NICHT bauen):** kein Live-3D-Multiplayer (Zwifts Feld), kein
   KOM-Wettkampf (widerspricht dem ganzen Pitch), keine allgemeine **Routen-Planungs-UI** à la
   Komoot (Karten-Editor, Points-of-Interest-Suche, Turn-by-Turn-Navigation — das bleibt Import,
   §15). **Revidiert am 21.08.2026:** Eine eng umrissene **automatische Quest-Routen-Generierung**
   IST ab jetzt gewollt (§10.2) — kein Konkurrenz-Routenplaner, sondern das Coaching-Gegenstück:
   Die App schlägt zur Quest die passende Rundtour vor (Ziel-Dauer aus dem Nutzer-Tempo, an POIs
   vorbei, ins unerkundete Terrain) und exportiert sie als GPX. Das verstärkt den Coaching-Moat,
   statt einen General-Planer nachzubauen.

---

## 4. Zielgruppe & Brückenkopf-Strategie

- **Ein Produkt für beide** (Gravel + Rennrad) — die Mechanik ist für beide identisch.
- **Eine Erzählung für den Start:** Launch als *„App für Gravel-Abenteurer, die spielerisch besser
  werden wollen"*. Gravel als Brückenkopf, weil: (a) Strava/RWGPS bilden Untergrund schlecht ab →
  echtes Loch; (b) Gravel-Mindset (Erkundung/Reise) matcht nativ mit RPG-Narrativ; (c) wachsendes,
  weniger gesättigtes Segment mit Zahlungsbereitschaft.
- **Welle 2:** Rennradfahrer — nicht die KOM-Jäger (hält Strava), sondern die, die *strukturierter
  trainieren* wollen, denen klassische Pläne zu trocken sind. Gleiche Coaching-Quest-Engine.

---

## 5. Progression: die zwei Achsen

Der wichtigste Struktur-Entscheid. **Belohnung und Form strikt getrennt:**

1. **Charakter-Level (permanent):** Wächst nur durch gesammelte XP, sinkt nie. Lebensleistung,
   Identität, schaltet Loot/Skills/Questreihen frei. Der „mein Held wird größer"-Stolz.
   → **Startet für ALLE bei 1** (frische Heldenreise).
2. **Form-Stufe (lebendig):** Bildet die echte aktuelle Fitness ab. Steigt durch Training, *sinkt
   bei Inaktivität* (Detraining = leichter „Rost"-Debuff, durch eine Fahrt abschüttelbar). Schafft
   echte Stakes ohne Gemeinheit: Level & Items bleiben, nur die aktuelle Kampfkraft schwindet.

Zwei Balken, zwei Gefühle: dauerhafter Stolz **+** lebendige Konsequenz.

---

## 6. Stufen-System (Form-Stufen)

Sechs Stufen, hinterlegt real mit Leistung pro Kilo an der Schwelle (W/kg). Namen sind
Arbeitstitel und jederzeit änderbar — die *Struktur* ist das Wichtige.

1. **Neuling** – findet ins Sattel, baut Grundlage
2. **Wanderer** – fährt regelmäßig, solide Basis
3. **Pfadfinder** – strukturierte Ausdauer, ambitioniert
4. **Veteran** – trainiert gezielt, wettkampfnah
5. **Grenzgänger** – sehr hohe Leistung, Renn-Niveau
6. **Legende** – Spitzenwerte, Profibereich

**W/kg-Grenzen (an der Schwelle / FTP).** Startwerte, orientiert am Coggan-Power-Profil.
**Geschlechts- und altersangepasst — nicht verhandelbar** (Prinzip #1: sonst werden fitte Frauen
und ältere Fahrer fälschlich als „Neuling" gelabelt). Feinjustierung später mit echten Nutzerdaten
(perzentilbasiert), aber diese Werte sind der solide, fachlich fundierte Start.

*Basis-Bänder Männer (Referenz, ~20–34 J.):*

| Stufe        | W/kg (Schwelle) |
|--------------|-----------------|
| Neuling      | < 2,5           |
| Wanderer     | 2,5 – 3,1       |
| Pfadfinder   | 3,1 – 3,7       |
| Veteran      | 3,7 – 4,3       |
| Grenzgänger  | 4,3 – 5,1       |
| Legende      | > 5,1           |

*Basis-Bänder Frauen (~15 % niedriger, physiologisch begründet):*

| Stufe        | W/kg (Schwelle) |
|--------------|-----------------|
| Neuling      | < 2,1           |
| Wanderer     | 2,1 – 2,6       |
| Pfadfinder   | 2,6 – 3,1       |
| Veteran      | 3,1 – 3,7       |
| Grenzgänger  | 3,7 – 4,3       |
| Legende      | > 4,3           |

**Altersanpassung — als Mechanismus, nicht als 20 Tabellen.** Statt für jede Alterskohorte eigene
Bänder zu pflegen: die tatsächlichen W/kg des Fahrers vor dem Vergleich mit einem **Age-Grading-
Faktor** multiplizieren (Prinzip wie in der Masters-Leichtathletik). So braucht es nur *zwei* Basis-
Tabellen (m/w) + eine Faktor-Kurve. Referenz 20–34 J. = 1,00. Startwerte (tunebar):

| Altersband | Faktor |
|------------|--------|
| < 20       | 0,98   |
| 20–34      | 1,00   |
| 35–39      | 1,02   |
| 40–44      | 1,05   |
| 45–49      | 1,08   |
| 50–54      | 1,12   |
| 55–59      | 1,16   |
| 60–64      | 1,21   |
| 65+        | 1,27   |

Beispiel: 55-Jähriger mit real 3,0 W/kg → age-graded 3,0 × 1,16 = 3,48 → Pfadfinder statt Wanderer.
Genau die faire Einstufung, die das Inklusions-Prinzip verlangt.

**Hysterese ist eingebaut:** Da die Form über den trägen 42-Tage-Schnitt läuft (§9), flackert
niemand zwischen Stufen. Geschlecht & Geburtsjahr werden beim Onboarding abgefragt.

**Unterstufen:** Jede Stufe → 3 Unterstufen (aufsteigend, z. B. *Wanderer III → II → I*), plus
Fortschrittsbalken (Form-XP) innerhalb jeder Unterstufe. Ergibt **18 sichtbare Schritte** vom Start
bis Legende I → ständig ein nahes nächstes Ziel, auch bei gleicher Hauptstufe. Muster wie
League/Rocket League, dem Zielnutzer intuitiv bekannt.

**Ligen:** Wettbewerb/Vergleich immer gleich-gegen-gleich (Neuling vs. Neuling). Löst das
Anti-KOM-Problem konkret. **E-Bikes in eigener Liga** (siehe §8, Cheese-Vektoren).

---

## 7. Onboarding: die Aufnahmeprüfung

- **Willkommens-Tutorial (gebaut 2026-09):** Ein Schritt-für-Schritt-Overlay-Carousel (8 Schritte:
  Karte/Zuhause, Fahrten→Held, Spiegel, Quests, Erkundung, Abzeichen, Freunde/Ausfahrten) erklärt
  neuen Nutzern die App. Zeigt sich EINMAL automatisch (server-Flag `users.tutorial_seen`), danach
  über die Einstellungen erneut aufrufbar. Bewusst ein Carousel statt an UI-Elemente geankerte
  Coach-Marks — robust über alle Layouts. Trennung zur *Aufnahmeprüfung* unten: das Tutorial erklärt,
  die Aufnahmeprüfung stuft ein.
- **Drei Wege rein** (Tür für alle offen halten): (a) Aufnahmeprüfung fahren, (b) Strava-/Garmin-
  Historie importieren & schätzen, (c) über die ersten echten Fahrten kalibrieren.
- **Die Aufnahmeprüfung = die ersten 3 Fahrten.** Der User fährt sie, wie er will (gemütlich /
  sportlich / aggressiv). **Wichtig:** Einstufung erfolgt nicht nach dem *Durchschnitt*, sondern
  nach den **besten Momenten** (beste 5-Min- & 20-Min-Anstrengung) → liest *Kapazität*, nicht
  Tagestempo. So bleibt „fahr wie du willst" erhalten, ohne Fehleinstufung.
- **Design-Regel: konservativ einstufen, schnell befördern.** Lieber eine Kerbe zu tief starten
  und mit früher Beförderung positiv überraschen, als mit zu harten Quests überfordern. Das
  Auto-Aufstiegssystem fängt gemütlich Gefahrene in den ersten Wochen ohnehin auf.
- **Einstufung ≠ Tattoo:** Charakter-Level startet für alle bei 1; die Prüfung setzt nur die
  Start-Form-Stufe (Quest-Schwierigkeit + Liga) und steigt automatisch mit echter Fitness.

**Datenqualität / Sensoren — drei Genauigkeits-Stufen (Disclaimer als Ausrüstung, nicht Nörgelei):**
- **Stufe 0 — nur Handy-/Track-GPS:** Tempo, Distanz, Höhenmeter, Zeit. Effort aus
  steigungsbereinigtem Tempo geschätzt. Für *jeden* nutzbar, aber unschärfste Variante.
- **Stufe 1 — + Herzfrequenz:** Großer Sprung, misst *innere* Belastung (TRIMP/hrTSS), wind-/
  untergrund-unabhängig. Bester Preis-Leistungs-Sensor (30-€-Brustgurt).
- **Stufe 2 — + Powermeter:** Goldstandard (TSS/FTP). Teuer, für Ambitionierte.

In-App-Sprache thematisch: *„Rüste einen Herzfrequenz-Sensor aus, um tiefere Quests und präziseres
Leveling freizuschalten."* → Upgrade-Gefühl statt Bettelbalken, und ehrlich (mehr Daten = besseres
Training). Trittfrequenz ist für *Belastungsmessung* nebensächlich (nur Technik-Analyse).

---

## 8. Effort-Scoring (der technische Kern / Moat)

GPS-only-Effort ist kein Pfusch, sondern **geschätzte Leistung aus Physik** (wie Stravas
„Estimated Power"). Watt werden aus Geschwindigkeit + Steigung + angenommenem Gewicht
zurückgerechnet.

**Physik-Modell (nötige Leistung, um das Rad zu bewegen):**

```
P ≈ (Crr · m · g · cos θ) · v            # Rollwiderstand  (hängt vom UNTERGRUND ab → Gravel-Vorteil)
  + (½ · ρ · CdA · v³)                    # Luftwiderstand  (wächst mit v³, dominiert bei Tempo)
  + (m · g · sin θ · v)                    # Steigung        (bergauf +, bergab −)
```

- `v`, `θ` aus dem GPS-Track (Höhe/Distanz). `m` (Fahrer + Rad) beim Onboarding abfragen.
  `Crr`, `CdA`, `ρ` = Annahmen aus Rad-/Untergrundtyp und Wetter. → geschätzte Watt pro Trackpunkt.
- **Automatisch fair:** Bergab/Rollen wird per Physik ~0 W bewertet (Leistung auf 0 klemmen) →
  kein XP-Farmen durch Bergabrollen. Steigung wird korrekt als hart erkannt, auch bei niedrigem Tempo.

**Startwerte Crr / CdA (fachlich fundiert, tunebar).** `Crr` wird zur Laufzeit je nach
OSM-Untergrund aus dieser Tabelle gewählt — genau der Mechanismus, der den Gravel-Vorteil einlöst.
Bei GPS-only steckt ohnehin ±15–20 % Unschärfe drin → Nachkomma-Genauigkeit wäre Scheingenauigkeit.

| Radtyp / Untergrund              | Crr           | CdA (m²)              |
|----------------------------------|---------------|-----------------------|
| Rennrad, Asphalt                 | ~0,005        | 0,35 (Ober-) / 0,30 (Unterlenker) |
| Gravel, Schotter/compacted       | 0,012 – 0,020 | ~0,42 (aufrechter)    |
| Gravel, grob / dirt              | 0,020 – 0,035 | ~0,42                 |
| MTB, Trail                       | 0,015 – 0,025 | ~0,50                 |

Konstanten: `ρ` (Luftdichte) ≈ 1,225 kg/m³ (Meereshöhe, 15 °C — später aus Wetter/Höhe verfeinerbar);
`g` = 9,81 m/s². Der Radtyp kommt aus dem Profil (§13), der konkrete Untergrund je Abschnitt aus OSM.

**Zwei Korrekturen, die über „fühlt sich fair an" entscheiden:**
1. **Untergrund (Crr):** Auf Gravel arbeitet man bei niedrigerem Tempo härter. Mit Straßen-Crr würde
   Gravel chronisch unterbewertet — der Fehler aller anderen. Crr nach Untergrund hochsetzen.
2. **Wind:** Gegenwind = langsam aber hart → Modell unterschätzt. Wetter-/Wind-API über Ort+Zeit,
   Luftterm korrigieren. (V2 — Verfeinerung, nicht make-or-break für V1.)

**Untergrund-Erkennung:** NICHT aus dem GPS-Signal selbst, sondern **Track gegen OpenStreetMap
legen** (`surface`-Tag: asphalt/gravel/compacted/dirt/…). Anteil Straße/Offroad/Mixed berechnen.
Grenze: OSM ist crowdsourced (gut in DE/Ballungsraum, lückig auf Feldwegen). Fallback: Wegtyp
`track`/`path` → wahrscheinlich unbefestigt. Reicht für Rollwiderstand + Quest-Verifikation +
Gravel-Skill-Zählung.

**Vom Watt-Schätzwert zum Score (löst Anti-KOM ein):** NICHT absolute Watt belohnen, sondern gegen
die **persönliche Schwelle** (FTP aus den 3 Onboarding-Fahrten) messen → geglättet → TSS-artige
Belastungszahl. Einsteiger am Berg → hoher Effort-Score trotz niedriger Watt.

**Selbsteinschätzung (RPE) — rettet das sensor-freie Szenario:** Nach jeder Fahrt eine Frage:
*„Wie hart war das?"* (1–10). Wissenschaftlich validiert (Anstrengung × Dauer). Drei Effekte:
funktioniert ohne Sensoren; korrigiert & kalibriert den GPS-Schätzfehler über die Zeit (±15–20 %
waschen sich raus); liefert Erholungs-Frühwarnwert (gleiche Quest fühlt sich schwerer an → Übermüdung).

**Cheese-/Schwäche-Vektoren (ehrlich benannt):**
- **E-Bike** (gefährlichster): Bike-Typ deklarieren + dauerhaft implausibles Tempo/Steigungs-
  Verhältnis erkennen + eigene Liga.
- **Windschatten/Gruppe:** GPS sieht weniger Arbeit nicht. Für Solo-Trainings-Nutzer meist
  Randrauschen → als Unschärfe akzeptieren.
- **GPS-Rauschen/Stopps:** Auto-Pause + Glättung + Spitzen kappen.
- **Ehrliche Fehlergrenze:** GPS-only ±15–20 %. Weil alles gegen sich selbst + in Liga normalisiert
  wird, waschen sich *gleiche* Fehler raus; kritisch sind *ungleiche* Fehler → genau die fangen
  Untergrund- + Wind-Korrektur ab.

---

## 9. Adaptive Coaching-Engine

Kein KI-Voodoo nötig — sauberes Zustandssystem, Trainingswissenschaft liefert die Logik.

**Zwei Schleifen:**
- **Schnell (täglich):** „Was soll ich heute tun?" — reagiert auf Tagesform. Serviert Quests.
- **Langsam (Saison):** „Wo soll ich in 8 Wochen stehen?" — Periodisierung/Kampagne im Hintergrund,
  gibt der schnellen Schleife die Richtung.

**Drei versteckte Zahlen (Performance-Management-Modell, passt auf die zwei Achsen):**
- **Form/Fitness** = langsamer 42-Tage-Schnitt der Belastung → treibt die **Form-Stufe**.
- **Ermüdung/Fatigue** = schneller 7-Tage-Schnitt → wie müde man ist.
- **Frische/Freshness** = Form − Ermüdung → **„Mana"** / Erholungszustand.

Der Nutzer sieht nie diese Zahlen, sondern „Mana voll, ein Boss wartet" / „erschöpft, Zeit zum
Regenerieren".

**Tägliche Entscheidung als Gate-Logik:**
1. **Gate 1 – Bereitschaft:** Frische tief / mehrere harte Tage → harte Quests gesperrt („Mana zu
   niedrig"), nur Erholung/Zone 2 angeboten. *Zugleich das Sicherheitsventil gegen Übertraining.*
2. **Gate 2 – Verteilung:** Ziel ~80 % locker / 20 % hart. Gestern hart → heute zwingend locker.
   Zu viel locker → Intensitäts-Quest anbieten.
3. **Gate 3 – Skalierung:** Quest-Typ steht, Dosis nach Form. „Hügel-Boss" = Neuling 3×3 Min,
   Veteran 5×5 Min. Gleiche Quest, individuelle Dosis.
4. **Gate 4 – Saison-Phase:** Erholungswoche alle 3–4 Wochen (echte Periodisierung), verpackt als
   belohnte *„Rast-Saison"*, nie als Bestrafung.

**Was die Engine NICHT tun darf:**
- **Um die echte Fahrt herum planen, nicht die verordnete.** Spontane 100-km-Tour statt Quest? Reale
  Belastung verbuchen, nächsten Tag neu planen. Kein „Quest verfehlt".
- **Verpasste Tage kaskadieren nicht in Schuld.** Woche krank → Form still senken (Detraining ist
  real), sanft wieder einsetzen. Kein Streak-Bruch-Drama, keine Bestrafung.

**Grenze:** Engine nur so gut wie der Effort-Input. GPS-only + RPE ist robust für *Trainingssteuerung*,
aber keine laborgenaue Diagnostik — und behauptet das auch nicht.

---

## 10. Quest-System (Herzstück des Coaching-Moats)

Eine Quest = echte Trainingseinheit in ein Spielziel verpackt. Spielsprache verbirgt das
Trainingsziel; die Mechanik *ist* echtes Coaching.

**Vier Typen (decken zusammen einen Trainingsplan ab):**
1. **Tages-/Einheiten-Quests (täglicher Hook):** abgestimmt auf Form + Erholung.
   - *„Grundlagen-Patrouille"* → 60 Min Zone 2 (tarnt die wichtigste, langweiligste Trainingsart).
   - *„Der Hügel-Boss"* → 4×4 Min am Anstieg nahe Schwelle (Intervalle als Bossfight).
   - *„Sprint-Hinterhalt"* → 6×15 s all-out (Spitzenleistung).
2. **Wochen-Quests (Konsistenz, gesund getaktet):** wöchentlich statt täglich, damit Ruhetage Teil
   des Spiels bleiben. *„3 Patrouillen + 1 Bossfight diese Woche."*
3. **Kampagnen/Story-Quests (Langzeit-Bindung):** mehrwöchige Bögen = Trainingsblöcke. *„Bergkönig-
   reich-Kampagne"* = 6 Wochen Climbing-Fokus + Meilenstein. Löst das Branchen-Problem (Apps
   verpuffen nach ~4 Wochen), weil immer ein größerer Bogen läuft.
4. **Erkundungs-/Abenteuer-Quests (Gravel-Seele):** nicht leistungsbasiert. *„Befahre eine neue
   Schotterstraße"* (via OSM + Historie verifizierbar), *„Erreiche diesen Aussichtspunkt"*.
   Läuft **additiv neben** dem Trainings-Slot (nicht in der 80/20-Gate-Kaskade), erscheint aber
   **erst nach der Aufnahmeprüfung** (§7): Wer neu ist, bekommt genau EINEN Auftrag. *Entschieden
   am 16.07.2026 — vorher stand sie ab Tag eins neben der Aufnahmeprüfung, und zwei Quests beim
   allerersten Öffnen verwässern den Einstieg.* Neuland zählt nach **Fahrt-Chronologie**, nicht
   nach Upload-Reihenfolge: Entdeckt hat, wer zuerst dort war — sonst hinge das Ergebnis daran,
   wann jemand seine Dateien einspielt (§3 „ehrlicher Spiegel").

**Was eine Quest zu echtem Coaching macht (= Moat):**
- **Adaptiv:** nächste Quest passend zu Form/Erholung/Verlauf. 3 harte Tage → kein 4. Bossfight,
  sondern belohnte Erholungs-Quest (kein Streak-Bruch).
- **Periodisierung:** echte Trainingslehre unsichtbar im Hintergrund (Belastung → Erholung →
  Anpassung). Nutzer sieht Quests, System sieht Trainingsplan.
- **Verifizierbar:** gegen echte Fahrtdaten geprüft (Untergrund, Zonen, Dauer). Keine Selbstauskunft,
  kein Cheese.

### 10.1 Interaktive Entdecker-Karte (POI-Erkundung) — *entschieden am 29.07.2026*

Ausbau von Typ 4 zu einem eigenen, sichtbaren **Erkundungs-Modus**: eine Karte (Leaflet, bereits
im Frontend) mit **Points of Interest** (Aussichtspunkte, Gipfel, historische Orte, Türme …).
Unentdeckte POIs erscheinen als *Mystery-Marker* („Fog of War"), bei Entdeckung enthüllt. Das ist
eine **additive** Spielschleife *neben* Trainingsplan und Quests — ein weiterer Grund, aufs Rad zu
steigen —, ausdrücklich **nicht** teil der 80/20-Gate-Kaskade.

**Zwei Wege, ein Ziel (Inklusion, §3):** Ein POI gilt als entdeckt durch
1. **Live-Check-in vor Ort** — die Seite fragt (nach Erlaubnis) **Kamera + Standort** ab; der
   **Server** rechnet den Abstand Spieler↔POI neu (`haversine_m`) und akzeptiert bei
   `Abstand − GPS-Genauigkeit ≤ Radius`. Das Foto ist **Trophäe + Beleg**, nicht der Türsteher.
   Bewusst **auch für Nutzer ohne Fahrradcomputer/Strava/Komoot** — reines „hingehen, Foto, entdeckt"
   (Squadrats-Gefühl), **oder**
2. **Fahrt-Track** — eine importierte Fahrt kam am POI vorbei (nutzt die vorhandene
   `exploration.py`-Nähelogik) — für die Aufzeichnungs-Fraktion.

Beide speisen dieselbe Entdeckungs-Historie.

**POI-Quelle:** hybrid — Grundstock automatisch aus **OSM/Overpass** (kein Handpflege-Zwang),
plus manuell ergänzbare eigene Lieblingspunkte.

**Ehrliche Vertrauensstufe (wahrt §3, §10):** Live-GPS ist fälschbar (Fake-GPS, DevTools). Das ist
hier zulässig, weil dieser **Sammel-Layer die Form-Stufe/Fitness-Figur NICHT anfasst** — der
„ehrliche Spiegel" bleibt fahrtdaten-basiert. Die POI-Sammlung ist eine leichtere Vertrauensstufe
(wie Geocaching); wer schummelt, bescheißt nur sich selbst. Belohnung darum als eigener
Entdecker-/Sammel-Strang (Badges/Kosmetik, ggf. moderates XP), **nie** als Fitness-Vorteil.

**Technische Voraussetzung:** Kamera (`getUserMedia`) und Standort (`Geolocation`) laufen im Browser
nur im **sicheren Kontext (HTTPS)**. Produktiv seit 07.10.2026 über die öffentliche Domain
**https://saddlequest.de** (Cloudflare Tunnel → Pi, `deploy/CLOUDFLARE-TUNNEL.md`), nicht über
die Plain-HTTP-Ports (die sind nur noch auf Loopback gebunden). Davor: Tailscale `serve`.

### 10.2 Automatische Quest-Routen — *entschieden am 21.08.2026*

Zu einer Quest erzeugt die App eine **Rundtour ab dem Standort**, fährt sie zu erfüllen, exportiert
sie als **GPX** für den Radcomputer. Das ist das Coaching-Gegenstück zum Import (§15), **kein**
allgemeiner Routenplaner (§3.6). Bewusst eng umrissen.

**Ziel-Distanz aus dem eigenen Tempo (ehrlich, §3).** Die Quest gibt Dauer + Intensität vor
(„60 min entspannt"). Die Zieldistanz ist `Dauer × Ø-Geschwindigkeit des Nutzers bei DIESER
Intensität`. Das Tempo kommt aus den eigenen Fahrten (nicht geraten); fehlt Historie, greift ein
konservativer Startwert je Intensität (`core/constants.py`, justierbar wie Crr/CdA — §8/§21). Reine
Funktion: `(Minuten, Intensität, Ø-Tempo) → Ziel-km`.

**Wegewahl — zwei Schichten, sauber getrennt (§17-Architektur):**
1. **Kern (rein, `core/routes.py`, das Moat):** wählt aus Kandidaten (nahe **POIs** und Mittelpunkte
   **unerkundeter Felder**, §10.1) eine Reihenfolge von **Via-Punkten**, die eine Schleife der
   Ziellänge ergibt. Priorität (Entscheidung 2026-09): **Neuland zuerst** — unerkundetes Terrain
   (Fog-of-War) geht IMMER vor, auch vor einem unentdeckten Marquee-POI; POIs füllen nur die
   Richtungen ohne Neuland (Reihenfolge dort: unentdecktes Marquee > unentdeckter Punkt > entdecktes
   Marquee > entdeckter Punkt). Rundkurs (Start = Ende), grobe Längen-Steuerung über Via-Anzahl/Radius.
   Koordinaten rein → geordnete Via-Liste raus, voll unit-getestet, **kein** Netz/DB.
2. **Adapter (`adapters/brouter.py`, I/O):** schickt die Via-Punkte an eine **selbst gehostete
   BRouter-Instanz** (Fahrrad-Profil, offline, ARM-tauglich) und bekommt die **wege-folgende**
   Geometrie + Länge/Fahrzeit zurück. BRouter statt OSRM/GraphHopper, weil es auf dem Pi 3 B+
   (1 GB RAM) mit **regionsweisen `.rd5`-Segmentdaten** läuft (nicht der ganze Graph im RAM). Global
   später über Nachladen weiterer Regionen; Start: Brandenburg/Berlin.

**Feinschliff-Schleife:** BRouter liefert die echte Länge; weicht sie zu stark von der Ziellänge ab,
justiert der Kern den Schleifen-Radius/die Via-Zahl und fragt erneut (wenige Iterationen).

**Anzeige & Export:** Die Route wird auf der Home-Karte gezeichnet (eigener Layer, neon), mit
Eckdaten (km, geschätzte Dauer, #POIs, #Neuland-Felder). Ein **GPX-Download** (aus der wege-folgenden
Geometrie) geht auf den Radcomputer. Erfüllt wird die Quest weiterhin durch die **tatsächlich
gefahrene** Fahrt (§3, kein Cheese) — die Route ist Vorschlag, nicht Nachweis.

**Bau-Reihenfolge (Staging):** (V1) Kern `Ziel-km` + Via-Wahl + GPX-Serialisierung, alles rein +
getestet; BRouter-Adapter; Karten-Layer + GPX-Download. (V2) POI-Vorbei-Bias schärfen. (V3)
Fog-of-War-Neuland-Bias schärfen. (V4) mehrere Regionen / global.

**Ehrlichkeit über Grenzen (§3, §16):** GPX ist ein Vorschlag ohne Gewähr für Befahrbarkeit/Verkehr;
das gehört in die UI. Die Route erzwingt nichts und ersetzt keine eigene Streckenkenntnis.

---

## 11. Belohnungssystem

**Fundament: zwei Ökonomien, die sich NIEMALS berühren:**
1. **Verdienst-Ökonomie** (Form-Stufe, Ligen, Charakter-Level, Skill-Trees): **ausschließlich durch
   echtes Fahren.** Unkäuflich. Integritätskern.
2. **Ausdrucks-Ökonomie** (Kosmetik: Avatar-Looks, Bike-Lackierungen, Titel, Rahmen, Abzeichen):
   auch erspielbar, aber *hier* darf später Geld fließen — ohne je einen Vorteil zu geben.

**Merksatz: Geld kauft Ausdruck, niemals Vorteil.**

**Was man fürs Quest-Abschließen bekommt:**
- **XP** → Charakter-Level (permanente Stolz-Achse).
- **Skillpunkte** → Trees (Climber / Sprinter / Rouleur), siehe §12.
- **Weiche Währung** (Arbeitstitel „Proviant") → Kosmetik & Verbrauchsgegenstände.
- **Loot-Truhen** → Dopamin-Kick, aber siehe Warnschild unten.

**Der Ehrlichkeits-Knackpunkt — was „Stats" bedeuten dürfen:** Es gibt keine virtuelle Renn-Welt
(bewusst rausgeschnitten). Ein Item kann die *echten* Watt nicht erhöhen — jeder „+10 % Bergauf"-
Gegenstand wäre gelogen oder würde Ligen verfälschen. Deshalb: **Skill-Trees & Gear geben
Spiel-Layer-Boni, keine Fake-Fitness.** Z. B. Climber-Tree schaltet climbing-Quests frei, gibt mehr
XP auf Höhenmeter, eigene Berg-Kosmetik/Achievements. Macht die *Spielreise* reicher, nie real
schneller. Einziger „Runaway" (mehr XP → schneller Charakter-Level) betrifft nur die Stolz-Achse,
nicht die Ligen → harmlos.

**Loot-Truhen — Warnschild:** Variable Belohnung ist psychologisch stark, aber **Zufalls-Truhen für
echtes Geld = glücksspiel-nah** und in DE/EU regulatorisch heiß (Lootbox-Debatte, Jugendschutz).
**Regel: Truhen werden verdient (durch Fahren), nie mit Bargeld gekauft.** Wenn Geld fließt, dann
für *bekannte, direkt sichtbare* Kosmetik — kein Zufalls-Kauf.

**Kandiszucker vs. Klebstoff:** Gear/Währung = Kandiszucker (nett, nicht bindend). Echter Klebstoff
= drei unkäufliche Dinge: (1) fühlbare echte Fitness, (2) fortlaufende Story, (3) soziale
Verbindlichkeit (Gilde). Kosmetik ist die Kirsche, nicht der Kuchen.

**Gold-Verdienst für Quests & Kampagnen — gebaut (07.10.2026):** Vor diesem Datum gab es im
laufenden Spiel KEINEN Verdienst-Weg für Gold (nur Admin-Vergabe über `/door` und der
Gewichts-Check-in-Bonus, s. §16). Nutzerwunsch: Gold für erledigte Tages-/Wochen-Quests und
abgeschlossene Kampagnen-Kapitel, bewusst **grindy** dosiert, damit der Shop (120–150 Gold
rare, 200–300 Gold epic, `cosmetics.py`) ein echtes Ziel bleibt:

- **Tages-Quest** (`core/quests.QUEST_DAILY_GOLD = 4`): ~1×/Tag erreichbar → günstigstes Rare-Item
  nach ~30 Tagen, teuerstes Epic nach ~75 Tagen.
- **Wochen-Konsistenz-Quest** (`WEEKLY_CONSISTENCY_GOLD = 20`): Bonus auf die 7-Tages-Dosis, zahlt
  NUR außerhalb einer aktiven Kampagne (sonst zahlt deren Kapitel-Abschluss — keine Doppel-Vergütung
  für dieselbe Woche).
- **Kampagnen-Kapitel** (`core/campaigns.CHAPTER_GOLD = 50`, Finale `+ FINALE_GOLD_BONUS = 100`):
  Kapitel dauern Wochen (Timeout 28 Tage) — eine komplette 4-Kapitel-Kampagne zahlt 3×50 + 150 =
  300 Gold, genau ein teures Epic-Item. Nutzt dieselbe first_time-Idempotenz wie der bestehende
  XP-Bonus (`xp_granted_chapters`) — keine zweite Buchhaltung nötig.

Idempotenz, wo die Engines rein/zustandslos rechnen: `DailyQuestRow.gold_granted` (je Tag) und
`User.last_weekly_gold_week` (je Kalenderwoche) sind reine Auszahlungs-Ledger — der
Erledigt-Status selbst bleibt weiter aus den Fahrten ableitbar, kein zweiter Wahrheitsspeicher
(§3). Die 15-Gold-Gewichts-Check-in-Prämie (§16) bleibt bewusst die langsamste Nebenquelle, nicht
der Haupt-Loop.

---

## 12. Skill-Trees & Auto-Skilling (Hybrid)

Grundhaltung: **Auto-Skilling** — Punkte fließen automatisch in den Tree, in dem echte Leistung
erbracht wurde (passt zum Spiegel-Prinzip: der Charakter spiegelt, wer man wirklich ist; man kann
keine Climber-Punkte grinden, ohne zu klettern → Integrität bleibt).

**Aber zwei kleine Wahl-Schichten obendrauf** (sonst verliert man Handlungsmacht + Aspiration):
- **Fokus-Deklaration (Aspiration):** User setzt ein Ziel (*„Ich will Bergfahrer werden"*). Ändert
  nicht, was er *kann*, sondern lenkt das **Quest-System** → bietet gezielt dosierte Kletter-Quests.
  Er verdient die Climber-Punkte dann echt. Hier verschmelzen Auto-Skilling und Coaching: Wachstum
  durch echte Leistung, aber in die angestrebte Richtung. Löst zugleich den Aspirations-Fall (reine
  Automatik zementiert sonst die Komfortzone und widerspricht gutem Coaching, das an Schwächen führt).
- **Perk-Auswahl *innerhalb* eines Trees (Handlungsmacht):** Punkt fließt automatisch in den
  richtigen Tree, aber *wohin genau* im Tree wählt der User (z. B. Höhenmeter-XP-Bonus vs.
  Berg-Kosmetik). Behält RPG-Gefühl ohne Falsch-Skill-Angst.

Trees (Start): **Climber / Sprinter / Rouleur** (Bergziege / Sprinter / Ausdauer-Langstrecke).

---

## 13. Der Stall (Bike-Garage)

- Profil-Anlage fragt Radtyp ab: **Rennrad / Gravel / MTB / E-Varianten.** Setzt Crr-/CdA-Startwerte
  UND Liga-Zuordnung (E-Bikes separat).
- **Mehrere Bikes im Stall** (V2): viele Leute haben Renn- *und* Gravelbike und wechseln je Fahrt.
  Jedes Rad individuell gestaltbar (Lackierungen, Deko, Abzeichen) → Zuhause der Ausdrucks-Ökonomie.
- **V1: ein Bike.**

---

## 14. Gesundheit & Verantwortung

Weil die App nah an echtem Training ist, muss sie Übertraining aktiv **bremsen** statt belohnen:
Tages-XP-Cap, erzwungene Erholungsfenster, kein Bestrafen von Ruhetagen, Erholungs-Gating (§9 Gate 1).
Der „relativ zu dir + gesund getaktet"-Ansatz schützt davor. **Feature und Verantwortung zugleich.**
Klare Kommunikation: coacht & motiviert, ersetzt keinen Sportmediziner.

---

## 15. Datenquellen & Integrationen

- **V1-Import:** Garmin Connect + **FIT-/GPX-Upload**. (HF & Power kommen *gratis* mit, wenn in der
  Datei enthalten — kein Sensor-Pairing bauen, nur lesen was da ist.)
- **Strava bewusst NICHT zuerst:** API Ende 2024 stark verschärft (weniger Datenanzeige in
  Drittapps, KI-Nutzung eingeschränkt, aggressive Filterung). Garmin/Komoot/Direktimport robuster.
  Strava-Anbindung später prüfen, nicht als Fundament.
- **Untergrund:** OpenStreetMap (`surface`-Tags), via lokalem Extrakt oder Overpass, Ergebnisse cachen.
- **Wind (V2):** Open-Meteo (kostenlos, historische Stunden-Winddaten) über Ort + Zeit des Tracks.

### 15.1 Annahmekriterien für Uploads (Stand 16.07.2026)

**Keine Dubletten — zweistufig geprüft.** Dieselbe Fahrt darf nie zweimal zählen (sonst sind XP und
Formkurve per Mehrfach-Upload erschleichbar, was §3 „Leistung/Rang/Fitness sind unkäuflich" bricht):
1. **Datei-Hash** über den Rohinhalt → fängt exakt dieselbe Datei.
2. **(Nutzer + Startzeit)** → fängt *dieselbe Fahrt aus anderer Quelle*, z. B. einmal als Komoot-GPX
   und einmal als BSC300T-FIT exportiert: andere Bytes, gleiche Fahrt.

Beides ist nötig — der Hash allein übersieht Fall 2; die Startzeit allein wäre bei zwei echten
Fahrten mit identischer Startsekunde falsch-positiv (praktisch unmöglich, theoretisch scharf).

**Rückwirkungs-Grenze: maximal 1 Monat (erst ab Release, nicht in der Testphase).** Ältere Fahrten
werden beim Upload **abgelehnt**: *„Die Fahrt ist zu lange her. Maximal 1 Monat rückwirkend."*
Entschieden am 16.07.2026: Ablehnung statt Teil-Verbuchung — eine abgelehnte Fahrt zählt für
nichts, auch nicht für Charakter-Level oder Form-Stufe.

**Kein Alters-Sonderfall fürs Coaching nötig:** Dass alte Fahrten den *aktuellen Körperzustand*
nicht verfälschen, regelt der PMC von selbst — Ermüdung zerfällt mit τ=7 d, Form mit τ=42 d
(`core/pmc.py`). Eine harte „zählt nicht"-Regel wäre schlechter: Sie spränge, wo die Physiologie
gleitet. Die Quest-Engine entscheidet ohnehin über die zerfallene Last.

**OFFEN (vor Release zu klären):** Die harte Ablehnung sperrt Wiedereinsteiger aus — wer seit sechs
Wochen nicht gefahren ist, kann sich nicht einstufen lassen, bevor er einmal frisch fährt. Nils'
ursprüngliche Idee sah dafür eine Ausnahme für die **ersten 3 Fahrten** (Aufnahmeprüfung, §7) vor.
Zu entscheiden: Ausnahme beim Onboarding — oder ist „fahr einmal, dann reden wir" die ehrlichere
Aufnahmeprüfung?

---

## 16. Datenqualität, Transparenz & Nutzerbildung

**Ein Modell, zwei Eingabe-Qualitäten (NICHT zwei Modelle).** Es gibt nur *eine* Physik (§8) — der
Nutzer füttert sie nur besser oder schlechter. Wichtig fürs Framing: nie als „zwei Wahrheiten"
darstellen, sondern als eine Berechnung mit mehr oder weniger präzisen Eingaben.

**Progressive, optionale Datenerfassung (kein Pflicht-Formular beim Start).** Genauere Angaben
verengen den Fehler, aber unterschiedlich stark:

| Angabe | Hebel | Anmerkung |
|--------|-------|-----------|
| **Gewicht** (Fahrer + Rad + Gepäck) | **größter** | Steckt in Steigungs- *und* Rollterm, linear. → **Pflichtfeld.** |
| **Reifen + Druck + Untergrund** | groß (v. a. Gravel) | Crr von „Kategorie" auf „ziemlich genau". Reifen-Rollwiderstände sind dokumentiert. |
| **Körpergröße + Sitzposition** | mittel | schärft CdA (Stirnfläche). |
| **Alter** | **null fürs Leistungsmodell** | zählt NUR für die Einstufung (Age-Grading §6), nicht für die Watt. Nicht verwechseln. |
| **Rahmenmaterial/-form** | vernachlässigbar | verschwindet neben Position & Wind. Nice-to-have. |

Start mit dem Minimum (Gewicht + Radtyp → Kategorie-Annahmen, funktioniert sofort). Weitere Angaben
optional, thematisch als **Ausrüstung** verpackt: *„Trage deine Reifen ein, um deine Werte zu
schärfen."* Genauigkeit = verdienbare Tiefe, nie Hürde. Ein genauer Nutzer bekommt eine ehrlich
bessere Schätzung; ein fauler eine brauchbare.

**Datenqualitäts-Stufe als sichtbares Bronze/Silber/Gold** (statt nackter „±15 %"-Fehleranzeige, die
Vertrauen untergräbt). Bronze = Gewicht + Radtyp (Standardwerte). Gold = Reifen, Position, Sensor.
Nutzer sieht seine Stufe + was das nächste Upgrade bringt → transparent *und* motivierend.
Standardwerte müssen **einsehbar** sein (nicht versteckt), damit der Nutzer versteht, womit gerechnet
wird.

**Transparenz in BEIDE Richtungen (ehrlich bleiben).** Nicht nur „mehr Daten = besser", sondern auch
offen: Selbst Gold stößt an Grenzen, die GPS-only strukturell nicht sieht — **Windschatten/Gruppe**,
reale Tagesform. Näherungen drücken den Fehler evtl. von ±15–20 % auf ~±10–12 %, aber die
Restunschärfe bleibt strukturell. Nur ein Powermeter erreicht ±2 %. Diese Ehrlichkeit ist Teil des
Produktversprechens, kein Kleingedrucktes. **Wind** ist seit 07.10.2026 keine dieser Lücken mehr —
s. §20 Wind-Korrektur.

**Gewicht bleibt nicht automatisch aktuell — gebaut (07.10.2026):** Der größte Hebel der Tabelle oben
veraltet lautlos über Monate (Gewichtsänderungen verzerren die Watt-Schätzung leise, ohne dass der
Nutzer es merkt). Statt eines Pflicht-Quest-Gates (verworfen — §4 "Gesundes Coaching ist Pflicht"
verbietet Zwang rund um ein körperbild-sensibles Thema wie Wiegen) eine sanfte, überspringbare
Erinnerung: `core/checkin.weight_checkin_due()` (reine Datums-Arithmetik, Standard-Intervall
~28 Tage, `User.rider_weight_updated_at`) markiert eine fällige Bestätigung; das Frontend zeigt ein
wegklickbares Band (`WeightCheckinBanner.tsx`, kommt bei fälliger Bestätigung pro Sitzung wieder,
kein endgültiges Verschwinden). JEDES Speichern im Profil-Formular zählt als Bestätigung — auch ohne
geänderte Zahl ("ja, stimmt noch"). Belohnung bewusst **Gold statt XP**: der erste echte
Verdienst-Weg für Gold im Spiel (bisher nur Admin-Vergabe/Ausgeben, §11) — XP ist strikt an „echtes
Fahren" gebunden (§5), ein Check-in hat damit nichts zu tun.

**Boden nass/trocken über Niederschlags-API:** technisch machbar (Open-Meteo liefert historischen
Regen, dieselbe API wie Wind). Aber *kleine* Korrektur: Effekt physikalisch moderat, und „es regnete
um 14 Uhr" ≠ „Boden war während der Fahrt nass" (Trocknung streut). → Nur mitnehmen, *wenn* die
Wetter-API ohnehin für Wind gebaut wird (kostet dann fast nichts extra). Kein eigenes großes Feature.

**Fahrrad-Wiki / Nutzerbildung (strategisch, nicht nur „nice"):** Fachjargon (FTP, Zone 2, Crr,
Schwelle) ist genau die Barriere, die Einsteiger von strukturiertem Training fernhält — eine
zugängliche Wiki senkt exakt die Hürde, die die ganze App senken will. *Sie bedient den Keil, sie
schmückt ihn nicht.* Umsetzung gestaffelt:
- **V1 (billig, sofort nützlich):** jeder Fachbegriff in der Oberfläche bekommt ein antippbares
  Info-Feld mit 2-Satz-Erklärung. Kontextnah statt Enzyklopädie.
- **V2+ (Content-Projekt, kein Code-Projekt):** ausgebaute Wiki mit gängigen Fachbegriffen, „was
  bringt mir welche Dateneingabe", Trainingsgrundlagen. Wächst organisch aus den Info-Feldern.
  Später ggf. community-gepflegt (passt zum Social-Layer).

---

## 17. Tech-Stack & Architektur

**Entscheidung (begründet, kippbar):**
- **Backend: Python + FastAPI.** Moat ist numerisch/geografisch; Python-Ökosystem hier führend:
  `fitdecode`/`fitparse` (FIT), `gpxpy` (GPX), `shapely`/`numpy` (Geo + Physik). User kennt Python
  bereits → weniger Reibung mit Claude Code. FastAPI: modern, getippt, async, gut dokumentiert.
- **Datenbank: SQLite** *(revidiert am 11.11.2026, ursprünglich PostgreSQL + PostGIS)*. Der
  Geo-Join „Track gegen OSM-Untergrund" ist in `core/surfaces.py` in reinem Python gelöst — PostGIS
  wurde nie gebraucht. Für die Nutzerzahlen auf einem 1-GB-Pi genügt SQLite, eine Datei ist trivial
  zu sichern, und ein Datenbank-Server kostete nur RAM. Eine DB für alles (Nutzer, Fahrten,
  Charakter-Zustand, Quests). Über SQLAlchemy/Alembic bliebe ein späterer Umzug möglich, wenn viele
  gleichzeitige Schreibzugriffe es je verlangen.
- **Frontend: Vite + React + TypeScript** (SPA, spricht per API mit FastAPI). Bewusst *nicht*
  Next.js (Server-Features unnötig, da Backend = FastAPI). Loveable Momente sind visuell (Spiegel,
  wachsende Figur, Balken, Aufstieg-Dopamin) → braucht echte interaktive UI.
- **Ehrlicher Preis:** zwei Sprachen (Python + TS). Alternative (alles-Python mit HTMX+Jinja) wäre
  schneller/einsprachig, aber die reichen animierten UI-Momente — der Verkaufspunkt — sind damit
  schwerer. Für *dieses* Produkt ist der Zwei-Sprachen-Preis es wert.

**Architektur-Prinzip (wichtiger als der Stack):**
> **Domänen-Kern als reines, getestetes Python-Modul** — getrennt von Web & DB. Effort-Scoring,
> Trainingslast, Quest-Engine als saubere Funktionen (Fahrt rein → Zahlen raus), die nichts von
> FastAPI oder der Datenbank wissen. Gründe: (1) Es ist der Moat → muss der bestgetestete Teil sein
> (Unit-Tests: „diese Fahrt → dieser TSS"). (2) Klar abgegrenzte, getippte Funktionen mit Tests
> sind das ideale Futter für Claude Code — weit weniger fehleranfällig als Feature-quer-durch-alle-
> Schichten.

**Umgebung (Windows-User):** Entwicklung **in WSL2** (Python läuft dort reibungsloser, spart
Windows-Pfad-/Treiber-Kämpfe). Datenbank lokal wie produktiv: eine SQLite-Datei.

**Deployment:** MLP → PaaS (Railway/Render). Später ggf. Hetzner-VPS (DE-Rechenzentrum, günstig, gute
Latenz aus Brandenburg) mit Docker. V1-Sorge, nicht Tag 1.

**Transaktionale Mails — gebaut (08.10.2026):** Registrierung, E-Mail-Verifizierung und
Passwort-Zurücksetzen liefen bis hierhin als bewusste Stubs (kein SMTP-Weg ohne echte Domain).
Mit saddlequest.de verifiziert, versendet `adapters/mail.py` über Resend (EU/Irland, in Resends
Dashboard konfiguriert — kein API-Parameter). Einmalige, befristete Tokens
(`EmailVerificationToken` 48 h, `PasswordResetToken` 1 h, Einlösen = Zeile löschen, gleiches
Muster wie `AuthSession`). Verifizierung blockiert **nichts** — kein Login-/Registrierungs-Gate,
reine Anzeige + „Mail erneut senden". Ein toter Mail-Versand (kein Key, Netzfehler) darf nie ein
Konto blockieren — wird nur geloggt, nie geworfen. Dazu „Nutzername vergessen" (kein Token, reine
Info-Mail, Spam-Bremse über einen Abkühl-Zeitstempel statt Ablauf) — und die Reset-Mail nennt den
Nutzernamen gleich mit, da die Adresse dort ohnehin schon bestätigt ist.

**Pflicht-Verifizierung — gebaut (08.10.2026):** Nutzerentscheidung, nachdem Resend lief: NEUE
Konten müssen ihre E-Mail bestätigen, um die App zu nutzen (`api/routes/common.get_current_user` sperrt
fast jede Route mit 403 `email_verification_required`, Ausnahme nur eine kleine Liste — u. a. erneut
Mail anfordern, abmelden, die eigene Adresse korrigieren). Bleibt ein Konto länger als
`db/cleanup.VERIFY_GRACE_DAYS` (7 Tage) unbestätigt, löscht ein täglicher Job
(`deploy/cleanup-unverified.sh`, s. `deploy/EMAIL-VERIFICATION-CLEANUP.md`) es automatisch, samt
aller Fahrten. **„Alte haben Glück":** Bestandskonten von vor diesem Rollout sind per Migration
dauerhaft `verification_exempt` — gesperrt UND gelöscht werden ausschließlich Konten, die danach
entstehen. Bewusst UNABHÄNGIG von `email_verified_at` (das ein späterer E-Mail-Wechsel zurücksetzen
darf, ohne ein Bestandskonto zu sperren) — zwei getrennte Felder statt eines überladenen.

**Impressum (`/impressum`) — Stand 08.10.2026:** Name (Nils Engel) und Kontakt-Mail
(contact@saddlequest.de) stehen mit echten Daten, kein Platzhalter mehr. Telefon wurde bewusst ganz
gestrichen (E-Mail allein reicht als schnelle elektronische Kontaktaufnahme, § 5 DDG). Offen bleibt
NUR die Anschrift — auf der Seite selbst als „TBA" markiert, kein öffentlicher Hinweis-Banner mehr
(Nutzerentscheidung: die Seite soll fertig wirken, nicht wie eine Baustelle). Wichtig, nicht
missverstehen: Gewinnabsicht spielt für die Impressumspflicht KEINE Rolle — „geschäftsmäßig" (§ 5
DDG) heißt „nachhaltig betrieben", nicht „kostenpflichtig". Die Privatadresse soll nicht öffentlich
stehen; eine ladungsfähige Alternative (virtuelle Geschäftsadresse/Impressums-Service) ist in Arbeit,
ersetzt dann `legal.openAddress` im Frontend.

Rein als Merkzettel, da die Seite selbst keine Mängelliste mehr zeigen soll — was vor einem
wirklich sauberen Impressum/Datenschutz noch fehlt:
- Ladungsfähige Anschrift einrichten (aktuell TBA)
- Rechtsgrundlagen je Verarbeitung (Art. 6 DSGVO) und Speicherfristen
- Auftragsverarbeiter und Hosting benennen
- Hinweis auf das Beschwerderecht bei der Aufsichtsbehörde samt Zuständigkeit
- Gesundheitsbezug prüfen: Herzfrequenz kann als Gesundheitsdatum gelten (Art. 9)
- Beides (Impressum + Datenschutz) von jemandem gegenlesen lassen, der Rechtsberatung erbringen darf

---

## 18. MLP-Scope (Minimum **Loveable** Product)

Nicht „das Kleinste, das funktioniert", sondern „das Kleinste, das man **liebt**". V1 muss den
**Spiegel-Moment** liefern: echte Fahrt rein → sichtbares Wachstum einer Figur, die *dich* zeigt.

**Größter Scope-Sparer:** V1 baut **keinen eigenen GPS-Tracker.** Fahrten werden *importiert*
(Garmin, FIT/GPX). Spart die halbe Entwicklung (Aufzeichnung, Akku, Kartenrendering, Offline) →
V1 web-first baubar. Die App ist die Spiel-/Coaching-Schicht *obendrauf*.

**V1 muss zwingend können (loveable Kern):**
- Import aus 1–2 Quellen (Garmin + FIT/GPX). Strava nicht zuerst.
- Aufnahmeprüfung: 3 Fahrten → Form-Einstufung (aus Spitzen) + persönliche Schwelle.
- Effort-Scoring: GPS-only-Formel + „Wie hart war's?"-RPE-Frage.
- Zwei Achsen sichtbar: Charakter-Level + Form-Stufe mit Unterstufen & Balken.
- Der Spiegel: Figur, die auto-skillt in die 3 Trees, + Fokus-Deklaration.
- Adaptive Tages-Quests + eine Wochen-Konsistenz-Quest, inkl. Übertrainings-Bremse (Gate 1).
- Grund-Belohnung: XP, Skillpunkte, Handvoll *verdienbarer* Kosmetik.
- Untergrund-Erkennung (OSM) — die *eine* echte technische Arbeit in V1, weil sie den Gravel-Keil einlöst.

**Bewusst vertagt (V2+):**
- Social-/Gilden-/Raid-Layer (größter vertagter Brocken → V1 lehnt sich auf Fitness + Story als Kleber).
- Wind-Korrektur-API.
- Volle Story-Kampagnen (V1: höchstens leichter roter Faden).
- Loot-Truhen, Marketplace, bezahlte Kosmetik (Monetarisierung nach bewiesener Bindung, nie davor).
- Mehrere Bikes im Stall (V1: ein Bike).

**Der Loveable-Test (erste Woche muss magisch sein):**
3 Fahrten importieren → *„Du wurdest als Wanderer II eingestuft"* → zum ersten Mal die eigene Figur
sehen (spiegelt eigene Berge/Ausdauer) → erste Quest, persönlich & machbar → abschließen → Figur
wächst sichtbar. Sitzt dieser 7-Tage-Bogen, gibt es ein Produkt. Wenn nicht, hilft kein Feature.

---

## 19. Bau-Reihenfolge mit Claude Code

Wichtiger als der Stack. Nicht bei der Oberfläche anfangen:

1. **Domänen-Kern:** FIT/GPX rein → Effort-Score raus, **mit Unit-Tests.** Kein Web, keine DB.
2. **OSM-Untergrund-Abgleich** (der eine harte Brocken; MLP-pragmatisch mit regionalem Extrakt oder
   Overpass, Ergebnisse cachen).
3. **DB + FastAPI drumherum**, die den Kern aufrufen.
4. **React-Oberfläche zuletzt** — Spiegel gegen echte, schon funktionierende Daten bauen.

Nach jedem Schritt etwas Lauffähiges & Testbares. Bei Quests gilt: lieber **ein** Quest-Typ, der
sich wie echtes Coaching anfühlt, als zehn wie eine Checkliste. **Der Moat ist Tiefe, nicht Breite.**

---

## 20. Zukunftspläne (V2 und darüber hinaus)

- **Social-Layer:** Gilden mit Chat; **asynchrone Raid-Bosse** (Community erklimmt zusammen X
  Höhenmeter/Woche), wobei jeder Beitrag *relativ zum eigenen Level* skaliert (harte Einsteiger-
  Einheit zählt wie lockere Profi-Einheit) → verstärkt den Inklusions-Keil. Ligen-Leaderboards
  gleich-gegen-gleich statt absolut.
  - **Schritt 1 gebaut (2026-09):** Freundes-Graph + teilbarer Freundes-Code. Privacy-first (§3):
    KEIN durchsuchbares Nutzer-Verzeichnis — man findet einander nur über den eigenen, rotier-/
    widerrufbaren Code (`SQ-XXXX-XXXX`, Text oder QR), und Freundschaft ist immer beidseitig gewollt
    (Anfrage → Bestätigung). Kern `core/social.py` (Code erzeugen/deuten), Tabelle `friendships`
    (eine Zeile je Paar, pending/accepted), `users.friend_code`; API unter `/me/friend-code` und
    `/me/friends*`; Seite `/freunde`. Fremd-Statistiken zeigt die Freundesliste bewusst noch NICHT.
  - **Schritt 2 gebaut (2026-09):** abgestufte, opt-in Statistik-Sichtbarkeit unter bestätigten
    Freunden. Pro Kategorie ein Schalter (`users.stats_visibility`, Kern `core/social`):
    Profil (Level/Form-Stufe), Aktivität (Woche + Serie), Erkundung, Abzeichen, Form/Kapazität
    (FTP/W-kg). Default „Spiel-Ich an, Watt aus". Sichtbar wird immer nur, was der ANDERE
    freigegeben hat (`GET /me/friends/{id}/stats`, nur bei bestätigter Freundschaft; sonst 404).
    UI: Freundesliste oben, Klick auf einen Freund → eigene **Profilseite** (`/freunde/:id`,
    Avatar + Werte in Symbol-Kacheln); eigener Bereich „Was sehen meine Freunde?" darunter.
  - **Schritt 3 gebaut (2026-09):** geplante gemeinsame Ausfahrten (Treffpunkt + Termin + Zusagen).
    Zwei Sichtbarkeiten (§3): **öffentlich** = über die grobe Region auffindbar, in der ein Sucher
    gerade ist (`planned_rides.region_x/y` bei core/social.REGION_ZOOM=11, 3×3-Umgebung; NIE über die
    exakte Position, die eigene Position wird nie an andere gesendet); **privat** = nur eingeladene
    Freunde (unsichtbar für alle anderen → 404). Treffpunkt setzt der Organisator (öffentlicher Ort);
    eingeladen werden können nur bestätigte Freunde. Tabellen `planned_rides` + `ride_participants`
    (invited/joined); API `/me/planned-rides*` (create, discover, join, leave, delete); Seite
    `/ausfahrten` (In der Nähe / Einladungen / Meine + Anlege-Formular mit Ortssuche). Route/GPX am
    Ride bewusst noch offen (Routen-Engine später einklinkbar).
  - **Nächste Schritte (offen):** (4) kooperative Ziele (asynchroner Raid-Boss, relativ skaliert);
    optionale Verfeinerungen an Rides (Route/GPX anhängen; exakter Treffpunkt erst nach Zusage).
- **Wind-Korrektur** (Open-Meteo) für präziseren Luftwiderstand — ***gebaut (07.10.2026)***:
  `core/weather.segment_headwind_mps` liefert die Gegenwind-Komponente je Segment (dieselbe
  Peilung+cos(Δ)-Rechnung wie die Gegenwind-Achievements), `core/physics.estimate_power_w` nimmt sie
  optional entgegen und rechnet mit der vorzeichenbehafteten scheinbaren Windgeschwindigkeit
  (v_Luft·|v_Luft|·v statt v³ — ein starker Rückenwind schiebt dann korrekt an, statt nur „weniger zu
  bremsen"). Nur für die Physik-Schätzung aktiv (Powermeter braucht keine zweite Korrektur); ohne
  Wetterdaten (Abruf fehlgeschlagen/`use_weather=false`) bleibt v_Luft = v, die alte Formel exakt
  reproduziert — keine stille Verschiebung bestehender Werte.
- **Volle Story-Kampagnen** mit saisonalen Inhalten, Regionen zum „Erobern" = echte Trainingsblöcke.
- **Mehrere Bikes im Stall** + tiefere Bike-Individualisierung.
- **Monetarisierung** (nach bewiesener Bindung): direkt sichtbare Kosmetik, ggf. Premium-Coaching-
  Tiefe. Nie Pay-to-Win, nie Zufalls-Kauf-Truhen.
- **Mobile App mit nativem Tracking** (falls Signal da ist): eigene Aufzeichnung als Ergänzung zum
  Import — aber nur, wenn der Import-First-Ansatz seine Grenzen zeigt.
- **Strava-Anbindung** erneut prüfen, sobald API-Lage/Reichweite es rechtfertigt.
- **HRV-/Erholungsdaten** für präziseres Bereitschafts-Gating (Gate 1).
- **Rennrad-Welle-2-Erzählung** aktiv ausrollen, sobald der Gravel-Brückenkopf steht.
- **Radreise-/Touring-Kartenebene (Skandinavien)** — *offen, noch nicht begonnen (2026-08)*.
  Eigener Reise-Bereich, der bisher nirgends gebündelte Datenpunkte zusammenführt: **Radverbot**
  (OSM `motorway`/`trunk` + `bicycle=no`, Mittelleitplanke), **Wildcamping/Allemansrätten** —
  bewusst als **Restriktions-Layer** (Reservate mit Zeltverbot + bekannte Spots, NICHT „erlaubte
  Punkte", weil Allemansrätten default-erlaubt-außer-Ausnahme ist), **Infrastruktur** (vindskydd,
  dass, Feuerstellen, Parkplätze, Wasser, Nachschub, Fähren, Radläden, Bahnhöfe), **offizielle
  Radfernwege** (OSM `route=bicycle`/`ncn`/`rcn`, z. B. Kattegattleden; später Trafikverket
  „beslutade cykelleder"). Quelle **OSM/Overpass first** (nutzt den vorhandenen
  `adapters/overpass.py` + Kachel-Primitive + MapLibre-Layer), NVDB/Naturvårdsverket als amtliches
  Upgrade. **Einschätzung (Claude, zur Abnahme):** eigener „bounded context" (`touring/`) im selben
  Repo/Deployment — NICHT ins Trainings-Spiel verweben (andere Nutzer-Absicht; Rechts-/Haftungs-
  fläche kapseln, §3). Klar als **„Hinweis, keine Rechtsauskunft"** labeln. Einstieg: Testregion
  Småland um das Naturreservat **Stora Fly**, nur der Radverbots-Layer (Pipeline → GeoJSON → ein
  umschaltbarer Layer). Offene Fragen: eigener Bereich vs. separates Repo; Umfang der Datenebenen.

---

## 21. Offene Entscheidungen / To-Decide

- Finale Namen: Stufen, Währung („Proviant"?), Trees. (App-Titel = Saddlequest, Marke/Domain noch
  final zu prüfen — siehe Kopfzeile.)
- Feinjustierung der W/kg-Bänder & Age-Grading-Kurve mit echten Nutzerdaten (Basis-Startwerte stehen
  in §6; perzentilbasierte Umstellung später) + exakte Grenzen der 18 Unterstufen.
- Feinjustierung Crr/CdA mit echten Fahrten (Startwerte-Tabelle steht in §8).
- Glättungs-/Fenster-Parameter fürs Effort-Scoring (Ausreißer, Auto-Pause).
- OSM-Bezug für V1: regionaler Extrakt vs. Overpass-Live + Cache.
- Go-to-Market: erste 100 Gravel-Nutzer (Brückenkopf) — Kanäle noch offen.
- Genaues Monetarisierungsmodell (Free-Tier-Grenzen, was Premium umfasst).

---

*Ende PROJECT.md — lebendes Dokument, wächst mit dem Projekt. Prinzipien (§3) sind stabil;
alles andere ist iterierbar.*
