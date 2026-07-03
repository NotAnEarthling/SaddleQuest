"""Physik-Modell: geschätzte Leistung pro Trackpunkt (PROJECT.md §8).

    P ≈ (Crr · m · g · cos θ) · v      Rollwiderstand
      + (½ · ρ · CdA · v³)             Luftwiderstand
      + (m · g · sin θ · v)            Steigung (bergauf +, bergab −)

Leistung wird nach unten auf 0 geklemmt: Bergabrollen zählt ~0 W,
kein XP-Farmen durch Abfahrten (PROJECT.md §8 „Automatisch fair").
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from .constants import (
    AIR_DENSITY_KGPM3,
    CDA_DEFAULTS,
    CRR_DEFAULTS,
    GRAVITY_MPS2,
    MAX_ABS_GRADE,
    MAX_SEGMENT_GAP_S,
    BikeType,
    Surface,
)
from .models import TrackPoint

_EARTH_RADIUS_M = 6_371_000.0


@dataclass(frozen=True, slots=True)
class PhysicsParams:
    """Eingaben des Leistungsmodells für eine Fahrt.

    `total_mass_kg` = Fahrer + Rad (+ Gepäck) — der größte Hebel (PROJECT.md §16).
    Crr/CdA kommen üblicherweise über `params_for` aus den zentralen Startwerten.
    """

    total_mass_kg: float
    crr: float
    cda_m2: float
    air_density_kgpm3: float = AIR_DENSITY_KGPM3


def params_for(
    bike_type: BikeType, surface: Surface, total_mass_kg: float
) -> PhysicsParams:
    """Baut PhysicsParams aus Radtyp + Untergrund mit den Startwerten aus §8."""
    if total_mass_kg <= 0:
        raise ValueError(f"Gesamtgewicht muss positiv sein, war {total_mass_kg}")
    return PhysicsParams(
        total_mass_kg=total_mass_kg,
        crr=CRR_DEFAULTS[surface],
        cda_m2=CDA_DEFAULTS[bike_type],
    )


def estimate_power_w(speed_mps: float, grade: float, params: PhysicsParams) -> float:
    """Geschätzte Leistung [W] für einen Moment mit Geschwindigkeit und Steigung.

    `grade` ist das Steigungsverhältnis Δh / horizontale Distanz (0,05 = 5 %).
    Ergebnis ist auf >= 0 geklemmt.
    """
    if speed_mps <= 0:
        return 0.0
    theta = math.atan(grade)
    m_g = params.total_mass_kg * GRAVITY_MPS2
    rolling = params.crr * m_g * math.cos(theta) * speed_mps
    air = 0.5 * params.air_density_kgpm3 * params.cda_m2 * speed_mps**3
    climbing = m_g * math.sin(theta) * speed_mps
    return max(0.0, rolling + air + climbing)


def estimate_ride_power(
    points: Sequence[TrackPoint], params: PhysicsParams
) -> list[float]:
    """Geschätzte Watt pro Trackpunkt (Wert i beschreibt das Segment i-1 → i).

    - Erster Punkt: 0 W (kein Segment davor).
    - Geschwindigkeit: aus der Datei, falls vorhanden (FIT), sonst aus
      Positionsdelta / Zeitdelta (GPX).
    - Steigung: Höhendelta / Distanz, gekappt auf ±MAX_ABS_GRADE gegen
      GPS-/Höhenrauschen; ohne Höhendaten wird flach angenommen.
    - Zeitlücken > MAX_SEGMENT_GAP_S gelten als Stopp/Pause → 0 W.
    """
    watts = [0.0]
    for prev, curr in zip(points, points[1:]):
        dt_s = (curr.time - prev.time).total_seconds()
        if dt_s <= 0 or dt_s > MAX_SEGMENT_GAP_S:
            watts.append(0.0)
            continue

        distance_m = _haversine_m(
            prev.latitude_deg, prev.longitude_deg, curr.latitude_deg, curr.longitude_deg
        )
        speed_mps = curr.speed_mps if curr.speed_mps is not None else distance_m / dt_s

        if (
            distance_m > 0
            and prev.elevation_m is not None
            and curr.elevation_m is not None
        ):
            grade = (curr.elevation_m - prev.elevation_m) / distance_m
            grade = max(-MAX_ABS_GRADE, min(MAX_ABS_GRADE, grade))
        else:
            grade = 0.0

        watts.append(estimate_power_w(speed_mps, grade, params))
    return watts


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Großkreis-Distanz zweier Koordinaten [m]."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = phi2 - phi1
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * _EARTH_RADIUS_M * math.asin(math.sqrt(a))
