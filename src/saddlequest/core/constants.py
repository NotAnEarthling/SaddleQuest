"""Zentrale, tunebare Modell-Konstanten des Domänen-Kerns.

Alle Werte sind fundierte STARTWERTE aus PROJECT.md §8, keine Endwahrheiten —
Feinjustierung mit echten Fahrten ist ausdrücklich vorgesehen (PROJECT.md §21).
Bei GPS-only steckt ohnehin ±15–20 % Unschärfe drin; Nachkomma-Genauigkeit
wäre Scheingenauigkeit.
"""

from __future__ import annotations

from enum import Enum

# --- Physikalische Konstanten (PROJECT.md §8) ---------------------------------

#: Erdbeschleunigung [m/s²]
GRAVITY_MPS2 = 9.81

#: Luftdichte [kg/m³] — Meereshöhe, 15 °C. Später aus Wetter/Höhe verfeinerbar.
AIR_DENSITY_KGPM3 = 1.225


# --- Radtyp & Untergrund -------------------------------------------------------


class BikeType(Enum):
    """Radtyp aus dem Profil (PROJECT.md §13). E-Varianten folgen später (eigene Liga)."""

    ROAD = "road"
    GRAVEL = "gravel"
    MTB = "mtb"


class Surface(Enum):
    """Untergrundklasse. Kommt später je Abschnitt aus OSM (surface-Tag, PROJECT.md §8)."""

    ASPHALT = "asphalt"
    GRAVEL_COMPACTED = "gravel_compacted"  # Schotter / compacted
    GRAVEL_ROUGH = "gravel_rough"  # grob / dirt
    TRAIL = "trail"


# --- Rollwiderstand Crr (PROJECT.md §8, Startwerte-Tabelle) --------------------
# Tabellen-Ranges → hier jeweils die Mitte als Default. Der Untergrund-abhängige
# Crr ist genau der Mechanismus, der den Gravel-Vorteil einlöst (§8 Korrektur 1).

CRR_DEFAULTS: dict[Surface, float] = {
    Surface.ASPHALT: 0.005,  # Rennrad auf Asphalt: ~0,005
    Surface.GRAVEL_COMPACTED: 0.016,  # Tabelle: 0,012–0,020
    Surface.GRAVEL_ROUGH: 0.0275,  # Tabelle: 0,020–0,035
    Surface.TRAIL: 0.020,  # Tabelle (MTB, Trail): 0,015–0,025
}


# --- Luftwiderstandsfläche CdA [m²] (PROJECT.md §8) ---------------------------

CDA_DEFAULTS: dict[BikeType, float] = {
    BikeType.ROAD: 0.35,  # Oberlenker; Unterlenker wäre ~0,30
    BikeType.GRAVEL: 0.42,  # aufrechtere Position
    BikeType.MTB: 0.50,
}


# --- Robustheits-Parameter (PROJECT.md §8: GPS-Rauschen/Stopps; §21: tunebar) --

#: Zeitlücke zwischen zwei Punkten, ab der von Stopp/Auto-Pause ausgegangen
#: wird — das Segment wird mit 0 W bewertet statt Geschwindigkeit zu raten. [s]
MAX_SEGMENT_GAP_S = 15.0

#: Steigungs-Kappung gegen GPS-/Höhenrauschen bei sehr kurzen Segmenten
#: (30 % entspricht bereits extremem Rampen-Gelände). [Verhältnis Δh/Distanz]
MAX_ABS_GRADE = 0.30

#: Obergrenze plausibler GPS-abgeleiteter Geschwindigkeit [m/s] (~100 km/h).
#: Schnellere Segmente sind GPS-Artefakte („Teleport" nach Signalverlust)
#: und werden mit 0 W gewertet. Befund der Phase-B-Validierung mit echten
#: Komoot-1-Hz-Aufzeichnungen (Spitzen bis 10^11 W ohne diese Grenze).
MAX_PLAUSIBLE_SPEED_MPS = 28.0

#: Fenster zur Glättung GPS-abgeleiteter Geschwindigkeit [s]. 1-Hz-GPS hat
#: Positions-Jitter im Meterbereich; ungeglättet bläst der konvexe v³-Term
#: die Luftwiderstands-Leistung systematisch auf (§8: „Glättung + Spitzen
#: kappen"). Geräte-Geschwindigkeit aus FIT-Dateien bleibt ungeglättet.
SPEED_SMOOTHING_WINDOW_S = 5.0

#: Ausreißer-Erkennung für GPS-Segmente: Ein Segment gilt als Artefakt, wenn
#: sein Roh-Tempo das geglättete Tempo um mehr als Jitter-Toleranz plus
#: plausible Beschleunigung übersteigt → 0 W. Phase-B-Befund: Drift im Stand /
#: Einzelpunkt-Versatz bleibt unter der Teleport-Grenze, erzeugt aber
#: sekundenweise >2000-W-Spitzen.

#: Normales 1-Hz-Positionsrauschen [m/s] — Sprünge in dieser Höhe sind Jitter,
#: kein Ausreißer (werden vom Glättungsfenster weggemittelt).
SPEED_JITTER_TOLERANCE_MPS = 4.0

#: Maximal plausible echte Beschleunigung eines Radfahrers [m/s²].
MAX_PLAUSIBLE_ACCEL_MPS2 = 3.0


# --- Untergrund-Abgleich gegen OSM (PROJECT.md §8) -----------------------------

#: Maximaler Abstand Trackpunkt -> OSM-Weg [m], um den Untergrund zu übernehmen.
#: Muss GPS-Versatz (±10-15 m) plus OSM-Geometrie-Ungenauigkeit abdecken,
#: ohne parallel verlaufende Wege zu verwechseln.
MATCH_TOLERANCE_M = 25.0


# --- Aufnahmeprüfung / FTP-Schätzung (PROJECT.md §7) ---------------------------
# Einstufung nach den BESTEN Momenten (Kapazität), nicht nach dem Durchschnitt.

#: Kurzes Bestwert-Fenster [s] — beste 5-Minuten-Anstrengung.
BEST_EFFORT_SHORT_WINDOW_S = 300

#: Langes Bestwert-Fenster [s] — beste 20-Minuten-Anstrengung.
BEST_EFFORT_LONG_WINDOW_S = 1200

#: FTP ≈ 95 % der besten 20-Min-Leistung (Standard der Trainingslehre).
FTP_FROM_20MIN_FACTOR = 0.95

#: Fallback ohne 20-Min-Anstrengung: bewusst konservativ (5-Min-Leistung liegt
#: typischerweise bei 120–125 % der Schwelle → Faktor ~0,83; §7: lieber eine
#: Kerbe zu tief starten und früh befördern).
FTP_FROM_5MIN_FACTOR = 0.80


# --- Form-Stufen-Einstufung (PROJECT.md §6) ------------------------------------


class Sex(Enum):
    """Fürs Age-/Sex-Grading der Einstufung (beim Onboarding abgefragt, §6)."""

    MALE = "male"
    FEMALE = "female"


#: Obergrenzen der Form-Stufen [W/kg an der Schwelle, age-graded], §6-Tabellen.
#: 5 Grenzen trennen 6 Stufen (Neuling < erste Grenze, Legende > letzte).
#: Frauen-Bänder ~15 % niedriger (physiologisch begründet). Startwerte —
#: perzentilbasierte Feinjustierung mit echten Nutzerdaten später (§21).
FORM_STUFE_UPPER_BOUNDS_WKG: dict[Sex, tuple[float, float, float, float, float]] = {
    Sex.MALE: (2.5, 3.1, 3.7, 4.3, 5.1),
    Sex.FEMALE: (2.1, 2.6, 3.1, 3.7, 4.3),
}

#: Age-Grading-Kurve (§6): (Mindestalter, Faktor), aufsteigend.
#: Referenz 20–34 Jahre = 1,00; Prinzip wie Masters-Leichtathletik.
AGE_GRADING_FACTORS: tuple[tuple[int, float], ...] = (
    (0, 0.98),  # < 20
    (20, 1.00),
    (35, 1.02),
    (40, 1.05),
    (45, 1.08),
    (50, 1.12),
    (55, 1.16),
    (60, 1.21),
    (65, 1.27),
)


