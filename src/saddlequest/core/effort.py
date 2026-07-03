"""Effort-Score: von der Watt-Serie zum TSS-artigen Belastungswert (PROJECT.md §8).

Kern des Anti-KOM-Prinzips: NICHT absolute Watt belohnen, sondern gegen die
persönliche Schwelle (FTP) messen. Der Einsteiger, der sich am Berg zerlegt,
bekommt denselben Score wie der Profi auf lockerer Runde (PROJECT.md §3.1).

Rechenweg (Standard-Trainingsmetrik, TSS-artig):
1. Watt-Serie auf 1 Hz bringen (jede Sekunde trägt die Leistung ihres Segments).
2. Glätten: 30-s-Rolling-Average (physiologische Trägheit).
3. Normalisierte Leistung NP = (Mittel der 4. Potenzen)^(1/4)
   — gewichtet harte Spitzen stärker, wie der Körper sie erlebt.
4. Intensitätsfaktor IF = NP / FTP  (relativ zur persönlichen Schwelle).
5. Score = (Dauer_s · NP · IF) / (FTP · 3600) · 100
   → 1 Stunde exakt an der Schwelle = 100 Punkte, für jeden.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from .models import Ride
from .physics import PhysicsParams, estimate_ride_power

#: Glättungsfenster für die normalisierte Leistung [s] — Standardwert der
#: Trainingslehre; tunebar (PROJECT.md §21: Glättungs-Parameter offen).
SMOOTHING_WINDOW_S = 30


@dataclass(frozen=True, slots=True)
class EffortScore:
    """Ergebnis der Belastungsrechnung einer Fahrt."""

    score: float  # TSS-artig: 1 h an der Schwelle = 100
    normalized_power_w: float
    intensity_factor: float  # NP / FTP
    average_power_w: float
    duration_s: float


def effort_score(
    power_w: Sequence[float],
    times: Sequence[datetime],
    ftp_w: float,
) -> EffortScore:
    """Berechnet den Effort-Score aus einer Watt-Serie mit Zeitstempeln.

    `power_w[i]` beschreibt das Segment zwischen `times[i-1]` und `times[i]`
    (Konvention aus `physics.estimate_ride_power`; `power_w[0]` wird ignoriert).
    """
    if ftp_w <= 0:
        raise ValueError(f"FTP muss positiv sein, war {ftp_w}")
    if len(power_w) != len(times):
        raise ValueError("power_w und times müssen gleich lang sein")
    if len(times) < 2:
        raise ValueError("Mindestens zwei Zeitstempel nötig")

    per_second = _resample_1hz(power_w, times)
    duration_s = float(len(per_second))

    smoothed = _rolling_mean(per_second, SMOOTHING_WINDOW_S)
    normalized_power = (sum(p**4 for p in smoothed) / len(smoothed)) ** 0.25
    intensity_factor = normalized_power / ftp_w
    score = (duration_s * normalized_power * intensity_factor) / (ftp_w * 3600.0) * 100.0

    return EffortScore(
        score=score,
        normalized_power_w=normalized_power,
        intensity_factor=intensity_factor,
        average_power_w=sum(per_second) / duration_s,
        duration_s=duration_s,
    )


def effort_score_for_ride(ride: Ride, params: PhysicsParams, ftp_w: float) -> EffortScore:
    """Komfortfunktion: Fahrt rein -> Score raus (Physik + Normalisierung)."""
    watts = estimate_ride_power(ride.points, params)
    times = [p.time for p in ride.points]
    return effort_score(watts, times, ftp_w)


def _resample_1hz(power_w: Sequence[float], times: Sequence[datetime]) -> list[float]:
    """Bringt die Segment-Watt auf eine 1-Hz-Serie.

    Jede Sekunde eines Segments trägt dessen Leistung; Segmente mit
    nicht-positiver Dauer werden übersprungen. Sekundenbruchteile werden
    auf ganze Sekunden gerundet — bei ±15–20 % Modellunschärfe unkritisch.
    """
    series: list[float] = []
    for i in range(1, len(times)):
        seconds = round((times[i] - times[i - 1]).total_seconds())
        if seconds <= 0:
            continue
        series.extend([power_w[i]] * seconds)
    if not series:
        raise ValueError("Fahrt hat keine positive Dauer")
    return series


def _rolling_mean(values: list[float], window: int) -> list[float]:
    """Rolling Average über die letzten `window` Werte (kürzer am Serienanfang)."""
    result: list[float] = []
    running_sum = 0.0
    for i, v in enumerate(values):
        running_sum += v
        if i >= window:
            running_sum -= values[i - window]
        result.append(running_sum / min(i + 1, window))
    return result
