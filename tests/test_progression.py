"""Tests für Charakter-Level & XP (PROJECT.md §5/§11/§14)."""

from datetime import date

import pytest

from saddlequest.core.constants import DAILY_XP_CAP, XP_LEVEL_BASE
from saddlequest.core.progression import (
    character_progress,
    daily_xp,
    level_for_xp,
    xp_threshold,
)

D1 = date(2026, 7, 1)
D2 = date(2026, 7, 2)


# --- Tages-XP (Cap, §14) -----------------------------------------------------------


def test_tages_xp_uebernimmt_score_unter_dem_cap():
    assert daily_xp({D1: 80.0}) == {D1: 80.0}


def test_tages_xp_cap_deckelt_monstertage():
    # Übertrainings-Bremse: mehr Belastung an EINEM Tag bringt keine weiteren XP.
    assert daily_xp({D1: DAILY_XP_CAP + 500.0}) == {D1: DAILY_XP_CAP}


def test_tages_xp_cap_gilt_je_tag_nicht_gesamt():
    xp = daily_xp({D1: DAILY_XP_CAP + 50.0, D2: 60.0})
    assert xp == {D1: DAILY_XP_CAP, D2: 60.0}


def test_tage_ohne_last_liefern_keine_xp():
    assert daily_xp({D1: 0.0}) == {}


# --- Level-Kurve --------------------------------------------------------------------


def test_level_1_bei_null_xp():
    # Frische Heldenreise: ALLE starten bei Level 1 (§5).
    assert level_for_xp(0.0) == 1


def test_level_2_nach_einer_soliden_fahrt():
    # Früher Dopamin-Moment: die Basis-XP (≈ eine Schwellen-Stunde) reichen für Level 2.
    assert level_for_xp(XP_LEVEL_BASE) == 2


def test_schwellen_sind_streng_monoton():
    thresholds = [xp_threshold(level) for level in range(1, 30)]
    assert thresholds == sorted(thresholds)
    assert len(set(thresholds)) == len(thresholds)


def test_level_exakt_auf_der_schwelle_zaehlt():
    for level in (2, 5, 10, 25):
        threshold = xp_threshold(level)
        assert level_for_xp(threshold) == level
        assert level_for_xp(threshold - 0.01) == level - 1


def test_level_sinkt_nie_bei_wachsenden_xp():
    levels = [level_for_xp(xp) for xp in range(0, 20000, 50)]
    assert levels == sorted(levels)


def test_ungueltige_eingaben():
    with pytest.raises(ValueError):
        level_for_xp(-1.0)
    with pytest.raises(ValueError):
        xp_threshold(0)


# --- Gesamtstand --------------------------------------------------------------------


def test_character_progress_ohne_fahrten():
    progress = character_progress({})
    assert progress.level == 1
    assert progress.total_xp == 0.0
    assert progress.xp_into_level == 0.0
    assert progress.xp_for_next_level == XP_LEVEL_BASE


def test_character_progress_summiert_gecappte_tage():
    progress = character_progress({D1: DAILY_XP_CAP + 100.0, D2: 50.0})
    assert progress.total_xp == DAILY_XP_CAP + 50.0
    assert progress.level == level_for_xp(progress.total_xp)
    # Fortschritt liegt innerhalb des aktuellen Level-Abschnitts.
    assert 0.0 <= progress.xp_into_level < progress.xp_for_next_level
