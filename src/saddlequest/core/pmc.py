"""Performance-Management: Form, Ermüdung, Frische aus der Belastungs-Historie.

PROJECT.md §9 — die drei versteckten Zahlen:
- Form/Fitness  = träger 42-Tage-Schnitt der Belastung → treibt die Form-Stufe.
- Ermüdung      = schneller 7-Tage-Schnitt → wie müde man ist.
- Frische       = Form − Ermüdung → „Mana" / Erholungszustand.

Der Nutzer sieht diese Zahlen nie direkt, sondern „Mana voll, ein Boss wartet"
bzw. „erschöpft, Zeit zum Regenerieren".

Umsetzung als exponentiell gewichteter gleitender Schnitt (Standard des
Performance-Management-Modells): x_t = x_{t-1} + (Last_t − x_{t-1}) / τ.
Fehlende Tage zählen als Last 0 — Detraining wirkt dadurch automatisch und
STILL (§9: „Woche krank → Form still senken, kein Streak-Bruch-Drama").
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta

from .constants import FATIGUE_TIME_CONSTANT_DAYS, FITNESS_TIME_CONSTANT_DAYS


@dataclass(frozen=True, slots=True)
class FitnessSnapshot:
    """Zustand der drei Kennzahlen an einem Tag (nach Verbuchung der Tageslast)."""

    day: date
    fitness: float  # Form: träger 42-Tage-Schnitt
    fatigue: float  # Ermüdung: schneller 7-Tage-Schnitt
    freshness: float  # Frische / „Mana": fitness − fatigue


def fitness_history(daily_load: Mapping[date, float]) -> list[FitnessSnapshot]:
    """Tagesgenaue Kennzahlen-Historie vom ersten bis zum letzten Eintrag.

    `daily_load`: Effort-Score-Summe pro Tag; Tage ohne Eintrag zählen als 0.
    Start bei 0/0 (frische Heldenreise — Charakter startet bei Level 1, §5).
    """
    if not daily_load:
        raise ValueError("Mindestens ein Tag mit Belastung nötig")
    for day, load in daily_load.items():
        if load < 0:
            raise ValueError(f"Belastung darf nicht negativ sein: {day} -> {load}")

    fitness = 0.0
    fatigue = 0.0
    history: list[FitnessSnapshot] = []
    day = min(daily_load)
    last = max(daily_load)
    while day <= last:
        load = daily_load.get(day, 0.0)
        fitness += (load - fitness) / FITNESS_TIME_CONSTANT_DAYS
        fatigue += (load - fatigue) / FATIGUE_TIME_CONSTANT_DAYS
        history.append(
            FitnessSnapshot(
                day=day,
                fitness=fitness,
                fatigue=fatigue,
                freshness=fitness - fatigue,
            )
        )
        day += timedelta(days=1)
    return history


def current_fitness(daily_load: Mapping[date, float]) -> FitnessSnapshot:
    """Komfortfunktion: der jüngste Kennzahlen-Stand."""
    return fitness_history(daily_load)[-1]
