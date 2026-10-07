"""Physik-Modell: geschätzte Leistung pro Trackpunkt (PROJECT.md §8).

    P ≈ (Crr · m · g · cos θ) · v                   Rollwiderstand
      + (½ · ρ · CdA · v_Luft · |v_Luft| · v)        Luftwiderstand
      + (m · g · sin θ · v)                          Steigung (bergauf +, bergab −)

v ist das Boden-Tempo; v_Luft = v + Gegenwind-Komponente (PROJECT.md §20
„Wind-Korrektur", 07.10.2026 ergänzt). Ohne Windangabe ist v_Luft = v, und
die Formel ist exakt die alte (v_Luft·|v_Luft| = v² für v ≥ 0) — eine Fahrt
ohne Wetterdaten rechnet sich also unverändert, keine stille Verschiebung
bestehender Werte. Das Quadrat trägt bewusst das Vorzeichen von v_Luft mit
(statt schlicht v_Luft²): bei starkem Rückenwind kann v_Luft negativ werden
(der Fahrtwind kommt von hinten) — dann WIRD der Luftterm negativ, die Luft
schiebt an, statt zu bremsen. Ohne das Vorzeichen würde selbst ein Orkan im
Rücken fälschlich als Luftwiderstand gezählt.

Leistung wird nach unten auf 0 geklemmt: Bergabrollen (und auch ein Rückenwind,
der mehr „schiebt" als Rollen+Steigung kosten) zählt ~0 W, kein XP-Farmen
durch Abfahrten oder Sturm im Rücken (PROJECT.md §8 „Automatisch fair").
"""

from __future__ import annotations

import math
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass, replace

