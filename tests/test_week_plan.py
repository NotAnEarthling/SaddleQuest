"""Tests für die Wochenvorschau (core/week_plan): dieselbe Engine, über die Woche gelegt."""

from datetime import date, timedelta

from saddlequest.core.classification import FormStufe
from saddlequest.core.constants import HARD_DAY_SCORE
from saddlequest.core.quests import QuestType, daily_quest
from saddlequest.core.week_plan import (
    DayStatus,
    RiddenDay,
    expected_load,
    planned_minutes,
    project_week,
    spread_days,
)

# Mittwoch: Montag und Dienstag liegen schon zurück.
WEDNESDAY = date(2026, 12, 23)
MONDAY = date(2026, 12, 21)


def _steady_history(today: date, days: int = 42, load: float = 50.0) -> dict[date, float]:
    """Ruhige, regelmäßige Historie: jeder zweite Tag locker, frisch genug für einen Boss."""
    return {today - timedelta(days=i): load for i in range(5, days + 5, 2)}


def _plan(loads, today=WEDNESDAY, *, ridden=None, past=None, rides_target=4, hard_target=1, **kw):
    stufe = kw.pop("stufe", FormStufe.WANDERER)
    quest = daily_quest(loads, today, stufe, **kw)
    return quest, project_week(
        loads,
        today,
        stufe,
        quest,
        ridden=ridden or {},
        past_quests=past or {},
        rides_target=rides_target,
        hard_target=hard_target,
        hard_done=0,
        **kw,
    )


def test_woche_hat_sieben_tage_von_montag_bis_sonntag():
    _, plan = _plan(_steady_history(WEDNESDAY))
    assert plan.monday == MONDAY
    assert [d.day for d in plan.days] == [MONDAY + timedelta(days=i) for i in range(7)]
    assert [d.status for d in plan.days[:3]] == [DayStatus.PAST, DayStatus.PAST, DayStatus.TODAY]
    assert all(d.status is DayStatus.PLANNED for d in plan.days[3:])


def test_heute_ist_genau_die_tages_quest():
    quest, plan = _plan(_steady_history(WEDNESDAY))
    assert plan.days[2].quest == quest


def test_trainingstage_folgen_dem_wochenziel_rest_ist_ruhe():
    # Ziel 4 Ausfahrten, Mo gefahren, heute geplant → noch 2 von Do–So.
    loads = _steady_history(WEDNESDAY)
    loads[MONDAY] = 50.0
    _, plan = _plan(loads, ridden={MONDAY: RiddenDay(minutes=60, hard=False)})
    future = plan.days[3:]
    assert sum(1 for d in future if d.quest is not None) == 2
    assert sum(1 for d in future if d.quest is None) == 2
    assert plan.rides_done == 1


def test_ziel_erreicht_heisst_restliche_tage_ruhe():
    loads = _steady_history(WEDNESDAY)
    ridden = {}
    for d in (MONDAY, MONDAY + timedelta(days=1), WEDNESDAY):
        loads[d] = 50.0
        ridden[d] = RiddenDay(minutes=60, hard=False)
    _, plan = _plan(loads, ridden=ridden, rides_target=3)
    assert all(d.quest is None for d in plan.days[3:])


def test_auf_einen_boss_folgt_in_der_vorschau_kein_zweiter_am_naechsten_tag():
    """Gate 2 gilt auch in der Vorschau: Nach einem simulierten harten Tag ist der
    nächste Trainingstag locker."""
    quest, plan = _plan(_steady_history(WEDNESDAY), rides_target=7)
    assert quest.quest_type is QuestType.HILL_BOSS
    tomorrow = plan.days[3]
    assert tomorrow.quest is not None
    assert tomorrow.quest.quest_type is QuestType.ZONE2_PATROL


def test_rast_saison_plant_nur_rast():
    _, plan = _plan(_steady_history(WEDNESDAY), rides_target=7, rest_week=True)
    assert all(
        d.quest.quest_type is QuestType.RECOVERY for d in plan.days[2:] if d.quest is not None
    )
    assert plan.days[2].planned_min == 0


def test_vergangene_tage_zeigen_eingefrorene_quest_und_echte_fahrt():
    loads = _steady_history(WEDNESDAY)
    loads[MONDAY] = 50.0
    past_quest = daily_quest(loads, MONDAY, FormStufe.WANDERER)
    _, plan = _plan(
        loads,
        ridden={MONDAY: RiddenDay(minutes=63, hard=False)},
        past={MONDAY: past_quest},
    )
    monday = plan.days[0]
    assert monday.quest == past_quest
    assert monday.ridden_min == 63
    # Dienstag: nichts geplant (App nicht offen), nichts gefahren — kein „verpasst".
    tuesday = plan.days[1]
    assert tuesday.quest is None and tuesday.ridden_min == 0


