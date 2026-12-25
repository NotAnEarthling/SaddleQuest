"""Wochenvorschau: die laufende Woche als Plan mit Soll und Ist (§9, §10).

Die Quest-Engine (core/quests.daily_quest) beantwortet „Was soll ich HEUTE tun?".
Die Wochenvorschau legt dieselbe Engine über die restlichen Tage der Woche:
Sie nimmt an, dass die heutige Quest gefahren wird, schätzt deren Belastung und
fragt die Engine für morgen erneut, und so weiter bis Sonntag. Es gibt KEINE
zweite Planungslogik; alle Gates (Bereitschaft, 80/20, Rast-Saison, Aufbau-
Etappe) gelten unverändert auch für die Vorschau.

Ehrlich nach §9 („um die echte Fahrt herum planen, nicht die verordnete"):
- Die Vorschau ist eine Vorschau. Sie wird bei jedem Abruf aus den echten Fahrten
  neu gerechnet, eine spontane Tour verschiebt sie sofort. Nichts davon wird
  festgeschrieben (festgeschrieben ist nur die Tages-Quest, services/quests).
- Vergangene Tage zeigen, was geplant war (die eingefrorene Tages-Quest, falls die
  App an dem Tag offen war) und was gefahren wurde. Ein „verpasst" gibt es nicht.
- Trainingstage folgen dem Wochenziel (3 bzw. 4 Ausfahrten): Die übrigen Tage sind
  Ruhetage. Ruhetage sind Teil des Plans, kein Loch (§3.4).

Rein funktional, ohne DB/HTTP (Architektur-Grundsatz).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from enum import Enum

from .classification import FormStufe
from .constants import (
    HARD_DAY_SCORE,
    PLAN_EASY_LOAD_PER_HOUR,
    PLAN_HARD_SESSION_EXTRA_MIN,
    PLAN_SPRINT_SESSION_MIN,
    SkillTree,
)
from .quests import HARD_QUEST_TYPES, SWEET_SPOT_REST_MIN, Quest, QuestType, daily_quest
from .terrain import Terrain


class DayStatus(Enum):
    PAST = "past"
    TODAY = "today"
    PLANNED = "planned"


@dataclass(frozen=True, slots=True)
class RiddenDay:
    """Was an einem Tag tatsächlich gefahren wurde (vom Aufrufer verdichtet)."""

    minutes: int
    hard: bool


@dataclass(frozen=True, slots=True)
class DayPlan:
    day: date
    status: DayStatus
    #: Geplante Quest (vergangen: die eingefrorene, falls vorhanden; heute: die
    #: Tages-Quest; künftig: Vorschau). None = Ruhetag bzw. nichts geplant.
    quest: Quest | None
    planned_min: int
    ridden_min: int
    ridden_hard: bool


@dataclass(frozen=True, slots=True)
class WeekPlan:
    monday: date
    days: tuple[DayPlan, ...]
    planned_min: int
    ridden_min: int
    rides_target: int
    rides_done: int
    hard_target: int
    hard_done: int


_HARD_TYPES = HARD_QUEST_TYPES


def planned_minutes(quest: Quest | None) -> int:
    """Geplante Fahrzeit einer Quest [min] fürs Soll der Woche.

    Rast zählt 0: „Ruhetag oder höchstens 30 min locker" ist kein Soll, sonst
    drängte der Wochenring zu einer Fahrt, die die Engine gerade NICHT verlangt.
    Boss = Intervalle plus gleich lange Pausen plus Ein- und Ausfahren."""
    if quest is None:
        return 0
    match quest.quest_type:
        case QuestType.RECOVERY | QuestType.ONBOARDING | QuestType.EXPLORATION:
            return 0
        case QuestType.HILL_BOSS:
            if quest.intervals is None:
                return PLAN_HARD_SESSION_EXTRA_MIN
            count, minutes = quest.intervals
            return 2 * count * minutes + PLAN_HARD_SESSION_EXTRA_MIN
        case QuestType.SPRINT_AMBUSH:
            return PLAN_SPRINT_SESSION_MIN
        case QuestType.VO2MAX:
            if quest.intervals is None:
                return PLAN_HARD_SESSION_EXTRA_MIN
            count, minutes = quest.intervals
            return 2 * count * minutes + PLAN_HARD_SESSION_EXTRA_MIN
        case QuestType.SWEET_SPOT:
            if quest.intervals is None:
                return PLAN_HARD_SESSION_EXTRA_MIN
            count, minutes = quest.intervals
            return count * minutes + (count - 1) * SWEET_SPOT_REST_MIN + PLAN_HARD_SESSION_EXTRA_MIN
        case _:
            return quest.duration_min or 0


def expected_load(quest: Quest | None) -> float:
    """Geschätzte Tageslast, wenn die Quest so gefahren wird (Effort-Score-Einheit).

    Nur für die Simulation der Folgetage. Harte Quests zählen genau als harter Tag
    (HARD_DAY_SCORE), damit die Gates „gestern hart" und 80/20 in der Vorschau so
    greifen wie später mit der echten Fahrt. Lockere Einheiten liegen per
    Konstruktion darunter. Rast = 0 (Ruhetag angenommen)."""
    if quest is None or quest.quest_type is QuestType.RECOVERY:
        return 0.0
    if quest.quest_type is QuestType.GOAL_EVENT:
        # Tag X ist der größte Tag der Saison; danach plant die Vorschau Ruhe.
        return 2 * HARD_DAY_SCORE
    if quest.quest_type in _HARD_TYPES:
        return HARD_DAY_SCORE
    easy = planned_minutes(quest) / 60.0 * PLAN_EASY_LOAD_PER_HOUR
    if quest.quest_type is QuestType.LONG_RIDE:
        # Ein Fernritt ist durch die Dauer ein großer Tag; ungedeckelt, damit
        # der Folgetag in der Vorschau wie später echt locker wird.
        return easy
    return min(easy, HARD_DAY_SCORE - 1.0)


def spread_days(candidates: list[date], count: int) -> set[date]:
    """Wählt `count` Tage möglichst gleichmäßig verteilt aus `candidates`.

    Gleichmäßig heißt: Zwischen zwei Trainingstagen liegt möglichst gleich viel
    Ruhe. Die Mitte jedes Abschnitts wird genommen, damit nicht immer morgen und
    übermorgen direkt hintereinander gefahren wird."""
    if count <= 0 or not candidates:
        return set()
    if count >= len(candidates):
        return set(candidates)
    n = len(candidates)
    return {candidates[int((i + 0.5) * n / count)] for i in range(count)}


def _week_target_min(p: DayPlan) -> int:
    """Beitrag eines Tages zum Wochen-Soll.

    Vergangene Tage zählen mit dem, was GEFAHREN wurde, nicht mit dem damaligen
    Plan: Eine ausgelassene Einheit schiebt sich nicht als Schuld in die Woche
    (§9 „verpasste Tage kaskadieren nicht"), eine spontane lange Tour wird Teil
    des Plans. Heute zählt das Größere aus Plan und Gefahrenem, künftige Tage der
    Plan. So ist das Soll nie kleiner als das Ist, und der Ring zeigt, wie weit
    die Woche ist."""
    if p.status is DayStatus.PAST:
        return p.ridden_min
    if p.status is DayStatus.TODAY:
        return max(p.planned_min, p.ridden_min)
    return p.planned_min


def project_week(
    daily_load: Mapping[date, float],
    today: date,
    stufe: FormStufe,
    today_quest: Quest,
    *,
    ridden: Mapping[date, RiddenDay],
    past_quests: Mapping[date, Quest],
    rides_target: int,
    hard_target: int,
    hard_done: int,
    rest_week: bool = False,
    focus: SkillTree | None = None,
    terrain: Terrain | None = None,
    base_phase: bool = False,
    ebike: bool = False,
    quest_fn: Callable[[Mapping[date, float], date], Quest] | None = None,
    fixed_days: frozenset[date] = frozenset(),
    candidate_days: Callable[[date], bool] | None = None,
) -> WeekPlan:
    """Die laufende Woche (Montag bis Sonntag) als Soll/Ist-Plan.

    `daily_load`: echte Tageslast (wie für daily_quest), `ridden`: gefahrene
    Minuten und Härte je Tag, `past_quests`: eingefrorene Tages-Quests früherer
    Tage dieser Woche. Die übrigen Parameter sind die, mit denen der Aufrufer die
    heutige Quest berechnet hat; sie gelten für die ganze Woche (Kampagnen-Etappe,
    Fokus, Revier). Wind kennt die Vorschau nicht, er betrifft nur die Narrative.

    `quest_fn(last, tag)` ersetzt die Engine-Abfrage für künftige Tage (z. B. mit
    Saisonziel, core/season_goal.season_quest); ohne sie gilt daily_quest mit den
    obigen Parametern.

    `fixed_days`: Tage, die sicher Trainingstage sind (Tag X des Saisonziels).
    `candidate_days(tag)`: ob an einem Tag überhaupt gefahren werden kann
    (Verfügbarkeit, Kalender). Trainingstage kommen zuerst aus diesen Tagen;
    reichen sie nicht fürs Wochenziel, bleibt es bei weniger Trainingstagen —
    die Vorschau plant nie in einen Tag, an dem du nicht kannst.
    """
    if quest_fn is None:

        def quest_fn(load: Mapping[date, float], day: date) -> Quest:
            return daily_quest(
                load,
                day,
                stufe,
                rest_week=rest_week,
                focus=focus,
                terrain=terrain,
                base_phase=base_phase,
                ebike=ebike,
            )

    monday = today - timedelta(days=today.weekday())
    week = [monday + timedelta(days=i) for i in range(7)]
    rides_done = sum(1 for d in week if d <= today and d in ridden)

    # Wie viele Trainingstage braucht das Wochenziel noch? Heute zählt mit, solange
    # heute nicht schon gefahren wurde (dann ist heute bereits in rides_done).
    today_counts = today not in ridden and planned_minutes(today_quest) > 0
    remaining = rides_target - rides_done - (1 if today_counts else 0)
    future = [d for d in week if d > today]
    fixed = {d for d in future if d in fixed_days}
    free = [
        d for d in future if d not in fixed and (candidate_days is None or candidate_days(d))
    ]
    training_days = fixed | spread_days(free, remaining - len(fixed))

    sim: dict[date, float] = dict(daily_load)
    if today not in ridden:
        sim[today] = sim.get(today, 0.0) + expected_load(today_quest)

    days: list[DayPlan] = []
    for d in week:
        got = ridden.get(d)
        ridden_min = got.minutes if got else 0
        ridden_hard = got.hard if got else False
        if d < today:
            quest = past_quests.get(d)
            status = DayStatus.PAST
        elif d == today:
            quest = today_quest
            status = DayStatus.TODAY
        else:
            status = DayStatus.PLANNED
            if d in training_days:
                quest = quest_fn(sim, d)
                sim[d] = expected_load(quest)
            else:
                quest = None
        days.append(
            DayPlan(
                day=d,
                status=status,
                quest=quest,
                planned_min=planned_minutes(quest),
                ridden_min=ridden_min,
                ridden_hard=ridden_hard,
            )
        )

    return WeekPlan(
        monday=monday,
        days=tuple(days),
        planned_min=sum(_week_target_min(p) for p in days),
        ridden_min=sum(p.ridden_min for p in days),
        rides_target=rides_target,
        rides_done=rides_done,
        hard_target=hard_target,
        hard_done=hard_done,
    )