# --- Quest-Engine: Gate-Schwellwerte (PROJECT.md §9, tunebar) -------------------

#: Ab diesem Tages-Effort-Score gilt ein Tag als „hart" (Referenz: 1 h an der
#: Schwelle = 100). Steuert Gate 1 (zwei harte Tage) und Gate 2 (80/20).
HARD_DAY_SCORE = 80.0

#: Frische („Mana"), unter der harte Quests HART gesperrt werden (Gate 1 —
#: die Übertrainings-Bremse aus §14, erzwingt Rast). Einheit wie der Effort-Score.
FRESHNESS_BLOCK_THRESHOLD = -10.0

#: Mana-Anteil (0..1), ab dem ein BOSS angeboten wird (weiche Bereitschafts-
#: Bremse, §9). Darunter gibt es Grundlage statt Intervalle — nicht als erzwungene
#: Rast (das macht Gate 1 tiefer unten), sondern als „heute noch nicht frisch
#: genug für den harten Slot". 0,5 = neutrale Frische (Ermüdung = Form): erst wenn
#: du netto ausgeruht bist, kommt der Boss. Der springende Punkt ist, dass GENAU
#: DIESE Kennzahl auch der Spiegel als Mana zeigt (core/pmc.mana_share) — so können
#: „Mana 16 %" und ein angebotener Boss nie mehr nebeneinanderstehen (am echten
#: Account bemerkt, 09.08.2026). Bewusst relativ zur eigenen Form (§3), tunebar.
BOSS_MANA_FLOOR = 0.5

#: Ziel-Härteanteil der Trainingstage (~80 % locker / 20 % hart, Gate 2).
HARD_SHARE_TARGET = 0.2

# --- Wochenvorschau (core/week_plan) -----------------------------------------

#: Geschätzte Last einer lockeren Stunde [Effort-Score/h] für die Simulation der
#: Folgetage. TSS-Logik: Stunden × IF² × 100; Zone 2 ≈ IF 0,65 → 0,65² × 100 ≈ 42.
#: Nur für die Vorschau, nie für XP oder Form (die kommen aus echten Fahrten).
PLAN_EASY_LOAD_PER_HOUR = 42.0

#: Ein- und Ausfahren um eine Intervall-Einheit [min] (je ~15 min), fürs Soll der
#: Woche. Der Boss selbst = Intervalle + gleich lange Pausen.
PLAN_HARD_SESSION_EXTRA_MIN = 30

#: Typische Dauer einer Sprint-Einheit [min]: die Antritte sind kurz, die Fahrt
#: drumherum (Einrollen, ≥ 4 min Pausen, Ausrollen) macht die Zeit aus.
PLAN_SPRINT_SESSION_MIN = 60

#: Mindest-Historie [Tage], bevor der Frische-Gate greift. Die Kennzahlen
#: starten bei 0/0 — in den ersten Wochen ist die Frische strukturell negativ
#: und bedeutungslos (klassisches PMC-Verhalten). Bis dahin schützen die
#: einfachen Regeln (zwei harte Tage, gestern hart).
MIN_FRESHNESS_GATE_HISTORY_DAYS = 14

#: Fahrten der Aufnahmeprüfung, bevor eingestuft wird (§7 wörtlich: „Die
#: Aufnahmeprüfung = die ersten 3 Fahrten"). Eine einzelne Fahrt liest das
#: Tagestempo, nicht die Kapazität: Wer die erste gemütlich rollt, würde zu
#: tief gestuft, wer sich zerlegt, zu hoch. Drei Fahrten lesen die besten
#: Momente über mehrere Tage — die Grundlage für §7 „konservativ einstufen,
#: schnell befördern". Betrifft NUR die Form-Stufe: XP, Level und Skills
#: laufen ab der ersten Fahrt (§5 „Charakter-Level startet für ALLE bei 1").
ONBOARDING_RIDES = 3


# --- Charakter-Level & XP (PROJECT.md §5/§11/§14) --------------------------------
# Die permanente Stolz-Achse: wächst nur, sinkt nie. XP kommen ausschließlich
# aus echtem Fahren (Verdienst-Ökonomie, §11) — 1 XP = 1 Effort-Score-Punkt,
# damit die Belohnung automatisch das Anti-KOM-Prinzip erbt (§3.1).

#: Tages-XP-Cap (§14, Übertrainings-Bremse): mehr als ~2 Schwellen-Stunden
#: Belastung an einem Tag bringen keine weiteren XP. Bewusst hoch genug für
#: eine lange, gesunde Tagestour; bremst nur das „noch eine Einheit"-Farmen.
DAILY_XP_CAP = 200.0

#: Aktivitäts-Score je Stunde Bewegungszeit für E-Bikes ohne Powermeter/HF
#: (§13 „eigene Liga"). Der Motor macht eine Fitness-/Watt-Aussage unmöglich —
#: die Zeit im Sattel ist aber echtes Tun und speist die Stolz-Achse (§5 Level).
#: Bewusst moderat (grob wie eine lockere Muskelstunde ~30), damit ehrlich und
#: nicht über den Tages-Cap hinaus farmbar. Startwert, tunebar (§21).
EBIKE_ACTIVITY_SCORE_PER_HOUR = 30.0

#: Level-Kurve: kumulierte XP, um Level L zu erreichen =
#: XP_LEVEL_BASE · (L−1)^XP_LEVEL_EXPONENT. Level 2 nach einer soliden Fahrt
#: (~100 XP, früher Dopamin-Moment), Level 10 nach ~2700 XP (~2–3 Monate
#: regelmäßigen Fahrens). Startwerte, tunebar mit echten Nutzerdaten (§21).
XP_LEVEL_BASE = 100.0
XP_LEVEL_EXPONENT = 1.5


# --- Sensor-Daten (PROJECT.md §15) ------------------------------------------------
# Kein Sensor-Pairing — nur lesen, was die Datei enthält. Ein Powermeter ist
# der Goldstandard (±2 % statt ±15–20 % GPS-Schätzung) und ersetzt dann die
# Physik-Schätzung komplett.

#: Mindestanteil der Trackpunkte mit Power-Wert, damit die aufgezeichnete
#: Serie als Score-Quelle gilt — vereinzelte Werte (defekter Sensor,
#: Fremd-Export) sollen die Physik-Schätzung nicht verdrängen.
POWER_COVERAGE_MIN = 0.8

#: Dasselbe für Herzfrequenz (§15 Stufe 1): erst ab dieser Abdeckung gilt die
#: HF-Aufzeichnung als belastbare Quelle für die innere Last (hrTSS).
HR_COVERAGE_MIN = 0.8

#: Schwellen-HF (LTHR) aus der besten 20-Min-HF-Anstrengung (§15/§7-Analogie).
#: Die beste 20-Min-Herzfrequenz liegt leicht über der 1-h-Schwellen-HF;
#: Faktor als Startwert (§21), tunebar mit echten Nutzerdaten.
LTHR_FROM_20MIN_FACTOR = 0.97


# --- Trainingszonen für Zonen-Quests (PROJECT.md §10 „verifizierbar", §15) ------
# Echte Zonenprüfung NUR mit Messdaten (Powermeter oder Puls) — Entscheidung des
# Nutzers 18.12.2026: Eine reine GPS-Physik-Schätzung ist für Zonen zu unscharf,
# GPS-Fahrten erfüllen die Quest weiter über die Näherung (Dauer + nicht hart),
# werden aber als „geschätzt" gekennzeichnet. Die Schwellen (FTP/LTHR) stammen
# aus der Aufnahmeprüfung — vor der Einstufung gibt es keine Zonen-Quests.

#: Zone 2 nach Leistung (Coggan-Zonen: „Endurance" 56–75 % FTP).
ZONE2_POWER_BAND = (0.56, 0.75)

#: Zone 2 nach Herzfrequenz (Friel-Radzonen: Z2 81–89 % der Schwellen-HF LTHR).
ZONE2_HR_BAND = (0.81, 0.89)

