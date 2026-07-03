"""FTP-Schätzung aus den besten Momenten echter Fahrten (PROJECT.md §7).

Die Aufnahmeprüfung liest KAPAZITÄT, nicht Tagestempo: Einstufung erfolgt
nicht nach dem Durchschnitt, sondern nach den besten 5- und 20-Minuten-
Anstrengungen der (ersten drei) Fahrten. So bleibt „fahr wie du willst"
erhalten, ohne Fehleinstufung.

Design-Regel aus §7: konservativ einstufen, schnell befördern — deshalb
gilt die 20-Min-Anstrengung als primäre Quelle (verlässlichster Schwellen-
Prädiktor) und der 5-Min-Fallback ist bewusst vorsichtig übersetzt.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from .constants import (
    BEST_EFFORT_LONG_WINDOW_S,
    BEST_EFFORT_SHORT_WINDOW_S,
    FTP_FROM_5MIN_FACTOR,
    FTP_FROM_20MIN_FACTOR,
)
from .models import Ride
from .physics import PhysicsParams, estimate_ride_power
from .series import resample_1hz


@dataclass(frozen=True, slots=True)
class BestEfforts:
    """Beste mittlere Leistungen über die Standard-Fenster (None = Fahrt(en) zu kurz)."""

    best_5min_w: float | None
    best_20min_w: float | None


def best_effort_w(
    power_w: Sequence[float], times: Sequence[datetime], window_s: int
) -> float | None:
    """Beste mittlere Leistung [W] über ein rollendes Fenster von `window_s` Sekunden.

    None, wenn die Fahrt kürzer als das Fenster ist.
    """
    series = resample_1hz(power_w, times)
    window = int(window_s)
    if len(series) < window:
        return None
    window_sum = sum(series[:window])
    best = window_sum
    for i in range(window, len(series)):
        window_sum += series[i] - series[i - window]
        if window_sum > best:
            best = window_sum
    return best / window


def best_efforts(
    rides: Sequence[tuple[Sequence[float], Sequence[datetime]]],
) -> BestEfforts:
    """Beste 5-/20-Min-Anstrengung über mehrere Fahrten (z. B. die Aufnahmeprüfung)."""
    fives = [best_effort_w(p, t, BEST_EFFORT_SHORT_WINDOW_S) for p, t in rides]
    twenties = [best_effort_w(p, t, BEST_EFFORT_LONG_WINDOW_S) for p, t in rides]
    return BestEfforts(
        best_5min_w=max((v for v in fives if v is not None), default=None),
        best_20min_w=max((v for v in twenties if v is not None), default=None),
    )


def estimate_ftp_w(efforts: BestEfforts) -> float:
    """Persönliche Schwelle [W] aus den besten Anstrengungen.

    Primär 95 % der besten 20-Min-Leistung (Standard der Trainingslehre);
    ohne 20-Min-Anstrengung konservativer 5-Min-Fallback.
    """
    if efforts.best_20min_w is not None:
        return FTP_FROM_20MIN_FACTOR * efforts.best_20min_w
    if efforts.best_5min_w is not None:
        return FTP_FROM_5MIN_FACTOR * efforts.best_5min_w
    raise ValueError(
        "Keine Anstrengung von mindestens 5 Minuten gefunden — FTP nicht schätzbar"
    )


def ftp_from_rides(rides: Sequence[Ride], params: PhysicsParams) -> float:
    """Komfortfunktion Aufnahmeprüfung: Fahrten rein -> geschätzte FTP raus."""
    if not rides:
        raise ValueError("Mindestens eine Fahrt nötig")
    pairs = [
        (estimate_ride_power(r.points, params), [p.time for p in r.points])
        for r in rides
    ]
    return estimate_ftp_w(best_efforts(pairs))
