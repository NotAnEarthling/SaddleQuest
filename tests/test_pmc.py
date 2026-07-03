"""Tests für das Performance-Management (Phase A, PROJECT.md §9).

Handrechnung erster Tag (Last 100, Start 0/0):
    fitness = 0 + (100 − 0) / 42 = 2.381
    fatigue = 0 + (100 − 0) / 7  = 14.286
    freshness = 2.381 − 14.286   = −11.905  (frisch Trainierter ist erst mal müde)
"""

from datetime import date, timedelta

import pytest

from saddlequest.core.pmc import current_fitness, fitness_history

D0 = date(2026, 7, 1)


def _constant_days(load: float, n_days: int, start: date = D0):
    return {start + timedelta(days=i): load for i in range(n_days)}


def test_erster_tag_handrechnung():
    snap = current_fitness({D0: 100.0})
    assert snap.fitness == pytest.approx(100.0 / 42.0)
    assert snap.fatigue == pytest.approx(100.0 / 7.0)
    assert snap.freshness == pytest.approx(100.0 / 42.0 - 100.0 / 7.0)


def test_konstante_last_konvergiert_gegen_last():
    snap = current_fitness(_constant_days(100.0, 300))
    assert snap.fitness == pytest.approx(100.0, abs=0.5)
    assert snap.fatigue == pytest.approx(100.0, abs=0.5)
    assert snap.freshness == pytest.approx(0.0, abs=0.5)


def test_ermuedung_reagiert_schneller_als_form():
    # Nach einer harten Woche aus dem Stand: fatigue >> fitness → Mana negativ.
    snap = current_fitness(_constant_days(100.0, 7))
    assert snap.fatigue > snap.fitness
    assert snap.freshness < 0


def test_pause_senkt_form_still_und_fuellt_mana():
    # 60 Tage Training, dann 7 Tage Pause: Form sinkt (Detraining ist real),
    # aber Frische wird deutlich positiv (erholt → bereit für den Boss).
    load = _constant_days(100.0, 60)
    load[D0 + timedelta(days=66)] = 0.0  # erzwingt Historie bis Tag 67
    history = fitness_history(load)
    end_of_block = history[59]
    after_break = history[66]
    assert after_break.fitness < end_of_block.fitness  # Detraining
    assert after_break.freshness > 0  # erholt
    assert end_of_block.freshness < 0  # mitten im Block: müde


def test_fehlende_tage_zaehlen_als_null():
    # Eintrag nur an Tag 0 und Tag 2 → Historie hat 3 Tage, Tag 1 = Last 0.
    history = fitness_history({D0: 100.0, D0 + timedelta(days=2): 0.0})
    assert len(history) == 3
    assert history[1].fitness < history[0].fitness


def test_leere_historie_fehler():
    with pytest.raises(ValueError):
        fitness_history({})


def test_negative_last_fehler():
    with pytest.raises(ValueError):
        fitness_history({D0: -5.0})
