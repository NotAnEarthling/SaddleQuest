"""Tests für HF-basierte innere Belastung / hrTSS (PROJECT.md §15 Stufe 1)."""

from datetime import datetime, timedelta, timezone

import pytest

from saddlequest.core.constants import HR_COVERAGE_MIN, LTHR_FROM_20MIN_FACTOR
from saddlequest.core.hr import (
    estimate_lthr,
    has_usable_hr,
    hr_coverage,
    hr_intensity,
    hr_series,
    hr_tss,
)
from saddlequest.core.models import TrackPoint

T0 = datetime(2026, 7, 1, 10, 0, 0, tzinfo=timezone.utc)


def _points(hrs: list[int | None], step_s: int = 1) -> list[TrackPoint]:
    return [
        TrackPoint(
            time=T0 + timedelta(seconds=i * step_s),
            latitude_deg=52.0,
            longitude_deg=13.0,
            heart_rate_bpm=h,
        )
        for i, h in enumerate(hrs)
    ]


def _times(points):
    return [p.time for p in points]


# --- Abdeckung & Serie ------------------------------------------------------------


def test_abdeckung_und_schwelle():
    assert hr_coverage(_points([140, None, 140, 140])) == pytest.approx(0.75)
    assert hr_coverage([]) == 0.0
    n = 10
    usable = _points([140] * int(n * HR_COVERAGE_MIN) + [None] * (n - int(n * HR_COVERAGE_MIN)))
    assert has_usable_hr(usable)


def test_vereinzelte_werte_sind_nicht_nutzbar():
    assert not has_usable_hr(_points([140] + [None] * 9))


def test_hr_serie_haelt_luecken_und_fuellt_fuehrende():
    # Forward-fill für Aussetzer; führende Lücke bekommt den ersten Messwert.
    assert hr_series(_points([None, 150, None, 160])) == [150.0, 150.0, 150.0, 160.0]
    assert hr_series(_points([None, None])) is None


# --- LTHR-Schätzung ---------------------------------------------------------------


def test_lthr_aus_bester_20min_hf():
    assert estimate_lthr(170.0) == pytest.approx(LTHR_FROM_20MIN_FACTOR * 170.0)
    with pytest.raises(ValueError):
        estimate_lthr(0.0)


# --- hrTSS ------------------------------------------------------------------------


def test_eine_stunde_an_der_schwelle_ergibt_100():
    pts = _points([150] * 361, step_s=10)  # 3600 s bei HF = LTHR
    assert hr_tss(pts, _times(pts), lthr_bpm=150.0) == pytest.approx(100.0, rel=1e-3)


def test_hrtss_skaliert_mit_dauer_und_quadratisch_mit_intensitaet():
    kurz = _points([150] * 181, step_s=10)  # 1800 s
    lang = _points([150] * 361, step_s=10)  # 3600 s
    assert hr_tss(lang, _times(lang), 150.0) == pytest.approx(2 * hr_tss(kurz, _times(kurz), 150.0))
    # Doppelte relative Intensität -> vierfache Last (IF²).
    heiss = _points([150] * 361, step_s=10)
    assert hr_tss(heiss, _times(heiss), 75.0) == pytest.approx(4 * hr_tss(heiss, _times(heiss), 150.0))


def test_intensitaet_ist_mittlere_hf_relativ_zur_lthr():
    pts = _points([135] * 61, step_s=10)
    assert hr_intensity(pts, _times(pts), lthr_bpm=180.0) == pytest.approx(0.75)


def test_hrtss_verlangt_positive_lthr():
    pts = _points([150] * 10)
    with pytest.raises(ValueError):
        hr_tss(pts, _times(pts), lthr_bpm=0.0)
