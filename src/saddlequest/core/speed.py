"""Tempo-Kennzahlen aus Trackpunkten: Serie, Bewegungszeit, Spitzen (§3).

Warum ein eigenes Modul: Tempo wird an Stellen gebraucht, die nichts
miteinander zu tun haben — die Sportart-Prüfung (ist das überhaupt Radfahren?,
activity.py), die Watt-Schätzung (physics.py, dort tief in die Rechnung
verwoben) und die Kennzahlen für den Nutzer (Schnitt, Spitze). Eine
Implementierung, keine Kopien.

GPS-RAUSCHEN IST HIER DAS GANZE PROBLEM. Die Rohserie taugt für keine der
Kennzahlen, die ein Mensch lesen will:

- Eine rohe HÖCHSTGESCHWINDIGKEIT ist Müll. Ein einziger Satelliten-Aussetzer
  erzeugt einen Positionssprung, und schon stehen 90 km/h im Log. Deshalb ist
  die Spitze hier das beste kurze MITTEL (TOP_SPEED_WINDOW_S): Über fünf
  Sekunden mittelt sich ein Ausreißer weg, ein echter Sprint bleibt stehen.
  Das ist faktisch auch das, was Radcomputer anzeigen — der Wert fällt darum
  etwas kleiner aus als die Rohzahl mancher Portale, ist aber der ehrlichere.
- Die BEWEGUNGSZEIT braucht denselben Schutz von der anderen Seite: Laut
  SPEED_JITTER_TOLERANCE_MPS erzeugt 1-Hz-Rauschen bis 4 m/s Scheintempo — wer
  an der Ampel steht, „führe" nach der Rohserie mit bis zu 14 km/h. Erst über
  ein geglättetes Tempo steht ein Stehender auch still.
"""

from __future__ import annotations

from collections.abc import Sequence

from .constants import (
    MAX_PLAUSIBLE_SPEED_MPS,
    MAX_SEGMENT_GAP_S,
    MOVING_MIN_SPEED_MPS,
    SPEED_SMOOTHING_WINDOW_S,
)

# best_effort_w ist trotz des Namens eine generische Bestwert-Funktion über ein
# rollendes Fenster (api/services/rides.py nutzt sie bereits für Herzfrequenz): Sie
# resampelt auf 1 Hz und liefert None, wenn die Fahrt kürzer als das Fenster
# ist — genau der „zu kurz zum Messen"-Fall.
from .ftp import best_effort_w
from .models import TrackPoint
from .physics import haversine_m
from .series import resample_1hz, rolling_mean


def speed_series_mps(points: Sequence[TrackPoint]) -> list[float]:
    """Tempo je Trackpunkt [m/s] (Wert i beschreibt das Segment i-1 → i).

    Folgt der Konvention aus `physics.estimate_ride_power`: erster Punkt 0,
    Stopps und Zeitlücken > MAX_SEGMENT_GAP_S zählen 0 (nicht in Bewegung),
    Teleports über MAX_PLAUSIBLE_SPEED_MPS ebenfalls 0 — sonst bastelte ein
    einzelner GPS-Aussetzer eine schnelle Minute oder eine Fantasie-Spitze
    zusammen.

    Bewusst UNGEGLÄTTET: Wer glätten muss, tut es selbst und mit dem Fenster,
    das zu seiner Frage passt. Eine Glättung hier würde jede weitere doppeln.
    """
    speeds = [0.0]
    for prev, curr in zip(points, points[1:]):
        dt_s = (curr.time - prev.time).total_seconds()
        if dt_s <= 0 or dt_s > MAX_SEGMENT_GAP_S:
            speeds.append(0.0)
            continue
        if curr.speed_mps is not None:
            speed_mps = curr.speed_mps  # Gerätetempo (FIT/TCX) ist gefiltert
        else:
            speed_mps = (
                haversine_m(
                    prev.latitude_deg,
                    prev.longitude_deg,
                    curr.latitude_deg,
                    curr.longitude_deg,
                )
                / dt_s
            )
        speeds.append(0.0 if speed_mps > MAX_PLAUSIBLE_SPEED_MPS else speed_mps)
    return speeds


def best_window_speed_mps(points: Sequence[TrackPoint], window_s: int) -> float | None:
    """Schnellstes `window_s`-Mittel der Fahrt [m/s]; None, wenn zu kurz.

    Mit 5 s die ehrliche Höchstgeschwindigkeit, mit 60 s der Unmöglichkeits-
    Check der Sportart-Prüfung — dieselbe Frage, zwei Maßstäbe.
    """
    if len(points) < 2:
        return None
    try:
        return best_effort_w(
            speed_series_mps(points), [p.time for p in points], window_s
        )
    except ValueError:
        # resample_1hz wirft ohne positive Dauer — dann gibt es nichts zu messen.
        return None


def moving_time_s(points: Sequence[TrackPoint]) -> float:
    """Zeit in Bewegung [s] — Pausen, Ampeln und Bäckerei-Stopps raus.

    Grundlage des Netto-Schnitts. Die Bruttodauer (Ende − Start) sagt über das
    Fahren wenig: Eine halbe Stunde an der Bäckerei drückt den Schnitt, ohne
    dass jemand langsamer gefahren wäre.

    Gemessen am GEGLÄTTETEN Tempo, nicht am rohen: Beim Stehen taumelt die
    Rohposition im Rauschen und täuschte Bewegung vor.
    """
    if len(points) < 2:
        return 0.0
    try:
        per_second = resample_1hz(speed_series_mps(points), [p.time for p in points])
    except ValueError:
        return 0.0
    # int(): SPEED_SMOOTHING_WINDOW_S ist eine Sekundenangabe als Float (die
    # Physik vergleicht damit nur), rolling_mean braucht einen Listenindex.
    smoothed = rolling_mean(per_second, int(SPEED_SMOOTHING_WINDOW_S))
    # Jeder Eintrag steht für genau eine Sekunde (resample_1hz).
    return float(sum(1 for v in smoothed if v >= MOVING_MIN_SPEED_MPS))


def average_speed_mps(distance_m: float, moving_s: float) -> float | None:
    """Netto-Schnitt [m/s]; None ohne Bewegungszeit (nichts zu mitteln)."""
    if moving_s <= 0:
        return None
    return distance_m / moving_s
