"""Verdichtete Zeitreihe einer Fahrt für die Detailansicht (Karte + Kurven, §3).

Bis hierher warf die Pipeline die Trackpunkte nach dem Verbuchen weg — die
DB trug nur abgeleitete Kennzahlen (models.py). Für die Traineranalyse
(gefahrene Route auf der Karte, Höhen-/Watt-/Puls-Kurve) braucht es die
Geometrie aber wieder. Nicht die volle Rohaufzeichnung: Eine Ausfahrt hat
schnell tausende Sekundenpunkte, und der Pi 3 B+ soll die Serie klein an den
Browser liefern. Leaflet zeichnet eine 400-Punkt-Route so flüssig wie eine
4000-Punkt-Route, nur ohne die Payload — also VERDICHTEN.

Rein funktional (kein Web, keine DB): Punkte rein → Samples raus. Die
JSON-Verpackung für Spalte und Endpoint macht die Service-Schicht.

EHRLICHKEIT (§3): Ein Kanal, der in der Datei fehlt (keine Höhe, kein Puls,
E-Bike ohne ehrliche Watt), bleibt None und wird nicht erfunden. Die Watt
werden von außen hereingereicht, weil nur die Service-Schicht weiß, ob sie
ehrlich sind (Powermeter/Physik ja, E-Bike-Schätzung nein — §8).

Zweite Ehrlichkeits-Falle, per echter Fahrt gefunden (02.10.2026): Der
gleichmäßige Stride verdichtet NUR die Kurve, nicht die daraus abgeleitete
Achsen-Beschriftung. Läse die Oberfläche "Watt 0–X W" einfach aus Min/Max der
verdichteten Stichprobe, fiele ein echter Spitzenwert, der zufällig zwischen
zwei Stichproben-Indizes liegt, unter den Tisch — die Zahl wäre KLEINER als
die Wahrheit, obwohl sie absolut daherkommt. `track_extents()` liefert darum
Min/Max separat aus den VOLLEN Punkten, unabhängig von der Verdichtung.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from .constants import MAX_TRACK_POINTS
from .models import TrackPoint
from .speed import speed_series_mps


@dataclass(frozen=True, slots=True)
class TrackSample:
    """Ein verdichteter Punkt der gespeicherten Zeitreihe.

    `t_s` ist der Abstand zum Fahrtbeginn in Sekunden (die absolute Startzeit
    steht schon an der Fahrt). `speed_mps` ist immer gesetzt (0 im Stand),
    alles andere ist None, wo die Datei nichts hergab.
    """

    t_s: int
    lat: float
    lon: float
    ele_m: float | None
    speed_mps: float
    hr_bpm: int | None
    power_w: float | None


def _sample_indices(n: int, max_points: int) -> list[int]:
    """Bis zu `max_points` gleichmäßig verteilte Indizes aus [0, n), erster und
    letzter garantiert dabei.

    Gleichmäßiger Stride statt Douglas-Peucker: Die Kurven (Höhe/Watt/Puls über
    die Zeit) wollen eine gleichmäßige Zeitachse; eine geometrie-optimierte
    Auswahl verdichtete gerade Abschnitte weg und verzerrte sie. Für die
    Kartenlinie reicht der Stride optisch aus. Näher justierbar (§21).
    """
    if n <= max_points:
        return list(range(n))
    # round() über den Bruch trifft 0 und n-1 exakt; Duplikate an den Rändern
    # dedupliziert das dict, die Reihenfolge bleibt (Python 3.7+).
    seen = {round(i * (n - 1) / (max_points - 1)): None for i in range(max_points)}
    return sorted(seen)


def compress_track(
    points: Sequence[TrackPoint],
    watts: Sequence[float] | None = None,
    *,
    max_points: int = MAX_TRACK_POINTS,
) -> list[TrackSample]:
    """Trackpunkte → verdichtete Samples (Karte + Kurven, §3).

    - `watts`: ehrliche Watt pro Punkt (Powermeter oder Physik-Schätzung),
      gleich lang wie `points`. None, wenn es keine ehrliche Watt-Serie gibt
      (E-Bike ohne Powermeter, §8) — dann tragen alle Samples power_w=None.
    - Tempo kommt aus `speed.speed_series_mps` (Gerätetempo bevorzugt, sonst
      aus Positionsdeltas; Stopps/Teleports = 0). Immer vorhanden.
    - Koordinaten auf 5 Nachkommastellen (~1 m) gerundet — genug für die
      Route, spart Payload. Höhe auf 0,1 m, Watt auf ganze Watt.

    Wirft ValueError, wenn `watts` nicht zu `points` passt — ein solcher
    Versatz würde stumm die falschen Watt an die falsche Stelle der Karte
    malen.
    """
    if not points:
        return []
    if watts is not None and len(watts) != len(points):
        raise ValueError("watts muss genauso lang sein wie points")

    speeds = speed_series_mps(points)
    start = points[0].time

    samples: list[TrackSample] = []
    for i in _sample_indices(len(points), max_points):
        p = points[i]
        samples.append(
            TrackSample(
                t_s=int((p.time - start).total_seconds()),
                lat=round(p.latitude_deg, 5),
                lon=round(p.longitude_deg, 5),
                ele_m=None if p.elevation_m is None else round(p.elevation_m, 1),
                speed_mps=round(speeds[i], 2),
                hr_bpm=p.heart_rate_bpm,
                power_w=None if watts is None else round(watts[i]),
            )
        )
    return samples


@dataclass(frozen=True, slots=True)
class TrackExtents:
    """Echte Min/Max je Kanal über die VOLLE Fahrt (s. Kopfkommentar).

    `speed_mps` ist immer gesetzt (wie bei TrackSample). Die übrigen Kanäle
    sind None, wenn KEIN Punkt der Fahrt sie trägt — nicht erfunden (§3).
    """

    speed_mps: tuple[float, float]
    ele_m: tuple[float, float] | None
    power_w: tuple[float, float] | None
    hr_bpm: tuple[int, int] | None


def _extent(values: Sequence[float | int | None]) -> tuple[float, float] | None:
    present = [v for v in values if v is not None]
    if not present:
        return None
    return (min(present), max(present))


def track_extents(
    points: Sequence[TrackPoint], watts: Sequence[float] | None = None
) -> TrackExtents:
    """Min/Max je Kanal aus ALLEN Punkten — unabhängig von `compress_track`s
    Verdichtung, damit eine Achsen-Beschriftung nie unter der Wahrheit bleibt.

    Dieselben Quellen wie `compress_track` (Tempo aus `speed_series_mps`, Watt
    von außen hereingereicht) — nur ohne die Stride-Auswahl.
    """
    if not points:
        raise ValueError("points darf nicht leer sein")
    if watts is not None and len(watts) != len(points):
        raise ValueError("watts muss genauso lang sein wie points")

    speeds = speed_series_mps(points)
    return TrackExtents(
        speed_mps=(min(speeds), max(speeds)),
        ele_m=_extent([p.elevation_m for p in points]),
        power_w=_extent(watts) if watts is not None else None,
        hr_bpm=_extent([p.heart_rate_bpm for p in points]),
    )