#: Glättung der Leistung vor der Zonenzuordnung [s] — wie beim NP-Fenster (30 s):
#: Einzelne Tritt-Spitzen und kurze Rollphasen sollen die Zone nicht zerreißen.
#: Puls ist von sich aus träge und wird nicht geglättet.
ZONE_POWER_SMOOTHING_S = 30

#: Längere Lücken zwischen zwei Messpunkten [s] gelten als Pause (Auto-Pause,
#: Ampel mit gestopptem Gerät) und zählen nicht als Zeit in einer Zone.
ZONE_MAX_GAP_S = 30

#: Anteil der geforderten Quest-Dauer, der WIRKLICH in Zone 2 liegen muss.
#: Ein echtes Grundlagen-Training hat Aufwärmen, Ampeln, Abfahrten — 100 % am
#: Stück wäre auf der Straße kaum machbar. STARTWERT (§21), tunebar.
ZONE2_REQUIRED_SHARE = 0.75

# --- RPE / Selbsteinschätzung (PROJECT.md §8) ------------------------------------
# „Wie hart war das?" (1–10) nach jeder Fahrt — validierte Session-RPE-Methode
# (Foster: Anstrengung × Dauer). Rettet das sensorfreie Szenario und wäscht
# den GPS-Schätzfehler (±15–20 %) über die Zeit raus.

#: Gültiger RPE-Bereich (CR10-Skala).
RPE_MIN = 1
RPE_MAX = 10

#: RPE-Wert, der „an der Schwelle" entspricht (CR10: 7 ≈ „sehr hart, ~1 h
#: haltbar"). Eicht die Session-RPE-Last auf die Effort-Score-Skala:
#: 60 min × RPE 7 ≙ 100 Punkte (1 Schwellen-Stunde).
RPE_THRESHOLD = 7.0

#: Mindestanzahl Fahrten mit RPE-Angabe UND GPS-Score, bevor der
#: Kalibrier-Faktor greift — vorher wäre es Rauschen, kein Signal.
CALIBRATION_MIN_RIDES = 3

#: Klammer für den Kalibrier-Faktor: GPS-only bleibt die Basis (±15–20 %
#: Unschärfe, §8) — RPE korrigiert innerhalb dieser Fehlergrenze, ersetzt
#: die Physik aber nicht.
CALIBRATION_CLAMP = (0.8, 1.2)


# --- Skill-Trees & Auto-Skilling (PROJECT.md §12) --------------------------------
# Punkte fließen automatisch in den Tree, in dem ECHTE Leistung erbracht wurde
# (Spiegel-Prinzip: man kann keine Climber-Punkte grinden, ohne zu klettern).


class SkillTree(Enum):
    """Die drei Start-Trees (§12): Bergziege / Sprinter / Ausdauer-Langstrecke."""

    CLIMBER = "climber"
    SPRINTER = "sprinter"
    ROULEUR = "rouleur"


#: Ab diesem Vielfachen der FTP zählt ein Moment als Sprint-/anaerobe Spitze
#: (Trainingslehre: >150 % FTP ≈ anaerobe Kapazität, nur sekundenweise haltbar).
SPRINT_INTENSITY_FACTOR = 1.5

#: Glättungsfenster für die Sprint-Erkennung [s] — kurz genug, dass 15-s-
#: Antritte sichtbar bleiben (das 30-s-NP-Fenster würde sie wegmitteln).
SPRINT_SMOOTHING_WINDOW_S = 5

#: Maximale Dauer eines Sprint-Laufs [s]: Bleibt die geglättete Leistung LÄNGER
#: am Stück über der Sprint-Schwelle, zählt der ganze Lauf NICHT als Sprint.
#: Zwei Gründe, ein Wert: (1) Trainingslehre — ein Sprint ist anaerobe
#: KURZ-Leistung; >150 % FTP länger als ~30 s zu halten ist keine Antritts-,
#: sondern Dauerarbeit. (2) Modell-Ehrlichkeit — die GPS-Physik kennt keinen
#: Wind (§8, V2); Rückenwind-Abschnitte erzeugen minutenlange Schein-Läufe
#: über der Schwelle. GEMESSEN an Nils' echten Fahrten (FTP 175 W, Schwelle
#: 262 W): Läufe von 46/39/29 s auf normalen Touren ohne einen bewussten
#: Sprint — eine Mindestdauer-Regel dagegen änderte fast nichts (12,1→11,5 %),
#: die Blips waren nie das Problem. Konservativ zur eigenen Leistung: lieber
#: zu wenig Sprinter-Punkte als erfundene (§7-Geist). Startwert (§21), mit
#: echten Powermeter-Sprints zu justieren.
SPRINT_MAX_RUN_S = 30

#: Totband für die Höhenmeter-Summierung [m]: Anstiege zählen erst, wenn sie
#: das typische GPS-Höhenrauschen übersteigen — sonst „klettert" jede flache
#: Fahrt Dutzende Phantom-Höhenmeter zusammen.
ASCENT_DEADBAND_M = 3.0


# --- Performance-Management (PROJECT.md §9) ------------------------------------

#: Zeitkonstante der Form/Fitness [Tage] — träger 42-Tage-Schnitt,
#: treibt die Form-Stufe (und liefert die Hysterese aus §6 gratis mit).
FITNESS_TIME_CONSTANT_DAYS = 42

#: Zeitkonstante der Ermüdung/Fatigue [Tage] — schneller 7-Tage-Schnitt.
FATIGUE_TIME_CONSTANT_DAYS = 7


# --- Sportart-Erkennung (PROJECT.md §3 „ehrlicher Spiegel", §7) ----------------
# Saddlequest verbucht Radfahrten. Eine Wanderung als Fahrt zu buchen bricht §3
# gleich zweifach: Sie frisst einen der drei Aufnahmeprüfungs-Slots (§7) und
# markiert zu Fuß begangenes Terrain dauerhaft als erkundet (§10 Typ 4).
#
# Es gibt KEIN Standard-Vokabular für die Sportart: FIT hat ein Enum-Feld, TCX
# ein Sport-Attribut, GPX gar nichts Genormtes — Komoot schreibt "racebike"/
# "mtb_easy", Strava "running" oder blanke Zahlen, Garmin wieder anders.
# Deshalb wird NICHT auf eine Positivliste geprüft (die wäre nie vollständig
# und würde echte Fahrten unbekannter Anbieter abweisen), sondern nur auf
# sicher erkennbares Nicht-Rad. Unbekanntes gilt als Rad: Lieber rutscht eine
# Laufdatei durch, als dass eine echte Radfahrt abgewiesen wird (§7
# „konservativ einstufen").

#: Teilwörter, die eine Sportart als Radfahrt ausweisen. Werden ZUERST geprüft
#: und schlagen die Nicht-Rad-Liste — sonst würde "e_mtb" über "mtb" korrekt,
#: aber ein hypothetisches "bike_run_brick" fälschlich abgewiesen.
#: WORTSTÄMME, keine ganzen Wörter: "bik" statt "bike", weil "biking" das "e"
#: gar nicht enthält — der genormte TCX-Wert `Sport="Biking"` und Garmins
#: "road_biking" wären sonst durchgerutscht. "cycl" deckt cycling/bicycle/
#: touringbicycle ab, "ride"/"riding" die Strava-Vokabeln (Ride, EBikeRide).
CYCLING_SPORT_KEYWORDS: tuple[str, ...] = (
    "bik",
    "cycl",
    "mtb",
    "ride",
    "riding",
)

#: Teilwörter, die eine Sportart sicher als NICHT-Rad ausweisen. Bewusst kurz
#: gehalten (Wortstämme), damit Beugungen und Zusammensetzungen mitgehen:
#: "hike" fängt auch "hiking", "run" auch "trailrunning"/"VirtualRun".
#: Erweiterbar, sobald `rides.sport` zeigt, was echte Nutzer wirklich hochladen
#: (§21: Feinjustierung mit echten Daten).
NON_CYCLING_SPORT_KEYWORDS: tuple[str, ...] = (
    "hike",
    "hiking",
    "walk",
    "run",
    "jog",
    "swim",
    "ski",
    "snowshoe",
    "climb",
    "mountaineer",
    "paddl",
    "kayak",
    "canoe",
    "row",
    "skat",
)

