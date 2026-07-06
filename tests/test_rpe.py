"""Tests für Session-RPE und den Kalibrier-Faktor (PROJECT.md §8)."""

import pytest

from saddlequest.core.constants import CALIBRATION_CLAMP, CALIBRATION_MIN_RIDES
from saddlequest.core.rpe import calibration_factor, srpe_score


# --- Session-RPE-Score ---------------------------------------------------------


def test_schwellen_stunde_ergibt_100():
    # Eichpunkt: 60 min bei RPE 7 („sehr hart") = eine Schwellen-Stunde = 100.
    assert srpe_score(7, 3600.0) == pytest.approx(100.0)


def test_srpe_skaliert_linear_mit_dauer_und_haerte():
    base = srpe_score(5, 3600.0)
    assert srpe_score(5, 7200.0) == pytest.approx(2 * base)
    assert srpe_score(10, 3600.0) == pytest.approx(2 * base)


def test_srpe_validiert_eingaben():
    with pytest.raises(ValueError):
        srpe_score(0, 3600.0)
    with pytest.raises(ValueError):
        srpe_score(11, 3600.0)
    with pytest.raises(ValueError):
        srpe_score(5, 0.0)


# --- Kalibrier-Faktor ------------------------------------------------------------


def test_zu_wenige_paare_bleiben_neutral():
    # Unter der Mindestanzahl ist es Rauschen, kein Signal -> Faktor 1,0.
    pairs = [(120.0, 100.0)] * (CALIBRATION_MIN_RIDES - 1)
    assert calibration_factor(pairs) == 1.0


def test_median_der_verhaeltnisse():
    # GPS unterschätzt systematisch um ~10 % -> Faktor ~1,1.
    pairs = [(110.0, 100.0), (55.0, 50.0), (220.0, 200.0)]
    assert calibration_factor(pairs) == pytest.approx(1.1)


def test_ausreisser_kippen_den_median_nicht():
    pairs = [(100.0, 100.0), (100.0, 100.0), (500.0, 100.0)]
    assert calibration_factor(pairs) == pytest.approx(1.0)


def test_faktor_wird_geklammert():
    low, high = CALIBRATION_CLAMP
    zu_hoch = [(300.0, 100.0)] * CALIBRATION_MIN_RIDES
    zu_tief = [(30.0, 100.0)] * CALIBRATION_MIN_RIDES
    assert calibration_factor(zu_hoch) == high
    assert calibration_factor(zu_tief) == low


def test_paare_ohne_gps_score_zaehlen_nicht():
    pairs = [(100.0, 0.0)] * 10
    assert calibration_factor(pairs) == 1.0
