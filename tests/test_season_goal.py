"""Tests fürs Saisonziel (core/season_goal): Phasen rückwärts vom Datum."""

from datetime import date, timedelta

from saddlequest.core.classification import FormStufe
from saddlequest.core.constants import SkillTree
from saddlequest.core.quests import DailyRideFacts, QuestType, daily_quest, daily_quest_done
from saddlequest.core.season_goal import (
    GoalKind,
    GoalPhase,
    SeasonGoal,
    goal_focus,
    goal_phase,
    season_quest,
)

TODAY = date(2026, 12, 24)


def _goal(days: int, kind: GoalKind = GoalKind.RACE) -> SeasonGoal:
    return SeasonGoal(name="Gravel-Rennen", day=TODAY + timedelta(days=days), kind=kind)


def _fresh(today=TODAY):
    return {today - timedelta(days=i): 50.0 for i in range(5, 47, 2)}


def test_phasen_rueckwaerts_vom_ziel():
    assert goal_phase(_goal(0), TODAY) is GoalPhase.EVENT
    assert goal_phase(_goal(5), TODAY) is GoalPhase.TAPER
    assert goal_phase(_goal(10), TODAY) is GoalPhase.TAPER
    assert goal_phase(_goal(15), TODAY) is GoalPhase.BUILD  # Woche 3
    assert goal_phase(_goal(25), TODAY) is GoalPhase.RECOVERY  # Woche 4
    assert goal_phase(_goal(40), TODAY) is GoalPhase.BUILD
    assert goal_phase(_goal(100), TODAY) is GoalPhase.BASE  # Woche 15
    assert goal_phase(_goal(-1), TODAY) is None


def test_ohne_ziel_exakt_die_engine():
    assert season_quest(_fresh(), TODAY, FormStufe.WANDERER) == daily_quest(
        _fresh(), TODAY, FormStufe.WANDERER
    )


def test_erholungswoche_vor_dem_ziel_ist_rast():
    q = season_quest(_fresh(), TODAY, FormStufe.WANDERER, goal=_goal(25))
    assert q.quest_type is QuestType.RECOVERY
    assert q.reason_key == "questContent.reason.goalRecovery"


def test_tapering_kuerzt_den_umfang_bei_gleicher_intensitaet():
    normal = daily_quest(_fresh(), TODAY, FormStufe.VETERAN)
    taper = season_quest(_fresh(), TODAY, FormStufe.VETERAN, goal=_goal(7))
    assert taper.quest_type is normal.quest_type
    assert taper.intervals[0] == normal.intervals[0] - 1
    assert taper.reason_key == "questContent.reason.goalTaper"


def test_tag_x_hat_eine_eigene_quest_und_zaehlt_mit_jeder_fahrt():
    q = season_quest(_fresh(), TODAY, FormStufe.WANDERER, goal=_goal(0))
    assert q.quest_type is QuestType.GOAL_EVENT
    assert q.params["name"] == "Gravel-Rennen"
    assert daily_quest_done(q, [DailyRideFacts(moving_time_s=7200, is_hard=True)])
    assert not daily_quest_done(q, [])


def test_vor_der_einstufung_bleibt_die_aufnahmepruefung():
    q = season_quest({}, TODAY, None, goal=_goal(0))
    assert q.quest_type is QuestType.ONBOARDING


def test_bergziel_setzt_climber_schwerpunkt_im_aufbau():
    assert goal_focus(_goal(40, GoalKind.CLIMB), TODAY) is SkillTree.CLIMBER
    assert goal_focus(_goal(100, GoalKind.CLIMB), TODAY) is None  # Grundlage
    assert goal_focus(None, TODAY) is None


def test_zeitbudget_kuerzt_nur_lockere_einheiten():
    loads = _fresh()
    loads[TODAY - timedelta(days=1)] = 100.0  # gestern hart → Grundlage
    normal = daily_quest(loads, TODAY, FormStufe.VETERAN)
    assert normal.quest_type is QuestType.ZONE2_PATROL and normal.duration_min == 90
    capped = season_quest(loads, TODAY, FormStufe.VETERAN, session_cap_min=60)
    assert capped.duration_min == 60 and "60" in capped.narrative
    assert season_quest(loads, TODAY, FormStufe.VETERAN, session_cap_min=10).duration_min == 30
    boss = season_quest(_fresh(), TODAY, FormStufe.VETERAN, session_cap_min=30)
    assert boss.intervals == daily_quest(_fresh(), TODAY, FormStufe.VETERAN).intervals