#: E-Bike-Erkennung aus dem Sportart-Rohwert (§6/§8: eigene Liga, gefährlichster
#: Cheese-Vektor). Drei Muster, weil das Vokabular anbieterabhängig ist:
#: PRÄFIXE fangen Komoots "e_racebike"/"e_mtb"/"e_touringbicycle" (das "e_"
#: darf NICHT als Substring geprüft werden — "ride_easy" enthält es auch);
#: SUBSTRINGS fangen eindeutige Wörter wie "Pedelec"; die "eBike"-Wortfamilie
#: (Stravas "EBikeRide"/"EMountainBikeRide") prüft activity.is_ebike_sport per
#: WORTGRENZEN-Regex — "ebike" als nackter Substring wäre falsch, denn
#: „racebike" enthält ihn auch (rac-EBIKE; von den Tests gefangen).
#: Erweiterbar, sobald rides.sport zeigt, was echte Nutzer hochladen (§21).
EBIKE_SPORT_PREFIXES: tuple[str, ...] = ("e_",)
EBIKE_SPORT_SUBSTRINGS: tuple[str, ...] = ("pedelec",)

#: Fenster für den datenbasierten Zusatz-Riegel [s] — die „schnellste Minute".
#: Bewusst ein Mittel über eine Minute und kein Perzentil über Einzelsegmente:
#: Laut SPEED_JITTER_TOLERANCE_MPS erzeugt 1-Hz-GPS-Rauschen Scheintempo bis
#: 4 m/s, was jedes Perzentil über Rohwerte unbrauchbar macht. Über 60 s
#: mittelt sich der Jitter vollständig weg.
CYCLING_SPEED_CHECK_WINDOW_S = 60

#: Untergrenze für die schnellste Minute einer Radfahrt [m/s] (~10 km/h).
#: KEIN Klassifikator, sondern ein Unmöglichkeits-Check: Niemand fährt eine
#: halbe Stunde Rad, ohne irgendwann eine Minute lang schneller als
#: Schrittgeschwindigkeit zu sein. Eine Wanderung liegt selbst bergab bei
#: ~2 m/s (7 km/h), eine noch so zähe Radfahrt deutlich über 4 m/s — der
#: Abstand ist groß genug, dass ein Fehlalarm auf einer echten Fahrt
#: praktisch ausgeschlossen ist. Deckt genau die Lücke, die das offene
#: Sportart-Vokabular offen lässt (Wander-GPX ohne <type>). Startwert (§21).
#: Ist die Aktivität kürzer als das Fenster, gibt es kein Urteil (best_effort_w
#: liefert dann None) — und ohne Urteil wird angenommen, nicht abgewiesen.
CYCLING_MIN_BEST_MINUTE_MPS = 2.8

#: Obergrenze für den BRUTTO-Schnitt einer Radfahrt [m/s] (65 km/h ≈ 18 m/s).
#: Gegenstück zu CYCLING_MIN_BEST_MINUTE_MPS: fängt kaputte/fehlskalierte
#: Dateien und versehentlich hochgeladene Fahrzeug-Tracks (Auto/Motorrad) ab.
#: Bewusst der BRUTTO-Schnitt (Distanz ÷ Gesamtdauer), nicht der Netto-Schnitt:
#: Pausen können den Brutto-Schnitt nur SENKEN, nie heben — eine echte Fahrt mit
#: vielen Ampeln löst also keinen Fehlalarm aus. Der Anker ist der menschliche
#: Extremwert: Der Stunden-Weltrekord liegt bei ~56,8 km/h; 65 km/h lässt gut
#: 8 km/h Luft darüber, sodass keine reale Radfahrt je abgewiesen wird, während
#: eine 3,6×-Fehlskalierung (30 → 108 km/h) sicher hängen bleibt. Spitzen bei
#: Abfahrten (90–100 km/h momentan) sind KEIN Kriterium — hier zählt nur der
#: über die ganze Fahrt gemittelte Wert. Startwert, tunebar (§21).
MAX_PLAUSIBLE_AVG_SPEED_MPS = 65.0 / 3.6


# --- Tempo-Kennzahlen für den Nutzer (PROJECT.md §3) ---------------------------

#: Fenster der Höchstgeschwindigkeit [s]. KEIN roher Maximalwert: Ein einzelner
#: Satelliten-Aussetzer erzeugt einen Positionssprung und damit 90 km/h im Log.
#: Über fünf Sekunden mittelt sich der Ausreißer weg, ein echter Sprint bleibt
#: stehen — und genau das zeigen Radcomputer faktisch auch an. Der Wert fällt
#: dadurch etwas kleiner aus als die Rohzahl mancher Portale; das ist der Preis
#: dafür, dass er stimmt (§3 „ehrlicher Spiegel").
TOP_SPEED_WINDOW_S = 5

#: Ab diesem geglätteten Tempo gilt man als in Bewegung [m/s] (~1,8 km/h).
#: Grundlage des Netto-Schnitts: Ampeln und Bäckerei-Stopps sollen den Schnitt
#: nicht drücken, ohne dass jemand langsamer gefahren wäre. Gemessen wird am
#: geglätteten Tempo — laut SPEED_JITTER_TOLERANCE_MPS taumelt eine ruhende
#: GPS-Position mit bis zu 4 m/s Scheintempo, ein Stehender „führe" nach der
#: Rohserie also mit 14 km/h.
MOVING_MIN_SPEED_MPS = 0.5


# --- Fahrt-Detailansicht: gespeicherte Zeitreihe (PROJECT.md §3) ----------------
# Die Traineranalyse (Karte + Höhen-/Watt-/Puls-Kurve) braucht die Geometrie
# der Fahrt zurück — verdichtet, nicht roh. core/track.compress_track deckelt
# darauf; die Serie bleibt so klein genug für die Pi-Payload und Leaflet.

#: Obergrenze der gespeicherten Trackpunkte je Fahrt. 400 zeichnet eine Route
#: optisch glatt und hält den JSON-Blob im zweistelligen KB-Bereich (bei ~7
#: Kanälen ≈ 20–30 KB). Eine 2-Stunden-1-Hz-Fahrt (7200 Punkte) wird so auf
#: ~jeden 18. Punkt verdichtet — für Karte und Kurven mehr als genug (§21).
MAX_TRACK_POINTS = 400


# --- Nachträgliche Korrektur einer Fahrt: Höhe glätten (PROJECT.md §3/§8) ----
# Anlass (19.12.2026, echte Fahrt): GPS-Höhensprünge machten aus 5,3 km flacher
# Runde 318 Hm und Effort 142. Die Rohdatei ist nach dem Upload weg — geglättet
# wird die gespeicherte, verdichtete Zeitreihe (core/correction.py).

#: Fenster des Median-Filters [m Strecke]. Ein Median wirft einzelne Ausreißer
#: (Satellitensprung, Barometer-Umschaltung) weg, ohne echte Kuppen zu kappen,
#: die über so eine Strecke anhalten. Startwert (§21).
ELEVATION_MEDIAN_WINDOW_M = 150.0

#: Größte glaubhafte Steigung zwischen zwei Punkten [Δh/Distanz]. 25 % ist auf
#: Asphalt schon eine Wand; was steiler „steigt", ist Rauschen. Wichtig vor
#: allem im Stand: Ohne Strecke darf die Höhe gar nicht wandern.
ELEVATION_MAX_GRADE = 0.25

#: Fenster des abschließenden gleitenden Mittels [m Strecke] — nimmt das
#: Restzittern, das sonst über das Totband (ASCENT_DEADBAND_M) Phantom-
#: Höhenmeter sammelt. Startwert (§21).
ELEVATION_SMOOTHING_WINDOW_M = 300.0

#: Lücke zwischen zwei gespeicherten Punkten, ab der NICHT mehr auf 1 Hz
#: interpoliert wird — als Vielfaches der typischen Lücke (Median). Größer ist
#: eine echte Pause (Auto-Pause der Aufzeichnung); dort Fahren zu erfinden,
#: schöbe der Fahrt Watt unter, die nie getreten wurden (§3).
RESAMPLE_MAX_GAP_FACTOR = 3.0


