"""Tests für das Performance-Management (Phase A, PROJECT.md §9).

Handrechnung erster Tag (Last 100, Start 0/0):
    fitness = 0 + (100 − 0) / 42 = 2.381
    fatigue = 0 + (100 − 0) / 7  = 14.286
    freshness = 2.381 − 14.286   = −11.905  (frisch Trainierter ist erst mal müde)
"""

from datetime import date, timedelta

import pytest

from saddlequest.core.pmc import FitnessSnapshot, current_fitness, fitness_history, mana_share

D0 = date(2026, 7, 1)


def _constant_days(load: float, n_days: int, start: date = D0):
    return {start + timedelta(days=i): load for i in range(n_days)}


def test_erster_tag_handrechnung():
    # today = Fahrttag: der Stand direkt nach der Fahrt, ohne Zerfall.
    snap = current_fitness({D0: 100.0}, today=D0)
    assert snap.fitness == pytest.approx(100.0 / 42.0)
    assert snap.fatigue == pytest.approx(100.0 / 7.0)
    assert snap.freshness == pytest.approx(100.0 / 42.0 - 100.0 / 7.0)


def test_konstante_last_konvergiert_gegen_last():
    snap = current_fitness(_constant_days(100.0, 300), today=D0 + timedelta(days=299))
    assert snap.fitness == pytest.approx(100.0, abs=0.5)
    assert snap.fatigue == pytest.approx(100.0, abs=0.5)
    assert snap.freshness == pytest.approx(0.0, abs=0.5)


def test_ermuedung_reagiert_schneller_als_form():
    # Nach einer harten Woche aus dem Stand: fatigue >> fitness → Mana negativ.
    snap = current_fitness(_constant_days(100.0, 7), today=D0 + timedelta(days=6))
    assert snap.fatigue > snap.fitness
    assert snap.freshness < 0


def test_current_fitness_zerfaellt_bis_heute():
    """Regression: eine alte Fahrt darf nicht ewig muede machen.

    Gefunden am 16.07.2026 an echten Daten: Nils hatte GENAU eine Fahrt vom
    04.06. hochgeladen; der Spiegel zeigte Ermuedung 21,9 und Frische −18,2 —
    die Werte vom Fahrttag, 42 Tage eingefroren. `current_fitness` endete am
    letzten Tag MIT Eintrag, statt bis heute mit Last 0 aufzufuellen. Die
    Quest-Engine rechnete derweil richtig (sie fuellt selbst auf) und bot einen
    Boss an — Spiegel und Coach widersprachen sich offen.
    """
    fahrt = D0
    heute = D0 + timedelta(days=42)
    frisch = current_fitness({fahrt: 150.0}, today=fahrt)
    heute_snap = current_fitness({fahrt: 150.0}, today=heute)

    assert heute_snap.fatigue < frisch.fatigue  # Ermuedung klingt ab
    assert heute_snap.fitness < frisch.fitness  # Detraining (§5), still
    assert heute_snap.freshness > 0  # nach 6 Wochen Pause: erholt, Mana da
    assert frisch.freshness < 0  # am Fahrttag: verausgabt


def test_heutige_fahrt_zaehlt_im_spiegel():
    """Der Stand NACH der Tageslast — anders als die Quest-Entscheidung,
    die die heutige Fahrt bewusst ausklammert."""
    snap = current_fitness({D0: 100.0}, today=D0)
    assert snap.fatigue == pytest.approx(100.0 / 7.0)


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


def _snap(fitness: float, fatigue: float) -> FitnessSnapshot:
    return FitnessSnapshot(day=D0, fitness=fitness, fatigue=fatigue, freshness=fitness - fatigue)


def test_mana_ankerpunkte():
    # Die drei definierenden Punkte der Skala (§9-Anzeige).
    assert mana_share(_snap(50.0, 0.0)) == pytest.approx(1.0)  # ausgeruht
    assert mana_share(_snap(50.0, 50.0)) == pytest.approx(0.5)  # Frische 0 = neutral
    assert mana_share(_snap(50.0, 100.0)) == pytest.approx(0.0)  # ausgelaugt


def test_mana_ist_relativ_zur_eigenen_form():
    """§3 Prinzip 1: relativ zu dir selbst.

    Einsteiger und Veteran, beide gleich weit erholt (Ermuedung = halbe Form),
    muessen dasselbe Mana sehen — sonst misst die Anzeige Fitness statt Erholung.
    """
    einsteiger = mana_share(_snap(3.5, 1.75))
    veteran = mana_share(_snap(60.0, 30.0))
    assert einsteiger == pytest.approx(veteran)
    assert einsteiger == pytest.approx(0.75)


def test_mana_bleibt_im_intervall():
    assert mana_share(_snap(10.0, 999.0)) == 0.0  # kein negatives Mana
    assert mana_share(_snap(10.0, -0.0)) == 1.0  # nie ueber voll
    # Ohne Form gibt es nichts zu verbrauchen (neuer Held / alles zerfallen).
    assert mana_share(_snap(0.0, 0.0)) == 1.0
    assert mana_share(_snap(0.0, 5.0)) == 0.0


def test_leere_historie_fehler():
    with pytest.raises(ValueError):
        fitness_history({})


def test_negative_last_fehler():
    with pytest.raises(ValueError):
        fitness_history({D0: -5.0})
