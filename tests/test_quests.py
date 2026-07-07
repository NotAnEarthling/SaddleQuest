"""Tests für die Quest-Engine (§9/§10) — jedes Gate einzeln verankert."""

from datetime import date, timedelta

from saddlequest.core.classification import FormStufe
from saddlequest.core.constants import SkillTree
from saddlequest.core.quests import (
    QuestType,
    daily_quest,
    weekly_progress,
    weekly_quest,
)

TODAY = date(2026, 7, 6)
YESTERDAY = TODAY - timedelta(days=1)


def _loads(*pairs):
    return {TODAY - timedelta(days=offset): score for offset, score in pairs}


# --- Onboarding (§7) --------------------------------------------------------------


def test_ohne_schwelle_kommt_die_aufnahmepruefung():
    quest = daily_quest({}, TODAY, stufe=None)
    assert quest.quest_type is QuestType.ONBOARDING
    assert quest.duration_min == 20


# --- Gate 1: Bereitschaft / Übertrainings-Bremse (§9, §14) -------------------------


def test_tiefes_mana_sperrt_harte_quests():
    # 14 Tage Historie mit hartem Block: Ermüdung weit über Form → Mana tief.
    # (Lockere Tage <80 dazwischen, damit nicht schon die Zwei-harte-Tage-Regel greift.)
    loads = _loads(*[(i, 100.0 if i % 2 else 70.0) for i in range(1, 15)])
    quest = daily_quest(loads, TODAY, FormStufe.WANDERER)
    assert quest.quest_type is QuestType.RECOVERY
    assert "Mana" in quest.reason


def test_kurze_historie_ohne_frische_gate():
    # Eine einzige moderate Fahrt gestern darf NICHT alles sperren — die
    # Frische ist am Anfang strukturell negativ und noch bedeutungslos.
    loads = _loads((1, 60.0))
    quest = daily_quest(loads, TODAY, FormStufe.WANDERER)
    assert quest.quest_type is not QuestType.RECOVERY


def test_zwei_harte_tage_erzwingen_rast():
    loads = _loads((1, 90.0), (2, 85.0))
    quest = daily_quest(loads, TODAY, FormStufe.WANDERER)
    assert quest.quest_type is QuestType.RECOVERY


def test_rast_saison_flag_gewinnt():
    quest = daily_quest({}, TODAY, FormStufe.VETERAN, rest_week=True)
    assert quest.quest_type is QuestType.RECOVERY
    assert "Rast-Saison" in quest.reason


# --- Fokus-Deklaration (§12): lenkt den harten Slot, nie die Gates -----------------


def test_sprinter_fokus_bekommt_den_hinterhalt():
    quest = daily_quest({}, TODAY, FormStufe.WANDERER, focus=SkillTree.SPRINTER)
    assert quest.quest_type is QuestType.SPRINT_AMBUSH
    assert "5×15" in quest.workout  # Dosierung nach Stufe (Wanderer: 5 Antritte)


def test_andere_foki_bekommen_den_boss():
    for focus in (SkillTree.CLIMBER, SkillTree.ROULEUR, None):
        quest = daily_quest({}, TODAY, FormStufe.WANDERER, focus=focus)
        assert quest.quest_type is QuestType.HILL_BOSS


def test_fokus_ueberstimmt_keine_gates():
    # Zwei harte Tage in Folge: auch ein Sprinter-Fokus erzwingt keine Härte.
    loads = _loads((1, 90.0), (2, 85.0))
    quest = daily_quest(loads, TODAY, FormStufe.WANDERER, focus=SkillTree.SPRINTER)
    assert quest.quest_type is QuestType.RECOVERY


# --- Gate 2: Verteilung 80/20 ------------------------------------------------------


def test_gestern_hart_heute_grundlage():
    loads = _loads((1, 95.0))
    quest = daily_quest(loads, TODAY, FormStufe.WANDERER)
    assert quest.quest_type is QuestType.ZONE2_PATROL


def test_genug_haerte_in_der_woche_heisst_locker():
    # 1 harter + 3 lockere Tage → Härteanteil 25 % ≥ 20 % → Zone 2.
    loads = _loads((2, 90.0), (3, 40.0), (4, 40.0), (5, 40.0))
    quest = daily_quest(loads, TODAY, FormStufe.WANDERER)
    assert quest.quest_type is QuestType.ZONE2_PATROL
    assert "80/20" in quest.reason


def test_ausgeruht_und_nur_lockeres_training_dann_boss():
    # 4 lockere Tage, nichts Hartes, Frische ok → der Boss wartet.
    loads = _loads((2, 40.0), (3, 40.0), (4, 40.0), (5, 40.0))
    quest = daily_quest(loads, TODAY, FormStufe.WANDERER)
    assert quest.quest_type is QuestType.HILL_BOSS


def test_frischer_nutzer_mit_stufe_bekommt_boss():
    quest = daily_quest({}, TODAY, FormStufe.NEULING)
    assert quest.quest_type is QuestType.HILL_BOSS


# --- Gate 3: Skalierung nach Form-Stufe (§9-Beispiel wörtlich) ---------------------


def test_boss_dosis_neuling_3x3_veteran_5x5():
    neuling = daily_quest({}, TODAY, FormStufe.NEULING)
    veteran = daily_quest({}, TODAY, FormStufe.VETERAN)
    assert neuling.intervals == (3, 3)
    assert veteran.intervals == (5, 5)


def test_zone2_dauer_skaliert_mit_stufe():
    loads = _loads((1, 95.0))
    neuling = daily_quest(loads, TODAY, FormStufe.NEULING)
    veteran = daily_quest(loads, TODAY, FormStufe.VETERAN)
    assert neuling.duration_min == 45
    assert veteran.duration_min == 90


# --- Wochen-Quest (§10 Typ 2) -------------------------------------------------------


def test_wochenquest_dosiert_nach_stufe():
    assert weekly_quest(FormStufe.NEULING).rides_target == 3
    assert weekly_quest(FormStufe.VETERAN).rides_target == 4
    assert weekly_quest(FormStufe.NEULING).hard_rides_target == 1


def test_wochenfortschritt_zaehlt_nur_diese_woche():
    monday = TODAY - timedelta(days=TODAY.weekday())
    loads = {
        monday: 90.0,  # diese Woche, hart
        monday + timedelta(days=1): 40.0,  # diese Woche, locker
        monday - timedelta(days=2): 100.0,  # letzte Woche — zählt nicht
    }
    progress = weekly_progress(loads, today=monday + timedelta(days=2))
    assert progress.rides_done == 2
    assert progress.hard_rides_done == 1
