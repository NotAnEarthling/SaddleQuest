"""Saisonziel: ein Ereignis mit Datum, auf das die Quests rückwärts hinplanen.

Stamina-Vergleich (25.12.2026): Trainingspläne werden dort auf ein Wettkampf-
datum terminiert. Hier ist das ein optionales **Saisonziel** (Gravel-Rennen, RTF,
Alpenpass, Radreise). Es ersetzt keine Logik der Quest-Engine, es setzt nur die
Phase, die die Engine ohnehin kennt:

- **Grundlage** (mehr als 12 Wochen vorher): normale Engine.
- **Aufbau** (12 bis 2 Wochen vorher): normale Engine, Schwerpunkt passend zum
  Ziel (Bergtour → Climber, sonst Rouleur), solange keine Kampagne einen setzt.
- **Erholungswoche** (4, 8, 12 … Wochen vorher): Rast-Saison wie §9 Gate 4.
- **Tapering** (die letzten 10 Tage): Umfang runter, Intensität bleibt. Technisch
  die Variante „kürzer" der Tages-Quest (core/quests.quest_variant).
- **Tag X**: eine eigene Quest — fahr dein Ziel.

Danach ist das Ziel vorbei und wirkt nicht mehr. Die Gates bleiben unberührt:
Bereitschaft und 80/20 entscheiden weiter, OB hart gefahren wird (§3.4).

Rein funktional, ohne DB/HTTP (Architektur-Grundsatz).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import date
from enum import Enum

from .classification import FormStufe
from .constants import SkillTree
from .quests import Quest, QuestType, SwapKind, capped_to_budget, daily_quest, quest_variant
from .terrain import Terrain

#: Letzte Tage vor dem Ziel, in denen der Umfang sinkt (Tapering).
TAPER_DAYS = 10

#: Mehr als so viele Wochen vor dem Ziel läuft die Grundlagen-Phase.
BASE_PHASE_WEEKS = 12

#: Alle so viele Wochen (rückwärts vom Ziel gezählt) eine Erholungswoche.
RECOVERY_EVERY_WEEKS = 4

#: Längster Planungshorizont [Tage]; weiter entfernte Ziele werden abgelehnt.
MAX_GOAL_HORIZON_DAYS = 366


class GoalKind(Enum):
    RACE = "race"  # Rennen, Gravel-Event, RTF
    CLIMB = "climb"  # Alpenpass, Bergtour
    TOUR = "tour"  # Radreise, Langstrecke


class GoalPhase(Enum):
    BASE = "base"
    BUILD = "build"
    RECOVERY = "recovery"
    TAPER = "taper"
    EVENT = "event"


GOAL_FOCUS: dict[GoalKind, SkillTree] = {
    GoalKind.RACE: SkillTree.ROULEUR,
    GoalKind.CLIMB: SkillTree.CLIMBER,
    GoalKind.TOUR: SkillTree.ROULEUR,
}


@dataclass(frozen=True, slots=True)
class SeasonGoal:
    name: str
    day: date
    kind: GoalKind


def goal_phase(goal: SeasonGoal, today: date) -> GoalPhase | None:
    """Phase am Tag `today`; None, wenn das Ziel vorbei ist."""
    days = (goal.day - today).days
    if days < 0:
        return None
    if days == 0:
        return GoalPhase.EVENT
    if days <= TAPER_DAYS:
        return GoalPhase.TAPER
    weeks_left = -(-days // 7)  # aufgerundet: 1–7 Tage = Woche 1
    if weeks_left % RECOVERY_EVERY_WEEKS == 0:
        return GoalPhase.RECOVERY
    if weeks_left > BASE_PHASE_WEEKS:
        return GoalPhase.BASE
    return GoalPhase.BUILD


def goal_focus(goal: SeasonGoal | None, today: date) -> SkillTree | None:
    """Schwerpunkt, den das Ziel in Aufbau und Tapering vorschlägt (sonst None)."""
    if goal is None:
        return None
    if goal_phase(goal, today) in (GoalPhase.BUILD, GoalPhase.TAPER):
        return GOAL_FOCUS[goal.kind]
    return None


def event_quest(goal: SeasonGoal) -> Quest:
    return Quest(
        quest_type=QuestType.GOAL_EVENT,
        title="Tag X",
        narrative=(
            f"Heute ist es so weit: {goal.name}. Alles, was du in den letzten Wochen "
            "gesammelt hast, steckt in deinen Beinen. Fang ruhig an, iss und trink "
            "unterwegs, und genieß es."
        ),
        workout="Dein Saisonziel. Locker beginnen, gleichmäßig einteilen, unterwegs essen und trinken.",
        duration_min=None,
        intervals=None,
        reason="Dein Saisonziel ist heute.",
        title_key="questContent.goalEvent.title",
        narrative_key="questContent.goalEvent.narrative",
        workout_key="questContent.goalEvent.workout",
        reason_key="questContent.reason.goalEvent",
        params={"name": goal.name},
    )


def season_quest(
    daily_load: Mapping[date, float],
    today: date,
    stufe: FormStufe | None,
    *,
    goal: SeasonGoal | None = None,
    rest_week: bool = False,
    focus: SkillTree | None = None,
    rides_done: int = 0,
    terrain: Terrain | None = None,
    windy_today: bool = False,
    base_phase: bool = False,
    ebike: bool = False,
    session_cap_min: int | None = None,
) -> Quest:
    """Die Tages-Quest mit Saisonziel und Zeitbudget: daily_quest plus die Phase
    des Ziels; lockere Einheiten werden auf `session_cap_min` gekürzt.

    Ohne Ziel und Budget (oder vor der Einstufung) exakt daily_quest."""
    phase = goal_phase(goal, today) if goal is not None and stufe is not None else None
    if phase is GoalPhase.EVENT:
        return event_quest(goal)  # type: ignore[arg-type]
    quest = daily_quest(
        daily_load,
        today,
        stufe,
        rest_week=rest_week or phase is GoalPhase.RECOVERY,
        focus=focus,
        rides_done=rides_done,
        terrain=terrain,
        windy_today=windy_today,
        base_phase=base_phase,
        ebike=ebike,
    )
    if stufe is not None:
        quest = capped_to_budget(quest, session_cap_min, stufe)
    if phase is GoalPhase.RECOVERY and quest.quest_type is QuestType.RECOVERY:
        return replace(
            quest,
            reason="Erholungswoche vor deinem Ziel: Jetzt wird die Form eingelagert.",
            reason_key="questContent.reason.goalRecovery",
        )
    if phase is GoalPhase.TAPER and stufe is not None:
        shorter = quest_variant(quest, SwapKind.SHORTER, stufe)
        if shorter is not None:
            return replace(
                shorter,
                reason="Tapering: weniger Umfang, gleiche Intensität — frisch an den Start.",
                reason_key="questContent.reason.goalTaper",
            )
    return quest
