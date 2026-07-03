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
