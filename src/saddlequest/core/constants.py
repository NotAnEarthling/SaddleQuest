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

#: Frische („Mana"), unter der harte Quests gesperrt werden (Gate 1 —
#: die Übertrainings-Bremse aus §14). Einheit wie der Effort-Score.
FRESHNESS_BLOCK_THRESHOLD = -10.0

#: Ziel-Härteanteil der Trainingstage (~80 % locker / 20 % hart, Gate 2).
HARD_SHARE_TARGET = 0.2

#: Mindest-Historie [Tage], bevor der Frische-Gate greift. Die Kennzahlen
#: starten bei 0/0 — in den ersten Wochen ist die Frische strukturell negativ
#: und bedeutungslos (klassisches PMC-Verhalten). Bis dahin schützen die
#: einfachen Regeln (zwei harte Tage, gestern hart).
MIN_FRESHNESS_GATE_HISTORY_DAYS = 14


# --- Performance-Management (PROJECT.md §9) ------------------------------------

#: Zeitkonstante der Form/Fitness [Tage] — träger 42-Tage-Schnitt,
#: treibt die Form-Stufe (und liefert die Hysterese aus §6 gratis mit).
FITNESS_TIME_CONSTANT_DAYS = 42

#: Zeitkonstante der Ermüdung/Fatigue [Tage] — schneller 7-Tage-Schnitt.
FATIGUE_TIME_CONSTANT_DAYS = 7
