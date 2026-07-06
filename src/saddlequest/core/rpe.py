"""Selbsteinschätzung (RPE): „Wie hart war das?" nach jeder Fahrt (PROJECT.md §8).

Wissenschaftlich validierte Session-RPE-Methode (Foster): empfundene
Anstrengung (CR10, 1–10) × Dauer = innere Belastung. Drei Effekte (§8):
funktioniert ganz ohne Sensoren, kalibriert den GPS-Schätzfehler über die
Zeit, und liefert später einen Erholungs-Frühwarnwert.

Rollenverteilung (§16: EIN Modell, bessere Eingaben):
- Die Physik bleibt die Basis der Effort-Scores.
- RPE liefert einen NUTZER-Kalibrier-Faktor, der die COACHING-Last korrigiert
  (PMC, Quest-Gates) — geklammert auf die ehrliche GPS-Fehlergrenze.
- XP bleiben unkalibriert: die Stolz-Achse darf durch eine Nachkalibrierung
  nie rückwirkend schrumpfen (§5 „sinkt nie").
"""

from __future__ import annotations

from collections.abc import Sequence
from statistics import median

from .constants import (
    CALIBRATION_CLAMP,
    CALIBRATION_MIN_RIDES,
    RPE_MAX,
    RPE_MIN,
    RPE_THRESHOLD,
)


def srpe_score(rpe: int, duration_s: float) -> float:
    """Session-RPE-Last auf der Effort-Score-Skala (60 min × RPE 7 ≙ 100)."""
    if not RPE_MIN <= rpe <= RPE_MAX:
        raise ValueError(f"RPE muss zwischen {RPE_MIN} und {RPE_MAX} liegen, war {rpe}")
    if duration_s <= 0:
        raise ValueError(f"Dauer muss positiv sein, war {duration_s}")
    minutes = duration_s / 60.0
    return (rpe * minutes) * (100.0 / (RPE_THRESHOLD * 60.0))


def calibration_factor(pairs: Sequence[tuple[float, float]]) -> float:
    """Kalibrier-Faktor aus (Session-RPE-Score, GPS-Score)-Paaren.

    Median der Verhältnisse (robust gegen einzelne Ausreißer-Tage), geklammert
    auf CALIBRATION_CLAMP. Unter CALIBRATION_MIN_RIDES Paaren: neutral 1,0 —
    zwei Datenpunkte sind Rauschen, kein Signal.
    """
    ratios = [srpe / gps for srpe, gps in pairs if gps > 0]
    if len(ratios) < CALIBRATION_MIN_RIDES:
        return 1.0
    low, high = CALIBRATION_CLAMP
    return min(high, max(low, median(ratios)))
