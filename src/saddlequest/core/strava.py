"""Strava-Import: Activity-Streams -> Ride (reine Abbildung, kein HTTP/OAuth).

Strava liefert eine Fahrt nicht als Datei, sondern als parallele **Streams**
(``time``, ``latlng``, ``altitude``, ``heartrate``, ``watts``, ``velocity_smooth``)
— alle über den Index synchron zu ``time``. Diese Funktion bildet sie auf die
interne ``Ride``-Struktur ab, damit ab hier dieselbe Pipeline greift wie für
GPX/FIT/TCX. Das eigentliche Holen der Streams (OAuth, HTTP, Rate-Limits) lebt
getrennt in ``adapters/strava.py`` — dieser Kern bleibt rein und testbar.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta, timezone

from .models import Ride, TrackPoint


def ride_from_streams(
    streams: Mapping[str, Sequence],
    start_time: datetime,
    *,
    name: str | None = None,
    power_is_measured: bool = True,
) -> Ride:
    """Baut eine ``Ride`` aus Strava-Activity-Streams.

    ``streams`` bildet Stream-Typ → Werteliste ab (alle index-synchron zu
    ``time``). ``time`` (Sekunden ab Start) und ``latlng`` (``[lat, lon]``) sind
    Pflicht — ohne Position ist ein Punkt fürs Scoring wertlos und wird
    übersprungen. ``power_is_measured=False`` (Strava ``device_watts == False``)
    verwirft **geschätzte** Watt, damit die Pipeline ehrlich auf die GPS-Physik
    zurückfällt statt Strava-Schätzwatt als Messung zu deuten (§15).
    """
    start = _as_utc(start_time)
    times = streams.get("time") or []
    latlng = streams.get("latlng") or []
    altitude = streams.get("altitude") or []
    heartrate = streams.get("heartrate") or []
    watts = streams.get("watts") or []
    velocity = streams.get("velocity_smooth") or []

    points: list[TrackPoint] = []
    for i, offset in enumerate(times):
        pos = latlng[i] if i < len(latlng) else None
        if offset is None or not pos or pos[0] is None or pos[1] is None:
            continue
        power = watts[i] if (power_is_measured and i < len(watts)) else None
        hr = heartrate[i] if i < len(heartrate) else None
        points.append(
            TrackPoint(
                time=start + timedelta(seconds=float(offset)),
                latitude_deg=float(pos[0]),
                longitude_deg=float(pos[1]),
                elevation_m=_at(altitude, i),
                speed_mps=_at(velocity, i),
                heart_rate_bpm=int(hr) if hr is not None else None,
                power_w=float(power) if power is not None else None,
            )
        )

    if not points:
        raise ValueError(
            "Strava-Streams enthalten keine verwertbaren Punkte (Zeit/Position fehlen)"
        )
    points.sort(key=lambda tp: tp.time)
    return Ride(points=tuple(points), name=name, source_format="strava")


def _at(seq: Sequence, i: int) -> float | None:
    """Wert an Index i als float, sofern vorhanden und nicht None."""
    if i < len(seq) and seq[i] is not None:
        return float(seq[i])
    return None


def _as_utc(dt: datetime) -> datetime:
    """Normalisiert auf zeitzonen-bewusstes UTC (naive Zeiten gelten als UTC)."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)
