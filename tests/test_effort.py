"""Tests für den Effort-Score (Schritt 3).

Referenzeigenschaften der TSS-Formel (von Hand nachprüfbar):
- Konstante Leistung P über die ganze Fahrt → NP = P (Glättung und
  4.-Potenz-Mittel ändern eine Konstante nicht).
- 1 h exakt an der Schwelle: IF = 1 → Score = 100.
- 1 h bei halber Schwelle: IF = 0.5 → Score = 3600·(0.5·FTP)·0.5/(FTP·3600)·100 = 25.
- 30 min an der Schwelle → Score = 50.
"""

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from saddlequest.core.effort import effort_score, effort_score_for_ride
from saddlequest.core.parsers import parse_gpx
from saddlequest.core.physics import PhysicsParams

T0 = datetime(2026, 7, 1, 10, 0, 0, tzinfo=timezone.utc)


def _constant_ride(power: float, duration_s: int, step_s: int = 10):
    """Zeitstempel alle step_s Sekunden, konstante Segment-Leistung."""
    n_segments = duration_s // step_s
    times = [T0 + timedelta(seconds=i * step_s) for i in range(n_segments + 1)]
    watts = [0.0] + [power] * n_segments
    return watts, times


# --- Handgerechnete Referenzfälle ---------------------------------------------


def test_eine_stunde_an_der_schwelle_ergibt_100():
    watts, times = _constant_ride(power=200.0, duration_s=3600)
    result = effort_score(watts, times, ftp_w=200.0)
    assert result.normalized_power_w == pytest.approx(200.0)
    assert result.intensity_factor == pytest.approx(1.0)
    assert result.score == pytest.approx(100.0)


def test_eine_stunde_bei_halber_schwelle_ergibt_25():
    watts, times = _constant_ride(power=100.0, duration_s=3600)
    result = effort_score(watts, times, ftp_w=200.0)
    assert result.intensity_factor == pytest.approx(0.5)
    assert result.score == pytest.approx(25.0)


def test_halbe_stunde_an_der_schwelle_ergibt_50():
    watts, times = _constant_ride(power=250.0, duration_s=1800)
    result = effort_score(watts, times, ftp_w=250.0)
    assert result.score == pytest.approx(50.0)


def test_anti_kom_gleicher_relativer_einsatz_gleicher_score():
    # Einsteiger (FTP 150) und Profi (FTP 300) fahren je 1 h an IHRER Schwelle:
    # identischer Score — Belohnung relativ zu dir selbst (PROJECT.md §3.1).
    w_einsteiger, t = _constant_ride(power=150.0, duration_s=3600)
    w_profi, _ = _constant_ride(power=300.0, duration_s=3600)
    s_einsteiger = effort_score(w_einsteiger, t, ftp_w=150.0)
    s_profi = effort_score(w_profi, t, ftp_w=300.0)
    assert s_einsteiger.score == pytest.approx(s_profi.score)


def test_intervalle_wiegen_schwerer_als_ihr_durchschnitt():
    # 4-Potenz-Mittel: Wechsel 0/400 W (Ø 200 W) muss mehr NP ergeben als
    # konstante 200 W — Spitzen kosten den Körper überproportional.
    step = 10
    times = [T0 + timedelta(seconds=i * step) for i in range(361)]  # 1 h
    watts = [0.0] + [400.0 if (i // 30) % 2 == 0 else 0.0 for i in range(360)]
    result = effort_score(watts, times, ftp_w=200.0)
    assert result.average_power_w == pytest.approx(200.0)
    assert result.normalized_power_w > 200.0


def test_konstante_leistung_np_gleich_durchschnitt():
    watts, times = _constant_ride(power=180.0, duration_s=1200)
    result = effort_score(watts, times, ftp_w=240.0)
    assert result.normalized_power_w == pytest.approx(result.average_power_w)


# --- Validierung ----------------------------------------------------------------


def test_ftp_muss_positiv_sein():
    watts, times = _constant_ride(power=100.0, duration_s=60)
    with pytest.raises(ValueError, match="FTP"):
        effort_score(watts, times, ftp_w=0.0)


def test_laengen_muessen_passen():
    watts, times = _constant_ride(power=100.0, duration_s=60)
    with pytest.raises(ValueError, match="gleich lang"):
        effort_score(watts[:-1], times, ftp_w=200.0)


def test_mindestens_zwei_punkte():
    with pytest.raises(ValueError):
        effort_score([0.0], [T0], ftp_w=200.0)


# --- Integration: GPX-Datei -> Score ------------------------------------------


def test_beispielfahrt_ende_zu_ende():
    ride = parse_gpx(Path(__file__).parent / "data" / "sample.gpx")
    params = PhysicsParams(total_mass_kg=85.0, crr=0.005, cda_m2=0.35)
    result = effort_score_for_ride(ride, params, ftp_w=200.0)
    assert result.duration_s == pytest.approx(40.0)
    assert result.score > 0.0
    assert result.normalized_power_w > 0.0