# --- Verlaufsansicht (PROJECT.md §3/§5) ----------------------------------------
# Wie weit die drei Zeitfenster zurückreichen. Die Verdichtungsstufe hängt daran
# (Wochen -> Tage, Monate -> Wochen, Jahre -> Monate) und steht in
# core/history.py: Sie ist strukturell und wird nicht justiert — hier stehen nur
# die Zahlen, sonst müsste constants.py auf history.py zurückgreifen.
# Der Zuschnitt darf großzügig sein: Die Formkurve rechnet ohnehin immer über
# die volle Historie, geschnitten wird erst die fertige Kurve.

#: „Letzte Wochen": 12 Wochen, tagesgenau — die Trainings-Nahsicht.
HISTORY_DAYS_WEEKS = 84

#: „Letzte Monate": ein Jahr, wochenweise — Saisonverlauf inklusive Winterpause.
HISTORY_DAYS_MONTHS = 365


# --- Erkundungs-Quests (PROJECT.md §10 Typ 4) ----------------------------------
# Die Gravel-Seele als verifizierbares Abenteuer: NICHT leistungsbasiert,
# sondern gegen OSM-Untergrund (core/surfaces.py) UND die persönliche Historie
# schon befahrener Zellen geprüft. Keine Selbstauskunft, kein Cheese (§10).

#: Untergrundklassen, die als „Schotter/unbefestigt" für die Erkundung zählen —
#: die Gravel-Seele. Asphalt und „kein Weg zugeordnet" (None) zählen NICHT
#: (Letzteres wäre nicht verifizierbar → Cheese-Tür).
GRAVEL_SURFACES: frozenset[Surface] = frozenset(
    {Surface.GRAVEL_COMPACTED, Surface.GRAVEL_ROUGH, Surface.TRAIL}
)

#: Kantenlänge der Entdeckungs-Rasterzelle [m]. Grob genug, dass GPS-Versatz
#: (±10–15 m, vgl. MATCH_TOLERANCE_M) dieselbe Straße zuverlässig derselben
#: Zelle zuordnet; fein genug, dass eine echte neue Straße neue Zellen trifft.
#: Startwert (§21).
EXPLORATION_CELL_M = 50.0

#: Mindestlänge NEU befahrenen Schotters [m], damit eine Erkundungs-Quest als
#: erfüllt gilt — kurz genug für einen echten Abstecher, lang genug gegen
#: Zufallstreffer am Wegrand (ein einzelner gequerter Feldweg zählt nicht).
#: Startwert (§21).
EXPLORATION_MIN_NEW_GRAVEL_M = 300.0

#: Standard-Radius [m], innerhalb dessen ein Spieler als „am POI" gilt (§10.1).
#: Muss die typische Handy-GPS-Streuung (±5–20 m) verkraften, ohne dass man
#: „ungefähr in der Nähe" schon als Entdeckung durchgeht — die Prüfung zieht
#: zusätzlich die vom Gerät gemeldete Genauigkeit ab (Abstand − Genauigkeit ≤
#: Radius). Einzelne POIs dürfen den Wert überschreiben (großer Aussichtsberg vs.
#: exakter Grenzstein). Startwert (§21).
POI_DISCOVERY_RADIUS_M = 50.0

#: Schlechteste noch akzeptierte GPS-Genauigkeit [m] für einen Live-Check-in
#: (§10.1). Nötig, weil die Prüfung die gemeldete Genauigkeit als Toleranz vom
#: Abstand abzieht: Ohne Deckel würde ein Gerät, das absichtlich eine riesige
#: Ungenauigkeit meldet, JEDEN Punkt „treffen" (Abstand − Genauigkeit ≤ 0). Wer
#: schlechter als dieser Wert ortet, bekommt „zu ungenau, geh näher/warte auf
#: Fix" statt einer erschlichenen Entdeckung. Startwert (§21).
POI_MAX_ACCURACY_M = 50.0

#: Mindest-Niederschlag [mm/h], ab dem eine Stunde als „Regen"/„Schnee" zählt
#: (Achievements). Nötig, weil das ERA5-Archiv schon bei feinstem Modell-Niesel
#: einen Regen-Code vergibt — real oft kein Tropfen. Erst ab spürbarem
#: Niederschlag zählt es; darunter gilt die Stunde als (bewölkt) trocken.
#: 0,5 mm/h ≈ leichter, aber echter Regen. Startwert (§21).
WEATHER_RAIN_MIN_MM = 0.5

#: Mindest-Gegenwindkomponente [m/s], ab der ein Streckenabschnitt als „gegen den
#: Wind" zählt (Achievements). ~3 m/s (≈11 km/h) — spürbarer Widerstand, nicht
#: schon jedes Lüftchen. Die Komponente ist windspeed·cos(Fahrtrichtung −
#: Windherkunft); nur der Gegenwind-Anteil (positiv) zählt. Startwert (§21).
WEATHER_HEADWIND_MIN_MS = 3.0

#: Höhen-Relief [m] über dem Stichproben-Raster (~5 km), ab dem ein ORT als
#: hügelig gilt (§9 Gelände-Boss, standortbasiert). Anders als die Fahrten-
#: Ableitung (hm/km entlang einer Route) misst das die Geländespanne UM einen
#: Punkt — so weiß die Quest sofort am Urlaubsort, ob es dort Anstiege gibt,
#: ohne erst mehrere Bergfahrten abzuwarten. 120 m Spanne über 5 km trennt das
#: flache Tiefland (Brandenburg: wenige Dutzend Meter) von echtem Relief.
#: Startwert (§21), bewusst wie die hügelige Fahrten-Schwelle noch UNVALIDIERT.
TERRAIN_HILLY_MIN_RELIEF_M = 120.0

#: Halbe Kantenlänge des Höhen-Rasters in Grad (~0,02° ≈ 2,2 km je Schritt, 5×5
#: Punkte ⇒ ~±4,4 km Kantenlänge, 25 Punkte ≤ Open-Meteo-Limit von 100/Abruf).
ELEVATION_GRID_STEP_DEG = 0.02
ELEVATION_GRID_HALF_STEPS = 2

#: Windgeschwindigkeit [m/s] (Tages-Maximum der Vorhersage), ab der ein Tag als
#: „windig" gilt und der Gegenwind-Boss den Wind wörtlich nennt. ~6 m/s (≈22
#: km/h) — spürbar, nicht schon jede Brise. Startwert (§21), tunebar.
QUEST_WINDY_DAY_MIN_MS = 6.0

#: Ab wie vielen Stunden belegter Termine ein Tag als „keine Zeit zum Fahren"
#: gilt (§9, Kalender-Anbindung). Ein Ganztags-Termin (der als „beschäftigt"
#: markiert ist) sperrt den Tag ohnehin; für zeitlich begrenzte Termine ist erst
#: ab spürbarer Blockade Schluss — ein 30-Minuten-Zahnarzt lässt eine Tour noch
#: zu, ein voller Arbeitstag nicht. 3 h ist ein Startwert (§21), tunebar.
CALENDAR_BUSY_MIN_HOURS = 3.0

#: Kachel-Zoomstufe des Erkundungs-Feldrasters (§10.1, Squadrats-artig). Zoom 14
#: ergibt bei mitteleuropäischer Breite ~1,5 km große Felder — groß genug, dass
#: eine Tour eine befriedigende Spur aufdeckt, klein genug, dass es verdient
#: wirkt. Bewusst das Slippy-Map-Kachelraster: global stabil und exakt deckungs-
#: gleich mit der Basiskarte, sodass die grauen Felder sauber liegen. Ein Feld
#: gilt als erkundet, sobald eine GPS-Position (live oder aus einer Fahrt) darin
#: liegt — kein Punkt pro Feld, das ganze Quadrat ist das Ziel. Startwert (§21).
AREA_TILE_ZOOM = 14


