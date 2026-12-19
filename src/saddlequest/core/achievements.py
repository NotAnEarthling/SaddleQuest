"""Achievements: verdiente Abzeichen aus echten Fahrdaten (PROJECT.md §11).

Rein funktional: aggregierte Kennzahlen rein → je Abzeichen Wert + erreichte Stufe
+ Fortschritt zur nächsten raus. Kein DB/Netz/UI. Die Aggregation aus den
Fahrt-Zeilen macht die Service-Schicht und füllt ``AchievementStats``; hier steckt
nur die Definition der Abzeichen und die (testbare) Stufen-Logik.

Fünf Stufen: Bronze → Silber → Gold → Platin → Diamant. Ab Diamant zählt der Wert
weiter, aber es gibt keinen Aufstieg mehr (entschieden mit dem Nutzer). Die
Schwellen sind fundierte Startwerte, keine Endwahrheiten (§21).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum


class Tier(Enum):
    BRONZE = "bronze"
    SILBER = "silber"
    GOLD = "gold"
    PLATIN = "platin"
    DIAMANT = "diamant"


#: Aufsteigende Reihenfolge der Stufen — die Schwellen-Tupel folgen ihr.
TIER_ORDER: tuple[Tier, ...] = (Tier.BRONZE, Tier.SILBER, Tier.GOLD, Tier.PLATIN, Tier.DIAMANT)


@dataclass(frozen=True, slots=True)
class AchievementStats:
    """Aggregierte Kennzahlen eines Nutzers — die Eingabe der Auswertung.

    Distanzen/Höhen in den ANZEIGE-Einheiten der jeweiligen Abzeichen (km bzw.
    Höhenmeter), Zählwerte als Anzahl. Die Service-Schicht füllt das aus den
    Fahrt-Zeilen (weather-JSON, ascent_m, new_gravel_m …) und dem Nutzer
    (explored_areas, POI-Entdeckungen).
    """

    total_distance_km: float = 0.0
    total_ascent_m: float = 0.0
    longest_ride_km: float = 0.0
    rain_km: float = 0.0
    snow_km: float = 0.0
    sun_km: float = 0.0
    cloud_km: float = 0.0  # bewölkt & trocken
    headwind_km: float = 0.0
    cold_rides: int = 0  # Fahrten mit Tiefsttemperatur < 0 °C
    hot_rides: int = 0  # Fahrten mit Höchsttemperatur > 30 °C
    explored_fields: int = 0
    discovered_pois: int = 0
    new_gravel_km: float = 0.0
    night_rides: int = 0
    #: Wartungs-Einträge, die Gold gezahlt haben (Werkstatt) — also durch echtes
    #: Fahren fällige Wartung, nicht beliebig wiederholbare Klicks.
    maintenance_entries: int = 0


@dataclass(frozen=True, slots=True)
class Achievement:
    """Definition eines Abzeichens: Name, Metrik-Zugriff und die fünf Schwellen."""

    id: str
    name: str
    description: str
    group: str
    unit: str  # Anzeige-Einheit: "km" | "Hm" | "Fahrten" | "Felder" | "POIs"
    thresholds: tuple[float, float, float, float, float]  # Bronze … Diamant
    value: Callable[[AchievementStats], float] = field(compare=False)


@dataclass(frozen=True, slots=True)
class AchievementProgress:
    """Stand eines Abzeichens für einen Nutzer."""

    id: str
    name: str
    description: str
    group: str
    unit: str
    value: float
    tier: str | None  # None = noch nicht mal Bronze
    next_threshold: float | None  # None = Diamant erreicht
    progress: float  # 0..1 zur nächsten Stufe (1.0 bei Diamant)
    thresholds: tuple[float, float, float, float, float]


# --- Der Katalog (§11) -------------------------------------------------------
# Schwellen in der jeweiligen Anzeige-Einheit; Reihenfolge Bronze…Diamant.

ACHIEVEMENTS: tuple[Achievement, ...] = (
    # Wetter
    Achievement("rain", "Regenreiter", "Kilometer im Regen gefahren.", "Wetter", "km",
                (25, 100, 300, 750, 1500), lambda s: s.rain_km),
    Achievement("snow", "Schneetreiber", "Kilometer im Schnee gefahren.", "Wetter", "km",
                (5, 20, 60, 150, 400), lambda s: s.snow_km),
    Achievement("sun", "Sonnenanbeter", "Kilometer bei Sonnenschein gefahren.", "Wetter", "km",
                (100, 500, 1500, 4000, 10000), lambda s: s.sun_km),
    Achievement("cloud", "Wolkenschieber", "Kilometer bei bewölktem, trockenem Wetter.",
                "Wetter", "km", (100, 500, 1500, 4000, 10000), lambda s: s.cloud_km),
    Achievement("cold", "Frostbeule", "Fahrten bei unter 0 °C.", "Wetter", "Fahrten",
                (1, 5, 15, 40, 100), lambda s: s.cold_rides),
    Achievement("heat", "Hitzkopf", "Fahrten bei über 30 °C.", "Wetter", "Fahrten",
                (1, 5, 15, 40, 100), lambda s: s.hot_rides),
    # Wind
    Achievement("headwind", "Gegenwind-Bezwinger", "Kilometer gegen spürbaren Gegenwind.",
                "Wind", "km", (50, 200, 600, 1500, 4000), lambda s: s.headwind_km),
    # Distanz & Höhe
    Achievement("distance", "Distanz-Sammler", "Gesamte gefahrene Strecke.", "Distanz & Höhe", "km",
                (100, 500, 2000, 5000, 15000), lambda s: s.total_distance_km),
    Achievement("climb", "Höhenjäger", "Gesamte Höhenmeter (Silber = ein Everest).",
                "Distanz & Höhe", "Hm", (1000, 8848, 30000, 100000, 300000),
                lambda s: s.total_ascent_m),
    Achievement("long_ride", "Langstrecke", "Längste Einzelfahrt.", "Distanz & Höhe", "km",
                (50, 100, 160, 250, 400), lambda s: s.longest_ride_km),
    # Erkundung & Zeit
    Achievement("fields", "Kartograf", "Aufgedeckte Erkundungs-Felder.", "Erkundung & Zeit",
                "Felder", (10, 50, 200, 750, 2500), lambda s: s.explored_fields),
    Achievement("pois", "Entdecker", "Entdeckte Orte auf der Karte.", "Erkundung & Zeit", "POIs",
                (5, 25, 100, 300, 1000), lambda s: s.discovered_pois),
    Achievement("gravel", "Schotter-Pionier", "Neuland-Schotter (neu befahrene Wege).",
                "Erkundung & Zeit", "km", (10, 50, 150, 400, 1000), lambda s: s.new_gravel_km),
    Achievement("night", "Nachtschwärmer", "Fahrten in der Nacht (22–5 Uhr).",
                "Erkundung & Zeit", "Fahrten", (1, 5, 20, 50, 150), lambda s: s.night_rides),
    # Werkstatt
    Achievement("mechanic", "Schrauber", "Fällige Wartungen in der Werkstatt eingetragen.",
                "Werkstatt", "Einträge", (5, 25, 75, 200, 500), lambda s: s.maintenance_entries),
)


def _tier_for(value: float, thresholds: tuple[float, ...]) -> Tier | None:
    """Höchste Stufe, deren Schwelle erreicht ist — oder None (noch nicht Bronze)."""
    reached: Tier | None = None
    for tier, threshold in zip(TIER_ORDER, thresholds):
        if value >= threshold:
            reached = tier
        else:
            break
    return reached


def _clamp01(x: float) -> float:
    return max(0.0, min(1.0, x))


def evaluate(stats: AchievementStats) -> list[AchievementProgress]:
    """Alle Abzeichen für einen Nutzer bewerten: Wert, Stufe, Fortschritt."""
    result: list[AchievementProgress] = []
    for a in ACHIEVEMENTS:
        value = float(a.value(stats))
        tier = _tier_for(value, a.thresholds)
        if tier is None:
            floor, nxt = 0.0, a.thresholds[0]
        elif tier is TIER_ORDER[-1]:
            floor, nxt = a.thresholds[-1], None
        else:
            idx = TIER_ORDER.index(tier)
            floor, nxt = a.thresholds[idx], a.thresholds[idx + 1]
        progress = 1.0 if nxt is None else _clamp01((value - floor) / (nxt - floor))
        result.append(
            AchievementProgress(
                id=a.id,
                name=a.name,
                description=a.description,
                group=a.group,
                unit=a.unit,
                value=round(value, 1),
                tier=tier.value if tier is not None else None,
                next_threshold=nxt,
                progress=round(progress, 3),
                thresholds=a.thresholds,
            )
        )
    return result
