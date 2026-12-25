"""Nachträgliche Korrektur einer gespeicherten Fahrt (§3: ehrliche Zahlen).

Anlass (echte Fahrt, 19.12.2026): GPS-Höhensprünge machten aus einer flachen
5,3-km-Runde 318 Höhenmeter und einen Effort von 142. Die Physik-Schätzung
(§8) rechnet jeden Phantom-Anstieg als Kletterarbeit — die Fahrt war zu hart
bewertet, ohne dass jemand härter gefahren wäre.

Die Rohdatei ist nach dem Upload gelöscht (services.process_upload). Was
bleibt, ist die verdichtete Zeitreihe (core/track.py, ≤ MAX_TRACK_POINTS
Punkte). Darauf arbeitet dieses Modul:

- `smooth_elevations`: Höhenprofil entrauschen (Median → Steigungskappung →
  gleitendes Mittel, alles über die STRECKE, nicht über die Punktzahl — im
  Stand liegen viele Punkte auf demselben Fleck).
- `points_from_track`: die verdichtete Serie zurück in 1-Hz-Trackpunkte
  verwandeln, damit dieselbe Physik wie beim Upload darauf laufen kann
  (ihre Stopp-Erkennung wertet Lücken > MAX_SEGMENT_GAP_S als Pause).

Rein funktional (kein Web, keine DB): Zahlen rein → Zahlen raus.

EHRLICHKEIT: Das Ergebnis ist eine Näherung aus der verdichteten Serie, nicht
die Rechnung über die volle Aufzeichnung. Darum läuft die Korrektur nur auf
ausdrücklichen Wunsch des Nutzers, und die Rohhöhen bleiben erhalten
(services: `ele_raw` im Track), sodass jede Glättung wieder vom Original ausgeht.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta
from statistics import median

from .constants import (
    ELEVATION_MAX_GRADE,
    ELEVATION_MEDIAN_WINDOW_M,
    ELEVATION_SMOOTHING_WINDOW_M,
    RESAMPLE_MAX_GAP_FACTOR,
)
from .models import TrackPoint
from .physics import haversine_m


def cumulative_distance_m(lat: Sequence[float], lon: Sequence[float]) -> list[float]:
    """Laufende Strecke [m] je Punkt, beginnend bei 0."""
    if len(lat) != len(lon):
        raise ValueError("lat und lon müssen gleich lang sein")
    dist = [0.0] * len(lat)
    for i in range(1, len(lat)):
        dist[i] = dist[i - 1] + haversine_m(lat[i - 1], lon[i - 1], lat[i], lon[i])
    return dist


def _window_indices(dist: Sequence[float], i: int, half_m: float) -> tuple[int, int]:
    """[lo, hi) der Punkte mit |dist - dist[i]| <= half_m (dist ist monoton)."""
    return bisect_left(dist, dist[i] - half_m), bisect_right(dist, dist[i] + half_m)


def smooth_elevations(
    lat: Sequence[float],
    lon: Sequence[float],
    ele: Sequence[float | None],
    *,
    median_window_m: float = ELEVATION_MEDIAN_WINDOW_M,
    max_grade: float = ELEVATION_MAX_GRADE,
    smoothing_window_m: float = ELEVATION_SMOOTHING_WINDOW_M,
) -> list[float | None]:
    """Geglättetes Höhenprofil, gleich lang wie `ele`.

    Drei Schritte, alle über die gefahrene Strecke:
    1. Median über `median_window_m` — wirft einzelne Sprünge weg.
    2. Steigungskappung: Von Punkt zu Punkt darf die Höhe höchstens
       `max_grade` × Strecke wandern. Im Stand (Strecke 0) also gar nicht —
       dort entsteht sonst das meiste Phantom-Klettern.
    3. Gleitendes Mittel über `smoothing_window_m` — nimmt das Restzittern.

    Punkte ohne Höhe bleiben None (nichts erfunden, §3); sie zählen für die
    Strecke, aber nicht für die Fenster.
    """
    if not (len(lat) == len(lon) == len(ele)):
        raise ValueError("lat, lon und ele müssen gleich lang sein")
    valid = [i for i, e in enumerate(ele) if e is not None]
    if not valid:
        return list(ele)

    dist_all = cumulative_distance_m(lat, lon)
    dist = [dist_all[i] for i in valid]
    values = [float(ele[i]) for i in valid]  # type: ignore[arg-type]

    # 1. Median
    med: list[float] = []
    for k in range(len(values)):
        lo, hi = _window_indices(dist, k, median_window_m / 2)
        med.append(median(values[lo:hi]))

    # 2. Steigungskappung, vorwärts
    capped = [med[0]]
    for k in range(1, len(med)):
        step = max_grade * (dist[k] - dist[k - 1])
        prev = capped[-1]
        capped.append(min(prev + step, max(prev - step, med[k])))

    # 3. Gleitendes Mittel (Präfixsummen: O(n log n) statt O(n·Fenster))
    prefix = [0.0]
    for v in capped:
        prefix.append(prefix[-1] + v)
    smoothed: list[float] = []
    for k in range(len(capped)):
        lo, hi = _window_indices(dist, k, smoothing_window_m / 2)
        smoothed.append((prefix[hi] - prefix[lo]) / (hi - lo))

    result: list[float | None] = [None] * len(ele)
    for k, i in enumerate(valid):
        result[i] = round(smoothed[k], 1)
    return result


def _lerp(a: float, b: float, f: float) -> float:
    return a + (b - a) * f


def _lerp_opt(a: float | None, b: float | None, f: float) -> float | None:
    if a is None or b is None:
        return a if f < 0.5 else b
    return _lerp(a, b, f)


def points_from_track(
    data: Mapping[str, Sequence], start_time: datetime
) -> tuple[list[TrackPoint], list[int]]:
    """Verdichtete Zeitreihe (Track-JSON) → 1-Hz-Trackpunkte.

    Zwischen zwei gespeicherten Punkten wird linear interpoliert (Ort, Höhe,
    Tempo, Puls, Watt) — aber nur, wenn die Lücke höchstens
    RESAMPLE_MAX_GAP_FACTOR × die typische Lücke beträgt. Eine größere ist
    eine echte Pause und bleibt eine Lücke, die Physik wertet sie als Stopp.

    Rückgabe: (Punkte, Index je gespeichertem Punkt in der Punktliste) — damit
    neu gerechnete Werte wieder an die gespeicherten Stellen zurückfinden.
    """
    t = list(data.get("t") or [])
    lat = list(data.get("lat") or [])
    lon = list(data.get("lon") or [])
    n = len(t)
    if n == 0 or len(lat) != n or len(lon) != n:
        raise ValueError("Track ohne (vollständige) Zeit-/Ortsdaten")

    def channel(key: str) -> list:
        values = data.get(key)
        return list(values) if values is not None and len(values) == n else [None] * n

    ele, speed, hr, power = channel("ele"), channel("speed"), channel("hr"), channel("power")

    gaps = [t[i] - t[i - 1] for i in range(1, n) if t[i] > t[i - 1]]
    max_gap = RESAMPLE_MAX_GAP_FACTOR * median(gaps) if gaps else 0.0

    def point(sec: float, la: float, lo: float, e, s, h, p) -> TrackPoint:
        return TrackPoint(
            time=start_time + timedelta(seconds=sec),
            latitude_deg=la,
            longitude_deg=lo,
            elevation_m=e,
            speed_mps=s,
            heart_rate_bpm=None if h is None else round(h),
            power_w=p,
        )

    points: list[TrackPoint] = []
    anchor: list[int] = []
    for i in range(n):
        if i > 0:
            dt = t[i] - t[i - 1]
            if 1 < dt <= max_gap:
                for step in range(1, int(dt)):
                    f = step / dt
                    points.append(
                        point(
                            t[i - 1] + step,
                            _lerp(lat[i - 1], lat[i], f),
                            _lerp(lon[i - 1], lon[i], f),
                            _lerp_opt(ele[i - 1], ele[i], f),
                            _lerp_opt(speed[i - 1], speed[i], f),
                            _lerp_opt(hr[i - 1], hr[i], f),
                            _lerp_opt(power[i - 1], power[i], f),
                        )
                    )
        anchor.append(len(points))
        points.append(point(t[i], lat[i], lon[i], ele[i], speed[i], hr[i], power[i]))
    return points, anchor