# --- Gelände-Boss / Revier-Ableitung (PROJECT.md §9/§12, tunebar) --------------
# Der harte Slot (Schwellen-Intervalle) ist gelände-UNABHÄNGIG — dieselbe Arbeit
# geht am Berg, gegen den Wind oder auf der Geraden. Nur die NARRATIVE nennt den
# Anstieg, und die soll zum Revier passen: „am Anstieg" nur, wo es Anstiege gibt
# (oder der Climber-Fokus danach verlangt), sonst „gegen den Wind / lange Gerade".

#: Anzahl jüngster Fahrten, über die das Revier bestimmt wird. Median statt
#: Mittel und ein Fenster statt aller Fahrten: EINE Bergtour im flachen Alltag
#: soll das Revier nicht kippen, ein echter Umzug ins Hügelland nach ~10 Fahrten
#: aber schon. Nur Fahrten MIT Höhendaten zählen (Bestandsfahrten sind NULL).
REVIER_WINDOW_RIDES = 10

#: Obergrenze „flaches Revier" [Höhenmeter je km]. Darüber gilt das Revier als
#: hügelig und der harte Slot darf „am Anstieg" heißen. STARTWERT (§21) und
#: bewusst asymmetrisch validiert: Die FLACH-Seite ist an echten Fahrten belegt
#: (Nils' Brandenburg-Runden: 1,3 / 3,7 / 4,1 hm/km, Faktor ~2,4 Abstand), die
#: HÜGELIG-Seite ist UNVALIDIERT (keine Bergfahrt vorhanden). Darum nur EINE
#: Grenze und zwei Zustände: „hügelig" bündelt vorerst wellig bis alpin. Sobald
#: echte Bergdaten da sind, lässt sich HÜGELIG mit ihnen in wellig/bergig teilen
#: — heute wäre die zweite Grenze eine Behauptung ohne Datenbasis (§3).
TERRAIN_FLAT_MAX_M_PER_KM = 10.0


# --- Automatische Quest-Routen (PROJECT.md §10.2) ------------------------------
# Neutrales Ø-Fahrtempo [km/h] als FALLBACK für die Routenlänge, solange keine
# eigene Fahrt-Historie vorliegt. Sobald genug eigene Fahrten da sind, ersetzt das
# gemessene Nutzer-Tempo diesen Wert (§3: ehrlich, nicht geraten).
# BEWUSST EIN Wert, nicht je Intensität: Die Distanz einer Zeit-Quest hängt nur an
# Dauer × Tempo; die Intensität (entspannt/hart) ändert NICHT die Strecke, sondern
# die Spiel-Wertung (XP/Mana, §8). Startwert grob nach Freizeit-/Tourenrad, §21.
DEFAULT_ROUTE_SPEED_KMH = 20.0

#: Detour-Faktor: Straßen sind länger als die gerade Verbindung zwischen den
#: Via-Punkten. Der reine Kern legt die Via-Schleife darum auf ~78 % der
#: Ziellänge aus; die echte, wege-folgende Länge liefert erst BRouter, und die
#: Feinschliff-Schleife (§10.2) justiert nach. STARTWERT (§21).
ROUTE_DETOUR_FACTOR = 0.78

# --- Gewichts-Check-in (PROJECT.md §16/§8, Nutzerwunsch 07.10.2026) ------------
# Veraltetes Fahrergewicht verzerrt leise die Watt-Schätzung (total_mass_kg geht
# direkt in Rollwiderstand UND Steigungsterm ein). Eine sanfte, ÜBERSPRINGBARE
# Erinnerung statt eines Pflicht-Quest-Gates — §4 "Gesundes Coaching ist Pflicht"
# verbietet Zwang rund um ein koerperbild-sensibles Thema wie Wiegen.

#: Nach wie vielen Tagen ohne Gewichts-Bestätigung die Erinnerung wieder fällig
#: wird — ~1×/Monat, wie vom Nutzer gewünscht. STARTWERT (§21).
WEIGHT_CHECKIN_INTERVAL_DAYS = 28

#: Gold-Bonus für eine fällige Bestätigung (§11 Ausdrucks-Ökonomie) — der erste
#: echte VERDIENST-Weg für Gold im Spiel (bisher nur Admin-Vergabe/Ausgeben).
#: Bewusst klein: ein Nudge, kein Claim-Loop, kein Fitness-Vorteil (§3).
WEIGHT_CHECKIN_BONUS_GOLD = 15

# --- Werkstatt: Verschleißzähler & Wartungs-Quests (Konzept 06.12.2026) --------
# Startwerte aus gängigen Werkstatt-Faustregeln (Kettenpflege alle paar hundert
# km, Kettenlehre ~1.000–1.500 km, Bremsflüssigkeit jährlich, Federgabel-
# Kleinservice ~50 h laut gängigen Herstellerplänen), NICHT gegen einzelne
# Herstellerangaben geprüft. Wie Crr/CdA: fundierte Startwerte, Nachjustierung mit
# echten Nutzerdaten (§21). Die App sagt „prüfen", nicht „tauschen" (§3 Punkt 5).

#: Verschleiß-Gruppe je Bauteil — wählt die Faktoren unten.
WEAR_DRIVETRAIN = "drivetrain"
WEAR_BRAKES = "brakes"
WEAR_TIRES = "tires"
WEAR_OTHER = "other"

#: Gelände-Faktor je Untergrund und Verschleiß-Gruppe (Konzept-Tabelle). Schotter
#: und Trail schmirgeln Kette/Beläge; Reifen leiden an Schnitten.
WEAR_SURFACE_FACTORS: dict[str, dict[str, float]] = {
    WEAR_DRIVETRAIN: {"asphalt": 1.0, "gravel_compacted": 1.3, "gravel_rough": 1.6, "trail": 1.8},
    WEAR_BRAKES: {"asphalt": 1.0, "gravel_compacted": 1.2, "gravel_rough": 1.4, "trail": 1.6},
    WEAR_TIRES: {"asphalt": 1.0, "gravel_compacted": 1.2, "gravel_rough": 1.4, "trail": 1.5},
    WEAR_OTHER: {"asphalt": 1.0, "gravel_compacted": 1.0, "gravel_rough": 1.0, "trail": 1.0},
}
#: Nässe-Faktor (gilt für den Regen-Anteil der Fahrt): Wasser + Sand = Schleifpaste.
WEAR_WET_FACTORS: dict[str, float] = {
    WEAR_DRIVETRAIN: 2.0, WEAR_BRAKES: 2.0, WEAR_TIRES: 1.0, WEAR_OTHER: 1.0,
}
#: E-Bike-Faktor: höheres Drehmoment an Kette/Ritzeln, höhere Masse an den Bremsen.
WEAR_EBIKE_FACTORS: dict[str, float] = {
    WEAR_DRIVETRAIN: 1.5, WEAR_BRAKES: 1.4, WEAR_TIRES: 1.2, WEAR_OTHER: 1.0,
}

#: Zustands-Schwellen als Anteil am Intervall: soon ab 80 %, due ab 100 %,
#: overdue ab 130 %. Gold gibt es ab „soon" (wer früh dran ist, wird nicht bestraft).
MAINTENANCE_SOON_SHARE = 0.8
MAINTENANCE_DUE_SHARE = 1.0
MAINTENANCE_OVERDUE_SHARE = 1.3

#: Anti-Grind: Ein Eintrag zahlt nur, wenn auch gegen das KATALOG-Intervall genug
#: gefahren wurde (40 % = 80 % eines halbierten Intervalls nach „noch gut genug").
#: Wer sein Intervall auf 10 km stellt, wird gern öfter erinnert, verdient aber
#: nicht öfter.
MAINTENANCE_GOLD_MIN_CATALOG_SHARE = 0.4

#: Eine Fahrt mit mindestens so viel Regen [m] macht „Kette pflegen" sofort
#: fällig — der Moment, in dem der Hinweis wirklich hilft.
MAINTENANCE_RAIN_LUBE_M = 10_000.0

#: „Noch gut genug" halbiert das NÄCHSTE Intervall dieser Aufgabe einmalig.
MAINTENANCE_WORN_SOON_FACTOR = 0.5

#: „Später erinnern": blendet die Quest so viele Tage aus (keine Strafe).
MAINTENANCE_SNOOZE_DAYS = 7

