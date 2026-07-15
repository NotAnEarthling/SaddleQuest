"""Herzfrequenz als Score-Quelle: die innere Belastung (PROJECT.md §15 Stufe 1).

Der 30-€-Brustgurt ist der beste Preis-Leistungs-Sensor: HF misst die INNERE
Last (hrTSS) — wind- und untergrund-unabhängig, dort wo die GPS-Physik nur
schätzt. Kein Sensor-Pairing, nur lesen was die Datei enthält.

Rollen (§16 „ein Modell, bessere Eingaben"):
- Watt (Powermeter oder Physik) bleiben zuständig für Bestwerte, FTP,
  Form-Einstufung und die Skill-Anteile — HF liefert keine W/kg.
- HF liefert den besseren LAST-Score, wenn kein Powermeter da ist.

hrTSS ist analog zum Power-TSS gebaut (§8): 1 Stunde an der Schwellen-HF
(LTHR) = 100 Punkte. Die LTHR wird wie die FTP aus der besten 20-Min-
Anstrengung geschätzt (§7-Analogie) — konservativ, mit trägem Verlauf.
"""

from __future__ import annotations

from collections.abc import Sequence

from .constants import HR_COVERAGE_MIN, LTHR_FROM_20MIN_FACTOR
from .models import TrackPoint
from .series import resample_1hz


def hr_coverage(points: Sequence[TrackPoint]) -> float:
    """Anteil der Trackpunkte mit HF-Wert (0–1); 0 bei leerer Serie."""
    if not points:
        return 0.0
    return sum(1 for p in points if p.heart_rate_bpm is not None) / len(points)


def has_usable_hr(points: Sequence[TrackPoint]) -> bool:
    """Reicht die HF-Abdeckung, um die innere Last daraus zu bilden?"""
    return hr_coverage(points) >= HR_COVERAGE_MIN


def hr_series(points: Sequence[TrackPoint]) -> list[float] | None:
    """Lückenlose HF-Serie je Trackpunkt (in der estimate_ride_power-Konvention).

    Kurze Aussetzer werden gehalten (forward-fill), führende Lücken mit dem
    ersten Messwert gefüllt — HF ist ein träges Signal, halten ist ehrlicher
    als 0 (anders als beim Powermeter im Freilauf). None, wenn gar keine HF da.
    """
    raw = [p.heart_rate_bpm for p in points]
    if all(h is None for h in raw):
        return None
    filled: list[float | None] = []
    last: float | None = None
    for value in raw:
        if value is not None:
            last = float(value)
        filled.append(last)
    first_known = next(v for v in filled if v is not None)
    return [v if v is not None else first_known for v in filled]


def estimate_lthr(best_20min_hr: float) -> float:
    """Schwellen-HF [bpm] aus der besten 20-Min-HF (§7-Analogie zur FTP)."""
    if best_20min_hr <= 0:
        raise ValueError(f"20-Min-HF muss positiv sein, war {best_20min_hr}")
    return LTHR_FROM_20MIN_FACTOR * best_20min_hr


def hr_tss(points: Sequence[TrackPoint], times: Sequence, lthr_bpm: float) -> float:
    """Innere Belastung [hrTSS]: 1 h an der Schwellen-HF = 100 Punkte.

    Analog zum Power-Score (§8): Last = Dauer_h · IF² · 100 mit IF = mittlere
    HF / LTHR. HF ist bereits physiologisch geglättet, daher genügt das
    arithmetische Mittel (keine 4.-Potenz-Normalisierung wie bei Watt).
    """
    if lthr_bpm <= 0:
        raise ValueError(f"LTHR muss positiv sein, war {lthr_bpm}")
    series = hr_series(points)
    if series is None:
        raise ValueError("Keine Herzfrequenz-Daten in der Fahrt")
    per_second = resample_1hz(series, times)
    duration_h = len(per_second) / 3600.0
    intensity = (sum(per_second) / len(per_second)) / lthr_bpm
    return duration_h * intensity**2 * 100.0


def hr_intensity(points: Sequence[TrackPoint], times: Sequence, lthr_bpm: float) -> float:
    """Intensitätsfaktor der Fahrt: mittlere HF / LTHR (Analog zum Power-IF)."""
    if lthr_bpm <= 0:
        raise ValueError(f"LTHR muss positiv sein, war {lthr_bpm}")
    series = hr_series(points)
    if series is None:
        raise ValueError("Keine Herzfrequenz-Daten in der Fahrt")
    per_second = resample_1hz(series, times)
    return (sum(per_second) / len(per_second)) / lthr_bpm