def test_soll_und_ist_summieren_die_woche():
    loads = _steady_history(WEDNESDAY)
    loads[MONDAY] = 50.0
    _, plan = _plan(loads, ridden={MONDAY: RiddenDay(minutes=63, hard=False)})
    assert plan.ridden_min == 63
    # Vergangene Tage zählen mit dem Gefahrenen, heute und künftig mit dem Plan.
    rest = sum(d.planned_min for d in plan.days[2:])
    assert plan.planned_min == 63 + rest
    assert plan.planned_min >= plan.ridden_min


def test_ausgelassene_einheit_wird_keine_schuld_im_wochensoll():
    """§9: Ein geplanter, aber nicht gefahrener Montag erhöht das Soll nicht."""
    loads = _steady_history(WEDNESDAY)
    past_quest = daily_quest(loads, MONDAY, FormStufe.WANDERER)
    _, plan = _plan(loads, past={MONDAY: past_quest})
    assert plan.days[0].planned_min > 0
    assert plan.planned_min == sum(d.planned_min for d in plan.days[2:])


def test_heute_schon_gefahren_zaehlt_heute_nicht_doppelt():
    loads = _steady_history(WEDNESDAY)
    loads[WEDNESDAY] = 60.0
    _, plan = _plan(loads, ridden={WEDNESDAY: RiddenDay(minutes=70, hard=False)})
    # Ziel 4, heute erledigt (1) → noch 3 künftige Trainingstage.
    assert sum(1 for d in plan.days[3:] if d.quest is not None) == 3


def test_sonntag_hat_keine_zukunft():
    sunday = MONDAY + timedelta(days=6)
    _, plan = _plan(_steady_history(sunday), today=sunday)
    assert plan.days[-1].status is DayStatus.TODAY
    assert all(d.status is DayStatus.PAST for d in plan.days[:-1])


def test_planned_minutes_je_quest_typ():
    boss = daily_quest(_steady_history(WEDNESDAY), WEDNESDAY, FormStufe.VETERAN)
    assert boss.quest_type is QuestType.HILL_BOSS
    count, minutes = boss.intervals
    assert planned_minutes(boss) == 2 * count * minutes + 30
    assert planned_minutes(None) == 0


def test_expected_load_hart_ist_genau_ein_harter_tag_locker_darunter():
    loads = _steady_history(WEDNESDAY)
    boss = daily_quest(loads, WEDNESDAY, FormStufe.WANDERER)
    assert expected_load(boss) == HARD_DAY_SCORE
    loads[WEDNESDAY - timedelta(days=1)] = HARD_DAY_SCORE  # gestern hart → Grundlage
    easy = daily_quest(loads, WEDNESDAY, FormStufe.VETERAN)
    assert easy.quest_type is QuestType.ZONE2_PATROL
    assert 0 < expected_load(easy) < HARD_DAY_SCORE


def test_spread_days_verteilt_gleichmaessig():
    days = [MONDAY + timedelta(days=i) for i in range(4)]
    assert spread_days(days, 0) == set()
    assert spread_days(days, 9) == set(days)
    picked = sorted(spread_days(days, 2))
    assert len(picked) == 2 and (picked[1] - picked[0]).days >= 2


def test_nur_verfuegbare_tage_werden_trainingstage():
    """Zeitbudget: Die Vorschau plant nie in einen Tag, an dem du nicht kannst."""
    saturday = MONDAY + timedelta(days=5)
    quest = daily_quest(_steady_history(WEDNESDAY), WEDNESDAY, FormStufe.WANDERER)
    plan = project_week(
        _steady_history(WEDNESDAY),
        WEDNESDAY,
        FormStufe.WANDERER,
        quest,
        ridden={},
        past_quests={},
        rides_target=7,
        hard_target=1,
        hard_done=0,
        candidate_days=lambda d: d == saturday,
    )
    planned = [d.day for d in plan.days[3:] if d.quest is not None]
    assert planned == [saturday]


def test_feste_tage_sind_immer_trainingstage():
    sunday = MONDAY + timedelta(days=6)
    quest = daily_quest(_steady_history(WEDNESDAY), WEDNESDAY, FormStufe.WANDERER)
    plan = project_week(
        _steady_history(WEDNESDAY),
        WEDNESDAY,
        FormStufe.WANDERER,
        quest,
        ridden={},
        past_quests={},
        rides_target=2,
        hard_target=1,
        hard_done=0,
        fixed_days=frozenset({sunday}),
    )
    assert [d.day for d in plan.days[3:] if d.quest is not None] == [sunday]
