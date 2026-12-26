"""Heimtrainer-Fahrten (Zwift, MyWhoosh, TrainerRoad, Rolle): erkennen und
ohne Weltposition einlesen.

Eine Indoor-Fahrt ist echtes Training — Watt vom Smart-Trainer und Puls vom
Gurt sind gemessen, Effort, Quests und Zonen gelten also voll (§8/§15). Sie
ist aber KEINE Strecke in der Welt. Die Koordinaten in solchen Dateien sind
virtuell: Watopia liegt mitten im Pazifik, andere Zwift-Welten über echten
Städten (London, New York, Innsbruck). Würde die Pipeline sie wie GPS lesen,
deckte eine Stunde auf der Rolle Kacheln im Ozean oder in Manhattan auf,
fände POIs, Schotter und Wetter an Orten, an denen nie jemand war (§3 „ehrlicher
Spiegel"). Darum: Position weg, Messwerte bleiben.

Erkannt wird in drei Stufen (eine genügt):

1. Die Datei deklariert es: FIT `sub_sport` (virtual_activity, indoor_cycling,
   spin), eine reine Trainings-App als FIT-Hersteller (Zwift, MyWhoosh, …)
   oder ein Sportart-Rohwert wie Stravas "VirtualRide".
2. Die Datei hat GAR KEINE Position, aber Zeit plus Messwerte — das ist eine
   Rolle ohne GPS. Vorher wurde so eine Datei als „keine Trackpunkte"
   abgewiesen.
3. Der Nutzer sagt es beim Hochladen (Schalter „Heimtrainer"), etwa für
   Rouvy, das echte Strecken mit echten Koordinaten nachfährt.

Die Punkte einer Indoor-Fahrt tragen Platzhalter-Positionen (0/0, siehe
INDOOR_PLACEHOLDER_DEG) und IMMER ein Tempo (Gerät, sonst aus der Distanz,
sonst aus den virtuellen Koordinaten, sonst 0). Wer mit Positionen rechnet
(Karte, Kacheln, OSM, Wetter), muss vorher `Ride.indoor` prüfen — die
Service-Schicht tut das an einer Stelle.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from .constants import (
    INDOOR_FIT_MANUFACTURERS,
    INDOOR_FIT_SUB_SPORTS,
    INDOOR_SPORT_KEYWORDS,
    MAX_PLAUSIBLE_SPEED_MPS,
    MAX_SEGMENT_GAP_S,
)
from .models import TrackPoint
from .physics import haversine_m

#: Position der Indoor-Punkte. Kein echter Ort: Nur damit TrackPoint seine
#: Pflichtfelder behält; ausgewertet wird sie nie (Ride.indoor).
INDOOR_PLACEHOLDER_DEG = 0.0


@dataclass(frozen=True, slots=True)
class RawSample:
    """Ein Messpunkt, wie der Parser ihn liest — Position und Distanz optional.

    `distance_m` ist die kumulierte Gerätedistanz (FIT `distance`, TCX
    `DistanceMeters`), bei Rollen das, was der Trainer als gefahren meldet.
    """

    time: datetime
    lat: float | None = None
    lon: float | None = None
    elevation_m: float | None = None
    speed_mps: float | None = None
    heart_rate_bpm: int | None = None
    power_w: float | None = None
    distance_m: float | None = None

    @property
    def has_position(self) -> bool:
        return self.lat is not None and self.lon is not None

    @property
    def has_measurement(self) -> bool:
        return any(
            v is not None
            for v in (self.speed_mps, self.heart_rate_bpm, self.power_w, self.distance_m)
        )


def _matches(value: str | None, keywords: Sequence[str]) -> bool:
    if not value:
        return False
    low = str(value).strip().lower()
    return any(k in low for k in keywords)


def is_indoor_declared(
    sport: str | None = None,
    sub_sport: str | None = None,
    manufacturer: str | None = None,
) -> bool:
    """Sagt die Datei selbst, dass sie von der Rolle stammt? (Stufe 1)"""
    if sub_sport is not None and str(sub_sport).strip().lower() in INDOOR_FIT_SUB_SPORTS:
        return True
    if manufacturer is not None and str(manufacturer).strip().lower() in INDOOR_FIT_MANUFACTURERS:
        return True
    return _matches(sport, INDOOR_SPORT_KEYWORDS) or _matches(sub_sport, INDOOR_SPORT_KEYWORDS)


def _speeds(samples: Sequence[RawSample]) -> list[float]:
    """Tempo je Punkt: Gerät > Distanz-Delta > Delta der virtuellen Koordinaten > 0.

    Wert i beschreibt das Segment i-1 → i (Konvention wie speed.speed_series_mps).
    Lücken über MAX_SEGMENT_GAP_S und Unmögliches zählen 0 (Stand).
    """
    out: list[float] = []
    for i, s in enumerate(samples):
        if s.speed_mps is not None:
            out.append(max(0.0, float(s.speed_mps)))
            continue
        if i == 0:
            out.append(0.0)
            continue
        prev = samples[i - 1]
        dt = (s.time - prev.time).total_seconds()
        if dt <= 0 or dt > MAX_SEGMENT_GAP_S:
            out.append(0.0)
            continue
        if s.distance_m is not None and prev.distance_m is not None:
            v = (s.distance_m - prev.distance_m) / dt
        elif s.has_position and prev.has_position:
            v = haversine_m(prev.lat, prev.lon, s.lat, s.lon) / dt  # type: ignore[arg-type]
        else:
            v = 0.0
        out.append(v if 0.0 <= v <= MAX_PLAUSIBLE_SPEED_MPS else 0.0)
    return out


def indoor_distance_m(samples: Sequence[RawSample], speeds: Sequence[float] | None = None) -> float:
    """Gefahrene (virtuelle) Distanz [m]: Gerätezähler > virtuelle Koordinaten >
    Tempo-Integral. Der Gerätezähler ist kumuliert, also letzter − erster Wert."""
    dist = [s.distance_m for s in samples if s.distance_m is not None]
    if len(dist) >= 2:
        return max(0.0, dist[-1] - dist[0])
    pos = [s for s in samples if s.has_position]
    if len(pos) >= 2:
        return sum(
            haversine_m(a.lat, a.lon, b.lat, b.lon)  # type: ignore[arg-type]
            for a, b in zip(pos, pos[1:])
        )
    speeds = list(speeds) if speeds is not None else _speeds(samples)
    total = 0.0
    for i in range(1, len(samples)):
        dt = (samples[i].time - samples[i - 1].time).total_seconds()
        if 0 < dt <= MAX_SEGMENT_GAP_S:
            total += speeds[i] * dt
    return total


def indoor_points(samples: Sequence[RawSample]) -> tuple[tuple[TrackPoint, ...], float]:
    """Messpunkte → (Trackpunkte ohne Weltposition, Distanz [m]).

    Höhe fällt weg: Bei Zwift & Co. ist sie virtuell, und `ascent_m` speist das
    Revier (§9/§12) — eine Fahrt auf der Rolle sagt nichts über das Gelände vor
    der Haustür. Puls und Watt bleiben unverändert.
    """
    ordered = sorted(samples, key=lambda s: s.time)
    speeds = _speeds(ordered)
    points = tuple(
        TrackPoint(
            time=s.time,
            latitude_deg=INDOOR_PLACEHOLDER_DEG,
            longitude_deg=INDOOR_PLACEHOLDER_DEG,
            elevation_m=None,
            speed_mps=speeds[i],
            heart_rate_bpm=s.heart_rate_bpm,
            power_w=s.power_w,
        )
        for i, s in enumerate(ordered)
    )
    return points, indoor_distance_m(ordered, speeds)


def indoor_moving_time_s(points: Sequence[TrackPoint], moving_from_speed_s: float) -> float:
    """Bewegungszeit einer Indoor-Fahrt [s].

    Meldet der Trainer ein Tempo, gilt die normale Rechnung (speed.moving_time_s,
    hier hereingereicht). Ohne Tempo (reine Watt-/Puls-Aufzeichnung) zählt jede
    Sekunde mit Tretleistung > 0; ohne Watt die ganze Dauer — auf der Rolle
    steht man selten an der Ampel.
    """
    if moving_from_speed_s > 0:
        return moving_from_speed_s
    if len(points) < 2:
        return 0.0
    if any(p.power_w is not None for p in points):
        total = 0.0
        for a, b in zip(points, points[1:]):
            dt = (b.time - a.time).total_seconds()
            if 0 < dt <= MAX_SEGMENT_GAP_S and (b.power_w or 0.0) > 0:
                total += dt
        return total
    return (points[-1].time - points[0].time).total_seconds()
