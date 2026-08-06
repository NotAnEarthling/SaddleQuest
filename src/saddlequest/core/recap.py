"""Monats-Rückblick: der Monat in Zahlen, rein aus echten Fahrten (§3, §11).

Ein „Wrapped"-Rückblick, aber ehrlich: Jede Zahl kommt aus verbuchten Fahrten,
nichts wird geschätzt oder geschönt. Auch ein schwacher Monat wird gezeigt
(§3.2 „ehrlicher Spiegel") — als Kapitel, nicht als Versagen. Der Kern rechnet
nur die fahrtbasierten Kennzahlen; Meilensteine, die anderes Wissen brauchen
(neue POIs, abgeschlossene Kampagnen, Level-/Stufen-Sprünge), setzt die
Service-Schicht darüber.

Reines Python: Fahrten rein → Zahlen raus, kein SQLAlchemy, keine Zeitzone.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from .constants import DAILY_XP_CAP


@dataclass(frozen=True, slots=True)
class RecapRide:
    """Was der Rückblick von einer verbuchten Fahrt braucht (ohne Trackpunkte)."""

    day: date
    distance_m: float
    ascent_m: float | None
    moving_time_s: float | None
    effort_score: float | None
    best_20min_w: float | None
    top_speed_mps: float | None


@dataclass(frozen=True, slots=True)
class MonthMetrics:
    """Kern-Kennzahlen eines Monats — die Summen, die man teilen will."""

    ride_count: int
    distance_km: float
    ascent_m: float
    moving_hours: float
    #: Verdiente XP im Monat = Summe der Tages-Scores, je Tag gedeckelt
    #: (DAILY_XP_CAP, §14) — genau das, was der Held im Monat gewonnen hat.
    xp: float


@dataclass(frozen=True, slots=True)
class BestMoment:
    """Die Höhepunkte des Monats — Rekorde gegen dich selbst (§6), nie gegen andere.

    Alle Felder null, wenn der Monat keine Fahrt (oder keine mit Watt/Bewegung)
    hergab — dann verschweigt der Rückblick den Wert, statt eine Null zu feiern.
    """

    longest_ride_km: float | None
    most_ascent_m: float | None  # meiste Höhenmeter einer EINZELNEN Fahrt
    best_20min_w: float | None
    top_speed_kmh: float | None


@dataclass(frozen=True, slots=True)
class MonthlyRecap:
    """Der vollständige fahrtbasierte Rückblick eines Monats plus Vormonat."""

    year: int
    month: int
    metrics: MonthMetrics
    #: Derselbe Satz Kennzahlen für den Vormonat — fürs Hoch/Runter (§3.2).
    previous: MonthMetrics
    best: BestMoment
    #: Hatte der Monat überhaupt eine Fahrt? Sonst zeigt die UI einen leisen
    #: „nichts gefahren"-Zustand statt lauter Nullen.
    has_rides: bool


def month_bounds(year: int, month: int) -> tuple[date, date]:
    """[erster Tag, erster Tag des Folgemonats) — halboffen, wie üblich."""
    start = date(year, month, 1)
    end = date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)
    return start, end


def previous_month(year: int, month: int) -> tuple[int, int]:
    """(Jahr, Monat) des Vormonats — Dezember des Vorjahres beim Januar."""
    return (year - 1, 12) if month == 1 else (year, month - 1)


def _rides_in(rides: Sequence[RecapRide], year: int, month: int) -> list[RecapRide]:
    start, end = month_bounds(year, month)
    return [r for r in rides if start <= r.day < end]


def _metrics(rides: Sequence[RecapRide]) -> MonthMetrics:
    """Kennzahlen einer schon auf den Monat gefilterten Fahrtenliste."""
    distance_m = sum(r.distance_m for r in rides)
    ascent_m = sum(r.ascent_m or 0.0 for r in rides)
    moving_s = sum(r.moving_time_s or 0.0 for r in rides)
    # XP je Tag gedeckelt (§14): erst je Kalendertag summieren, dann kappen.
    per_day: dict[date, float] = {}
    for r in rides:
        if r.effort_score is not None:
            per_day[r.day] = per_day.get(r.day, 0.0) + r.effort_score
    xp = sum(min(score, DAILY_XP_CAP) for score in per_day.values())
    return MonthMetrics(
        ride_count=len(rides),
        distance_km=distance_m / 1000.0,
        ascent_m=ascent_m,
        moving_hours=moving_s / 3600.0,
        xp=xp,
    )


def _best_moment(rides: Sequence[RecapRide]) -> BestMoment:
    """Höhepunkte einer schon auf den Monat gefilterten Fahrtenliste."""

    def best(values: list[float]) -> float | None:
        return max(values) if values else None

    return BestMoment(
        longest_ride_km=best([r.distance_m / 1000.0 for r in rides]),
        most_ascent_m=best([r.ascent_m for r in rides if r.ascent_m is not None]),
        best_20min_w=best([r.best_20min_w for r in rides if r.best_20min_w is not None]),
        top_speed_kmh=best(
            [r.top_speed_mps * 3.6 for r in rides if r.top_speed_mps is not None]
        ),
    )


def monthly_recap(rides: Sequence[RecapRide], year: int, month: int) -> MonthlyRecap:
    """Der fahrtbasierte Rückblick für (year, month), inkl. Vormonatsvergleich."""
    this_month = _rides_in(rides, year, month)
    prev_year, prev_month = previous_month(year, month)
    last_month = _rides_in(rides, prev_year, prev_month)
    return MonthlyRecap(
        year=year,
        month=month,
        metrics=_metrics(this_month),
        previous=_metrics(last_month),
        best=_best_moment(this_month),
        has_rides=bool(this_month),
    )


def months_with_rides(rides: Sequence[RecapRide]) -> list[tuple[int, int]]:
    """Alle (Jahr, Monat) mit mindestens einer Fahrt — neueste zuerst.

    Die Liste, aus der die UI die wählbaren Rückblicke baut. Ein Monat ohne
    Fahrt taucht nicht auf; es gibt für ihn nichts zu erzählen.
    """
    seen = {(r.day.year, r.day.month) for r in rides}
    return sorted(seen, reverse=True)
