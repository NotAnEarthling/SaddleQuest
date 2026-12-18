"""Trainingszonen aus Messdaten: Zeit in Zone 2 für die Zonen-Quests (§10, §15).

Ehrlich nur mit Messwerten: Powermeter-Watt gegen die FTP oder Puls gegen die
Schwellen-HF (LTHR). Für reine GPS-Fahrten gibt es hier bewusst KEINE Zahl — die
Physik-Schätzung ist für eine Zonenaussage zu unscharf (Entscheidung 18.12.2026);
der Aufrufer speichert dann None, und die Quest fällt auf die gekennzeichnete
Näherung zurück (quests.daily_quest_check).

Konvention wie in ``physics.estimate_ride_power``: ``values[i]`` beschreibt das
Segment zwischen ``times[i-1]`` und ``times[i]``; ``values[0]`` wird ignoriert.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from .constants import (
    ZONE2_HR_BAND,
    ZONE2_POWER_BAND,
    ZONE_MAX_GAP_S,
    ZONE_POWER_SMOOTHING_S,
)
from .series import rolling_mean


def _moving_1hz(values: Sequence[float], times: Sequence[datetime]) -> list[float]:
    """1-Hz-Serie OHNE Pausen: Segmente länger als ZONE_MAX_GAP_S fallen heraus."""
    series: list[float] = []
    for i in range(1, min(len(values), len(times))):
        seconds = round((times[i] - times[i - 1]).total_seconds())
        if seconds <= 0 or seconds > ZONE_MAX_GAP_S:
            continue
        series.extend([float(values[i])] * seconds)
    return series


def _seconds_in_band(series: Sequence[float], low: float, high: float) -> float:
    return float(sum(1 for v in series if low <= v <= high))


def zone2_seconds_power(
    power_w: Sequence[float], times: Sequence[datetime], ftp_w: float
) -> float:
    """Sekunden in Zone 2 nach Powermeter-Watt (30-s-geglättet) relativ zur FTP."""
    if ftp_w <= 0:
        raise ValueError(f"FTP muss positiv sein, war {ftp_w}")
    series = _moving_1hz(power_w, times)
    if not series:
        return 0.0
    smoothed = rolling_mean(series, ZONE_POWER_SMOOTHING_S)
    low, high = ZONE2_POWER_BAND
    return _seconds_in_band(smoothed, low * ftp_w, high * ftp_w)


def zone2_seconds_hr(
    hr_bpm: Sequence[float], times: Sequence[datetime], lthr_bpm: float
) -> float:
    """Sekunden in Zone 2 nach Herzfrequenz relativ zur Schwellen-HF (LTHR)."""
    if lthr_bpm <= 0:
        raise ValueError(f"LTHR muss positiv sein, war {lthr_bpm}")
    series = _moving_1hz(hr_bpm, times)
    low, high = ZONE2_HR_BAND
    return _seconds_in_band(series, low * lthr_bpm, high * lthr_bpm)