#: Gold je Aufgaben-Art (§11 Ausdrucks-Ökonomie, NIE XP/Form/Skill: Wartung ist
#: Selbstauskunft, §3 Punkt 3). Zum Vergleich: Tages-Quest 4, Wochen-Quest 20.
MAINTENANCE_GOLD: dict[str, int] = {"lube": 1, "check": 3, "service": 6, "inspect": 10}
#: Ein getauschtes Teil zahlt mindestens so viel wie ein Service.
MAINTENANCE_REPLACE_GOLD = 6
#: Deckel je Woche (Mo–So) über alle Räder — nur das Sicherheitsnetz.
MAINTENANCE_WEEKLY_GOLD_CAP = 20
#: Höchstens so viele Wartungs-Quests gleichzeitig auf der Quest-Seite.
MAINTENANCE_MAX_QUESTS = 3
#: Eigener Eintrag lässt sich so lange zurücknehmen (Gold wird abgezogen).
MAINTENANCE_UNDO_HOURS = 24

#: Vorn und hinten getrennt (Werkstatt-Ausbau 27.12.2026): Reifen und Beläge gibt
#: es je Rad zweimal. Das Katalog-Intervall gilt für die Seite, die schneller
#: verschleißt; die andere bekommt ein längeres Prüf-Intervall (Faktor darauf).
#: - Reifen: Hinten trägt ~60 % des Gewichts und überträgt den Antrieb; Hinterreifen
#:   halten typischerweise nur gut halb so lange wie Vorderreifen (Herstellerangaben
#:   Schwalbe/Continental: „hinten etwa doppelt so schnell"). Vorn × 1,6.
#: - Beläge: Vorn liegen ~70 % der Bremsleistung (Gewichtsverlagerung beim Bremsen),
#:   die vorderen Beläge sind zuerst runter. Hinten × 1,5.
#: Fundierte Startwerte wie der Rest (PROJECT.md §8/§21), keine Endwahrheit.
MAINTENANCE_POSITION_FACTORS: dict[str, dict[str, float]] = {
    "tires": {"front": 1.6, "rear": 1.0},
    "brake_pads": {"front": 1.0, "rear": 1.5},
}

#: Kettenschmierung je Rad (Werkstatt, 28.12.2026): Öl, Tropfwachs (Flüssigwachs
#: aus der Flasche) oder Heißwachs (Tauchbad). Wachs bindet kaum Schmutz, darum
#: schleifen Kette, Ritzel und Kettenblätter deutlich weniger. Ohne Angabe zählt
#: der Antrieb wie geölt (die bisherigen, vorsichtigeren Intervalle).
CHAIN_LUBES: tuple[str, ...] = ("oil", "drip_wax", "hot_wax")

#: Faktoren aufs Katalog-Intervall (nur km/Stunden) je Schmierung und Aufgabe
#: "bauteil.aufgabe". Quellen und warum die Werte BEWUSST vorsichtig sind:
#: - Nachschmieren: Silca nennt 480–640 km je Heißwachs-Bad gegenüber 160–280 km
#:   für Tropfschmierstoffe, Cyclowax ca. 300 km (bis 800 km bei gutem Wetter),
#:   bike-x 300–400 km, TOUR hält 200 km im Alltag für realistisch. ADAC: Tropf-
#:   wachs etwa alle 200–400 km nachpflegen, also wie Öl. Heißwachs × 1,5
#:   (Rennrad 450 km statt 300), Tropfwachs × 1,0.
#: - Kettenlängung: Zero Friction Cycling (Labor, misst seit Jahren unabhängig,
#:   verkauft aber selbst Wachs) findet bei Tauchwachs rund ein Zehntel des
#:   Verschleißes der besten Öle (Top 5 Heißwachs 0,32 % vs. Top 5 Öle 1,77 %
#:   nach 6.000 km) und nennt ~15.000–25.000 km bis 0,5 % Längung. Dieselbe
#:   Quelle sagt, dass Feldwerte oft nur ein Drittel bis die Hälfte der Laborwerte
#:   erreichen, und Forenberichte sind gemischt. Darum nur × 2,0 für Heißwachs
#:   und × 1,5 für Tropfwachs (liegt in der Mitte zwischen Öl und Tauchbad).
#: - Kassette/Kettenblätter: verschleißen vor allem über die gelängte Kette und
#:   Schleifschmutz — beides weniger mit Wachs. × 1,5 bzw. × 1,25.
#: Fundierte Startwerte (PROJECT.md §8/§21), keine Endwahrheit.
MAINTENANCE_LUBE_FACTORS: dict[str, dict[str, float]] = {
    "oil": {},
    "drip_wax": {"chain.lube": 1.0, "chain.check": 1.5,
                 "cassette.check": 1.25, "chainrings.check": 1.25},
    "hot_wax": {"chain.lube": 1.5, "chain.check": 2.0,
                "cassette.check": 1.5, "chainrings.check": 1.5},
}

#: Wachs wäscht bei Nässe schneller aus als Öl (ADAC, bike-components; ZFC rät,
#: nach einer nassen Fahrt neu zu wachsen, sonst rostet die blanke Kette). Darum
#: macht bei gewachster Kette schon eine kürzere Regenstrecke [m] „nachwachsen"
#: fällig als bei Öl (MAINTENANCE_RAIN_LUBE_M).
MAINTENANCE_RAIN_LUBE_M_WAX = 5_000.0

#: Der Katalog: Bauteil → Verschleiß-Gruppe, Sicherheitsrelevanz, Radtypen und
#: Aufgaben. Je Aufgabe Intervalle je Radtyp: km (gefahrene bzw. effektive km),
#: hours (Betriebsstunden = Summe moving_time), months. Fällig wird, was zuerst
#: eintritt. `effective`: zählt mit Gelände-/Regen-/E-Bike-Faktor.
#: `rain_trigger`: eine Regenfahrt macht die Aufgabe sofort fällig.
#: `quest`: erzeugt bei Fälligkeit eine Quest; False = nur Balken in der Werkstatt
#: (Kettenpflege alle 150 km als Quest würde nerven — außer nach Regen).
MAINTENANCE_CATALOG: dict[str, dict] = {
    "chain": {
        "wear": WEAR_DRIVETRAIN, "safety": False, "types": ("road", "gravel", "mtb"),
        "tasks": {
            "lube": {"effective": True, "rain_trigger": True, "quest": False,
                     "intervals": {"road": {"km": 300}, "gravel": {"km": 200}, "mtb": {"km": 150}}},
            "check": {"effective": True,
                      "intervals": {"road": {"km": 1500}, "gravel": {"km": 1000}, "mtb": {"km": 800}}},
        },
    },
    "brake_pads": {
        "wear": WEAR_BRAKES, "safety": True, "types": ("road", "gravel", "mtb"),
        "positions": ("front", "rear"),
        "tasks": {
            "check": {"effective": True,
                      "intervals": {"road": {"km": 1500}, "gravel": {"km": 1000}, "mtb": {"km": 600}}},
        },
    },
    "tires": {
        "wear": WEAR_TIRES, "safety": True, "types": ("road", "gravel", "mtb"),
        "positions": ("front", "rear"),
        "tasks": {
            "check": {"effective": True,
                      "intervals": {"road": {"km": 1500}, "gravel": {"km": 1000}, "mtb": {"km": 800}}},
        },
    },
    "tubeless": {
        "wear": WEAR_OTHER, "safety": False, "types": ("gravel", "mtb"),
        "tasks": {
            "service": {"intervals": {"gravel": {"months": 3}, "mtb": {"months": 3}}},
        },
    },
    "cassette": {
        "wear": WEAR_DRIVETRAIN, "safety": False, "types": ("road", "gravel", "mtb"),
        "tasks": {
            "check": {"effective": True,
                      "intervals": {"road": {"km": 8000}, "gravel": {"km": 6000}, "mtb": {"km": 4000}}},
        },
    },
    "chainrings": {
        "wear": WEAR_DRIVETRAIN, "safety": False, "types": ("road", "gravel", "mtb"),
        "tasks": {
            "check": {"effective": True,
                      "intervals": {"road": {"km": 15000}, "gravel": {"km": 12000}, "mtb": {"km": 8000}}},
        },
    },
    "cables": {
        "wear": WEAR_OTHER, "safety": False, "types": ("road", "gravel", "mtb"),
        "tasks": {
            "check": {"intervals": {"road": {"km": 5000, "months": 12},
                                    "gravel": {"km": 5000, "months": 12},
                                    "mtb": {"km": 4000, "months": 12}}},
        },
    },
    "brake_fluid": {
        "wear": WEAR_OTHER, "safety": True, "types": ("road", "gravel", "mtb"),
        "tasks": {
            "service": {"intervals": {"road": {"months": 12}, "gravel": {"months": 12},
                                      "mtb": {"months": 12}}},
        },
    },
    "fork": {
        "wear": WEAR_OTHER, "safety": False, "types": ("mtb",),
        "tasks": {
            "service": {"intervals": {"mtb": {"hours": 50}}},
        },
    },
    "bearings": {
        "wear": WEAR_OTHER, "safety": False, "types": ("road", "gravel", "mtb"),
        "tasks": {
            "check": {"intervals": {"road": {"km": 6000, "months": 12},
                                    "gravel": {"km": 5000, "months": 12},
                                    "mtb": {"km": 3000, "months": 12}}},
        },
    },
    "bike": {
        "wear": WEAR_OTHER, "safety": False, "types": ("road", "gravel", "mtb"),
        "tasks": {
            "inspect": {"intervals": {"road": {"months": 12}, "gravel": {"months": 12},
                                      "mtb": {"months": 12}}},
        },
    },
    #: Eigenes Bauteil: eine Prüf-Aufgabe, Intervall legt der Nutzer fest
    #: (interval_overrides); ohne Angabe 1.000 km.
    "custom": {
        "wear": WEAR_OTHER, "safety": False, "types": (),
        "tasks": {
            "check": {"intervals": {"road": {"km": 1000}, "gravel": {"km": 1000}, "mtb": {"km": 1000}}},
        },
    },
}