from .constants import (
    AIR_DENSITY_KGPM3,
    CDA_DEFAULTS,
    CRR_DEFAULTS,
    GRAVITY_MPS2,
    MAX_ABS_GRADE,
    MAX_PLAUSIBLE_ACCEL_MPS2,
    MAX_PLAUSIBLE_SPEED_MPS,
    MAX_SEGMENT_GAP_S,
    SPEED_JITTER_TOLERANCE_MPS,
    SPEED_SMOOTHING_WINDOW_S,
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


def estimate_power_w(
    speed_mps: float,
    grade: float,
    params: PhysicsParams,
    headwind_mps: float = 0.0,
) -> float:
    """Geschätzte Leistung [W] für einen Moment mit Geschwindigkeit und Steigung.

    `grade` ist das Steigungsverhältnis Δh / horizontale Distanz (0,05 = 5 %).
    `headwind_mps`: Windkomponente ENTGEGEN der Fahrtrichtung [m/s] — positiv
    = Gegenwind, negativ = Rückenwind, 0 (Default) = windstill/unbekannt
    (s. Kopfkommentar für die Vorzeichen-Begründung). Ergebnis ist auf >= 0
    geklemmt.
    """
    if speed_mps <= 0:
        return 0.0
    theta = math.atan(grade)
    m_g = params.total_mass_kg * GRAVITY_MPS2
    rolling = params.crr * m_g * math.cos(theta) * speed_mps
    air_speed = speed_mps + headwind_mps
    air = 0.5 * params.air_density_kgpm3 * params.cda_m2 * air_speed * abs(air_speed) * speed_mps
    climbing = m_g * math.sin(theta) * speed_mps
    return max(0.0, rolling + air + climbing)


def estimate_ride_power(
    points: Sequence[TrackPoint],
    params: PhysicsParams,
    surfaces: Sequence[Surface | None] | None = None,
    headwind_mps: Sequence[float | None] | None = None,
) -> list[float]:
    """Geschätzte Watt pro Trackpunkt (Wert i beschreibt das Segment i-1 → i).

    - Erster Punkt: 0 W (kein Segment davor).
    - `surfaces` (optional, ein Eintrag je Punkt, z. B. aus
      `surfaces.match_surfaces`): überschreibt den Crr je Segment mit dem
      Startwert des erkannten Untergrunds (§8 — der Gravel-Vorteil);
      None-Einträge fallen auf params.crr zurück.
    - `headwind_mps` (optional, ein Eintrag je Punkt, z. B. aus
      `weather.segment_headwind_mps`): Windkomponente entgegen der
      Fahrtrichtung je Segment (§20 „Wind-Korrektur"); None-Einträge (keine
      Wetterstunde) fallen auf windstill zurück — nichts erfunden (§3).
    - Geschwindigkeit: aus der Datei, falls vorhanden (FIT, gerätegefiltert),
      sonst aus Positionsdeltas — dann über SPEED_SMOOTHING_WINDOW_S geglättet,
      weil 1-Hz-GPS-Jitter den konvexen v³-Luftterm sonst systematisch aufbläst.
    - Segmente schneller als MAX_PLAUSIBLE_SPEED_MPS sind GPS-Artefakte
      („Teleport" nach Signalverlust) → 0 W, Glättungsfenster wird geleert.
    - Steigung: Höhendelta / Distanz, gekappt auf ±MAX_ABS_GRADE gegen
      GPS-/Höhenrauschen; ohne Höhendaten wird flach angenommen.
    - Zeitlücken > MAX_SEGMENT_GAP_S gelten als Stopp/Pause → 0 W.
    """
    if surfaces is not None and len(surfaces) != len(points):
        raise ValueError("surfaces muss genauso lang sein wie points")
    if headwind_mps is not None and len(headwind_mps) != len(points):
        raise ValueError("headwind_mps muss genauso lang sein wie points")

    watts = [0.0]
    # Glättungsfenster: jüngste (dt, distanz, start-höhe)-Segmente bis
    # SPEED_SMOOTHING_WINDOW_S. Geschwindigkeit UND Steigung werden übers
    # Fenster gerechnet — ganzzahlige Höhenwerte (Komoot) springen sonst bei
    # 1-s-Segmenten um ganze Meter und erzeugen 20-30 % Scheinsteigung.
    window: deque[tuple[float, float, float | None]] = deque()
    window_dt = 0.0
    window_dist = 0.0

    for i, (prev, curr) in enumerate(zip(points, points[1:]), start=1):
        dt_s = (curr.time - prev.time).total_seconds()
        if dt_s <= 0 or dt_s > MAX_SEGMENT_GAP_S:
            watts.append(0.0)
            window.clear()
            window_dt = window_dist = 0.0
            continue

        distance_m = haversine_m(
            prev.latitude_deg, prev.longitude_deg, curr.latitude_deg, curr.longitude_deg
        )

        if curr.speed_mps is not None:
            # Gerätegeschwindigkeit (FIT) ist gefiltert; Steigung pro Segment.
            speed_mps = curr.speed_mps
            grade_dist_m = distance_m
            grade_start_ele = prev.elevation_m
        else:
            raw_speed = distance_m / dt_s
            if raw_speed > MAX_PLAUSIBLE_SPEED_MPS:
                watts.append(0.0)
                window.clear()
                window_dt = window_dist = 0.0
                continue
            if window_dt > 0 and raw_speed > (
                window_dist / window_dt
                + SPEED_JITTER_TOLERANCE_MPS
                + MAX_PLAUSIBLE_ACCEL_MPS2 * dt_s
            ):
                # GPS-Ausreißer (Drift/Einzelpunkt-Versatz): unplausibler
                # Tempo-Sprung → 0 W; Fenster bleibt als Referenz erhalten.
                watts.append(0.0)
                continue
            window.append((dt_s, distance_m, prev.elevation_m))
            window_dt += dt_s
            window_dist += distance_m
            while len(window) > 1 and window_dt - window[0][0] >= SPEED_SMOOTHING_WINDOW_S:
                old_dt, old_dist, _ = window.popleft()
                window_dt -= old_dt
                window_dist -= old_dist
            speed_mps = window_dist / window_dt
            grade_dist_m = window_dist
            grade_start_ele = window[0][2]

        if (
            grade_dist_m > 0
            and grade_start_ele is not None
            and curr.elevation_m is not None
        ):
            grade = (curr.elevation_m - grade_start_ele) / grade_dist_m
            grade = max(-MAX_ABS_GRADE, min(MAX_ABS_GRADE, grade))
        else:
            grade = 0.0

        seg_params = params
        if surfaces is not None and surfaces[i] is not None:
            seg_params = replace(params, crr=CRR_DEFAULTS[surfaces[i]])

        seg_headwind = headwind_mps[i] if headwind_mps is not None and headwind_mps[i] is not None else 0.0
        watts.append(estimate_power_w(speed_mps, grade, seg_params, seg_headwind))
    return watts


def track_distance_m(points: Sequence[TrackPoint]) -> float:
    """Gesamtdistanz eines Tracks [m] (Haversine über die Punktfolge)."""
    return sum(
        haversine_m(a.latitude_deg, a.longitude_deg, b.latitude_deg, b.longitude_deg)
        for a, b in zip(points, points[1:])
    )


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Großkreis-Distanz zweier Koordinaten [m]."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = phi2 - phi1
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * _EARTH_RADIUS_M * math.asin(math.sqrt(a))
