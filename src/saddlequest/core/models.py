"""Interne Datenstrukturen des Domänen-Kerns.

Bewusst schlank: genau die Felder, die Effort-Scoring & Quest-Verifikation
brauchen. Sensordaten (Herzfrequenz, Power) sind optional — sie werden nur
gelesen, wenn die Datei sie enthält (PROJECT.md §15: kein Sensor-Pairing,
nur lesen was da ist).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta


@dataclass(frozen=True, slots=True)
class TrackPoint:
    """Ein Messpunkt einer Fahrt.

    `time` ist immer zeitzonen-bewusst (UTC). Alles außer Zeit und Position
    kann fehlen, je nachdem was Aufzeichnungsgerät und Dateiformat hergeben.
    """

    time: datetime
    latitude_deg: float
    longitude_deg: float
    elevation_m: float | None = None
    speed_mps: float | None = None
    heart_rate_bpm: int | None = None
    power_w: float | None = None


@dataclass(frozen=True, slots=True)
class Ride:
    """Eine eingelesene Fahrt: chronologisch sortierte Trackpunkte."""

    points: tuple[TrackPoint, ...]
    name: str | None = None
    source_format: str | None = field(default=None)  # "gpx" | "fit" | "tcx"
    #: Sportart, wie die Datei sie deklariert — ROH und unnormalisiert
    #: ("racebike", "mtb_easy", "hike", "Biking", …), None wenn die Datei
    #: nichts sagt. Bewusst nicht auf ein Enum gemappt: Das Vokabular ist
    #: offen und anbieterabhängig, und genau diese Rohwerte sind die einzige
    #: Datenbasis, um später zu sehen, was echte Nutzer hochladen
    #: (PROJECT.md §21). Interpretiert wird sie in core/activity.py.
    sport: str | None = None
    #: Heimtrainer-Fahrt (core/indoor.py): Die Punkte tragen KEINE Weltposition
    #: (Platzhalter 0/0), nur Zeit, Tempo und Messwerte. Karte, Kacheln, OSM,
    #: Wetter und Revier gelten nur für indoor=False.
    indoor: bool = False
    #: Bei Indoor-Fahrten die gefahrene (virtuelle) Distanz [m] aus dem Gerät —
    #: Haversine über die Platzhalter ergäbe 0. Draußen None (Track zählt).
    indoor_distance_m: float | None = None

    @property
    def start_time(self) -> datetime:
        return self.points[0].time

    @property
    def end_time(self) -> datetime:
        return self.points[-1].time

    @property
    def duration(self) -> timedelta:
        return self.end_time - self.start_time

    @property
    def has_heart_rate(self) -> bool:
        return any(p.heart_rate_bpm is not None for p in self.points)

    @property
    def has_power(self) -> bool:
        return any(p.power_w is not None for p in self.points)