# --- Heimtrainer-/Indoor-Fahrten (Zwift, MyWhoosh, TrainerRoad, Rolle) ---------
# Eine Indoor-Fahrt ist echtes Training (Watt/Puls sind gemessen), aber keine
# Strecke in der Welt: Virtuelle Koordinaten (Watopia liegt im Pazifik, andere
# Welten über echten Städten) dürfen weder Karte/Fog of War aufdecken noch POIs,
# Schotter, Wetter oder Revier speisen. core/indoor.py erkennt sie; die
# Vorbelegungen unten sind Startwerte (25.12.2026), mit einem Handgriff änderbar.

#: FIT `sub_sport`-Werte, die eine Indoor-Fahrt deklarieren (fitdecode-Namen).
INDOOR_FIT_SUB_SPORTS: tuple[str, ...] = ("virtual_activity", "indoor_cycling", "spin")

#: FIT-Hersteller (file_id.manufacturer), die NUR Indoor-Fahrten schreiben —
#: Trainings-Apps, keine Radcomputer. Tacx/Wahoo/Elite fehlen bewusst: Deren
#: Geräte zeichnen auch draußen auf.
INDOOR_FIT_MANUFACTURERS: tuple[str, ...] = (
    "zwift", "zwift_byte", "mywhoosh", "trainer_road", "the_sufferfest", "bkool",
)

#: Teilwörter im Sportart-Rohwert (GPX <type>, Strava-Export), die indoor
#: bedeuten: Stravas "VirtualRide", "indoor_cycling", "Trainer" …
INDOOR_SPORT_KEYWORDS: tuple[str, ...] = ("virtual", "indoor", "trainer", "spin", "zwift")

#: Zählen die (virtuellen) Indoor-Kilometer in Summen über mehrere Fahrten —
#: Erfolge (Gesamt-km, längste Fahrt), Kampagnen-Kapitel, Wochen-km bei Freunden
#: und das eigene Tempo für die Routen-Vorschläge? Vorbelegung NEIN: Rollen-km
#: sind gerechnet (Windschatten, virtuelle Steigung), keine Straße — sie an
#: echten Kilometern messen hieße, Äpfel mit Birnen zu addieren (§3). Die Fahrt
#: selbst zeigt ihre km trotzdem an. Auf True setzen, um sie mitzuzählen.
INDOOR_KM_IN_TOTALS = False

#: Verschleiß je Gruppe für Indoor-km (core/maintenance.wear_factor). Auf dem
#: Direct-Drive-Trainer arbeiten Kette, Ritzel und Kettenblätter wie draußen;
#: Reifen (kein Laufrad hinten) und Bremsen (nie gebremst) ruhen. Wer mit
#: Laufrad auf der Rolle fährt, setzt Reifen hoch.
INDOOR_WEAR_FACTORS: dict[str, float] = {
    WEAR_DRIVETRAIN: 1.0, WEAR_BRAKES: 0.0, WEAR_TIRES: 0.0, WEAR_OTHER: 1.0,
}
# --- Workout-Export aufs Radgerät (core/workout.py) ------------------------------
# Die Tagesquest als strukturiertes Workout (FIT/ZWO) für Radcomputer und
# Trainings-Apps. Bänder als Anteil der Schwelle: Leistung relativ zur FTP
# (Coggan-Zonen), Puls relativ zur Schwellen-HF LTHR (Friel-Radzonen). Puls
# reagiert träge; bei kurzen Intervallen (VO2max) ist das Pulsband darum nur
# ein Orientierungswert fürs Ende des Intervalls. STARTWERTE (§21), tunebar.

#: Aufwärmen [min] vor Intervallen bzw. vor einer Grundlagenfahrt.
WORKOUT_WARMUP_INTERVALS_MIN = 15
WORKOUT_WARMUP_ENDURANCE_MIN = 10
#: Ausrollen [min] nach Intervallen bzw. nach einer Grundlagenfahrt.
WORKOUT_COOLDOWN_INTERVALS_MIN = 10
WORKOUT_COOLDOWN_ENDURANCE_MIN = 5
#: Kürzeste Grundlagenfahrt [min], die Auf- und Abwärmen als eigene Schritte bekommt.
WORKOUT_ENDURANCE_SPLIT_MIN = 45

#: Erholung / Ausrollen: Coggan Z1 (< 55 % FTP), Friel Z1 (< 81 % LTHR).
WORKOUT_RECOVERY_POWER_BAND = (0.40, 0.55)
WORKOUT_RECOVERY_HR_BAND = (0.65, 0.80)
#: Aufwärmen: oberes Z1 bis unteres Z2.
WORKOUT_WARMUP_POWER_BAND = (0.50, 0.70)
WORKOUT_WARMUP_HR_BAND = (0.70, 0.85)
#: Schwelle (Hügel-Boss): Coggan Z4 95–105 % FTP, Friel Z4/Z5a 94–102 % LTHR.
WORKOUT_THRESHOLD_POWER_BAND = (0.95, 1.05)
WORKOUT_THRESHOLD_HR_BAND = (0.94, 1.02)
#: Sweet Spot: 88–94 % FTP (wie im Quest-Text), Friel oberes Z3 89–94 % LTHR.
WORKOUT_SWEET_SPOT_POWER_BAND = (0.88, 0.94)
WORKOUT_SWEET_SPOT_HR_BAND = (0.89, 0.94)
#: VO2max: Coggan Z5 106–120 % FTP, Friel Z5b 103–106 % LTHR.
WORKOUT_VO2MAX_POWER_BAND = (1.06, 1.20)
WORKOUT_VO2MAX_HR_BAND = (1.03, 1.06)
#: Sprint [s] und Mindestpause dazwischen [min] (wie im Quest-Text).
WORKOUT_SPRINT_S = 15
WORKOUT_SPRINT_REST_MIN = 4
#: Richtwert der Sprint-Leistung im Modell; ausgegeben wird er nicht (FIT: offenes
#: Ziel, ZWO: MaxEffort — beim Vollsprint zählt „alles", keine Zahl).
#: Coggan Z7 „neuromuskulär" > 150 % FTP.
WORKOUT_SPRINT_POWER = 1.50
