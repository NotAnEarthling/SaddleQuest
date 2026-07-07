"""Aufgezeichnete Sensor-Daten nutzen, wenn die Datei sie enthält (PROJECT.md §15).

Kein Sensor-Pairing — nur lesen, was da ist. Ein Powermeter misst die äußere
Last direkt (±2 %, Goldstandard §15 Stufe 2) und ersetzt die Physik-Schätzung
(±15–20 %) vollständig: gleiche Pipeline, bessere Eingabe (§16).

Herzfrequenz (Stufe 1, innere Last / hrTSS) folgt als eigener Schritt — sie
braucht erst eine Schwellen-Herzfrequenz-Schätzung analog zur FTP.
"""

from __future__ import annotations

from collections.abc import Sequence

from .constants import POWER_COVERAGE_MIN
from .models import TrackPoint


def power_coverage(points: Sequence[TrackPoint]) -> float:
    """Anteil der Trackpunkte mit Power-Wert (0–1); 0 bei leerer Serie."""
    if not points:
        return 0.0
    return sum(1 for p in points if p.power_w is not None) / len(points)


def has_usable_power(points: Sequence[TrackPoint]) -> bool:
    """Reicht die Abdeckung, um die Aufzeichnung als Score-Quelle zu nehmen?"""
    return power_coverage(points) >= POWER_COVERAGE_MIN


def recorded_power_w(points: Sequence[TrackPoint]) -> list[float]:
    """Aufgezeichnete Watt-Serie in der Konvention von `estimate_ride_power`
    (Wert i beschreibt das Segment bis Punkt i). Lücken (Sensor-Dropout,
    Freilauf ohne Messwert) zählen als 0 W — ehrlicher als interpolieren,
    weil Powermeter beim Rollen tatsächlich 0 senden."""
    return [p.power_w if p.power_w is not None else 0.0 for p in points]
