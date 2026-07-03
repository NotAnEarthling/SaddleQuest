"""Zeitreihen-Helfer des Domänen-Kerns (Resampling, Glättung).

Gemeinsame Basis für Effort-Score (Glättung vor der Normalisierung) und
FTP-Schätzung (rollende Bestwert-Fenster) — eine Implementierung, keine Kopien.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime


def resample_1hz(power_w: Sequence[float], times: Sequence[datetime]) -> list[float]:
    """Bringt Segment-Watt auf eine 1-Hz-Serie.

    `power_w[i]` beschreibt das Segment zwischen `times[i-1]` und `times[i]`
    (Konvention aus `physics.estimate_ride_power`; `power_w[0]` wird ignoriert).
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


def rolling_mean(values: list[float], window: int) -> list[float]:
    """Rolling Average über die letzten `window` Werte (kürzer am Serienanfang)."""
    result: list[float] = []
    running_sum = 0.0
    for i, v in enumerate(values):
        running_sum += v
        if i >= window:
            running_sum -= values[i - window]
        result.append(running_sum / min(i + 1, window))
    return result
