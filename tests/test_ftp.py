"""Tests für die FTP-Schätzung (Phase A, PROJECT.md §7).

Handrechnungen:
- 30 min konstant 250 W → beste 20 min = 250 W → FTP = 0,95 · 250 = 237,5 W.
- 10-min-Fahrt mit 300 W → nur 5-Min-Anstrengung → FTP = 0,80 · 300 = 240 W.
- 25 min: erst 5 min mit 400 W, dann 20 min mit 100 W → bestes 20-Min-Fenster
  = (300 s · 400 + 900 s · 100) / 1200 = 175 W.
"""

from datetime import datetime, timedelta, timezone

import pytest

from saddlequest.core.ftp import (
    BestEfforts,
    best_effort_w,
    best_efforts,
    estimate_ftp_w,
    ftp_from_rides,
)
from saddlequest.core.models import Ride, TrackPoint
from saddlequest.core.physics import PhysicsParams, estimate_power_w

T0 = datetime(2026, 7, 1, 10, 0, 0, tzinfo=timezone.utc)


def _segments(blocks: list[tuple[float, int]], step_s: int = 10):
    """Baut (watts, times) aus Blöcken (leistung, dauer_s)."""
    watts = [0.0]
    times = [T0]
    t = 0
    for power, duration in blocks:
        for _ in range(duration // step_s):
            t += step_s
            times.append(T0 + timedelta(seconds=t))
            watts.append(power)
    return watts, times


# --- best_effort_w -------------------------------------------------------------


def test_konstante_fahrt_bestwert_gleich_leistung():
    watts, times = _segments([(250.0, 1800)])
    assert best_effort_w(watts, times, 1200) == pytest.approx(250.0)


def test_fahrt_kuerzer_als_fenster_ergibt_none():
    watts, times = _segments([(300.0, 200)])
    assert best_effort_w(watts, times, 300) is None


def test_bestes_fenster_faengt_die_harte_phase():
    # 5 min 400 W + 20 min 100 W: bestes 20-Min-Fenster beginnt bei 0 → 175 W.
    watts, times = _segments([(400.0, 300), (100.0, 1200)])
    assert best_effort_w(watts, times, 1200) == pytest.approx(175.0)
    assert best_effort_w(watts, times, 300) == pytest.approx(400.0)


# --- best_efforts über mehrere Fahrten ------------------------------------------


def test_maximum_ueber_mehrere_fahrten():
    ride_a = _segments([(200.0, 600)])
    ride_b = _segments([(260.0, 600)])
    result = best_efforts([ride_a, ride_b])
    assert result.best_5min_w == pytest.approx(260.0)
    assert result.best_20min_w is None  # beide Fahrten < 20 min


# --- estimate_ftp_w --------------------------------------------------------------


def test_ftp_aus_20min_handrechnung():
    assert estimate_ftp_w(BestEfforts(None, 250.0)) == pytest.approx(237.5)


def test_ftp_fallback_aus_5min_handrechnung():
    assert estimate_ftp_w(BestEfforts(300.0, None)) == pytest.approx(240.0)


def test_20min_hat_vorrang_vor_grossem_5min_wert():
    # Konservativ einstufen: die verlässlichere 20-Min-Quelle gewinnt.
    assert estimate_ftp_w(BestEfforts(400.0, 200.0)) == pytest.approx(190.0)


def test_ohne_verwertbare_anstrengung_fehler():
    with pytest.raises(ValueError, match="nicht schätzbar"):
        estimate_ftp_w(BestEfforts(None, None))


# --- ftp_from_rides: Fahrten -> FTP (Ende zu Ende) ------------------------------


def test_aufnahmepruefung_ende_zu_ende():
    # Konstante 8 m/s flach über 25 min (Geschwindigkeit aus Datei wie bei FIT):
    # erwartete FTP = 0,95 · P(8 m/s, flach).
    params = PhysicsParams(total_mass_kg=85.0, crr=0.005, cda_m2=0.35)
    points = tuple(
        TrackPoint(
            time=T0 + timedelta(seconds=i * 10),
            latitude_deg=52.0,
            longitude_deg=13.0,
            speed_mps=8.0,
        )
        for i in range(151)  # 1500 s
    )
    ride = Ride(points=points, source_format="fit")
    expected = 0.95 * estimate_power_w(8.0, 0.0, params)
    assert ftp_from_rides([ride], params) == pytest.approx(expected, rel=1e-6)


def test_ftp_from_rides_ohne_fahrten():
    params = PhysicsParams(total_mass_kg=85.0, crr=0.005, cda_m2=0.35)
    with pytest.raises(ValueError):
        ftp_from_rides([], params)
