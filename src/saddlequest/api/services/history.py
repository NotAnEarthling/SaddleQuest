"""Verlauf, Skill-Summen, Kalibrierung, Trainingslast, Erkundungs-Status.

Teil der Service-Schicht (api/services/, s. dortiges __init__.py)."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from datetime import date


from ...core.constants import (
    EXPLORATION_MIN_NEW_GRAVEL_M,
    SkillTree,
)
from ...core.quests import (
    exploration_quest,
)
from ...core.rpe import calibration_factor, srpe_score
from ...core.history import (
    HistorySpan,
    RideSummary,
    build_history,
    span_window,
)
from ...core.skills import suggested_focus
from ...db.models import Ride as RideRow
from ...db.models import User as UserRow






def _exploration_status(user: UserRow, rides: Sequence[RideRow]) -> dict:
    """Erkundungs-Quest (§10 Typ 4): leistungsunabhängig — additiv neben dem
    Trainings-Slot, NICHT in der 80/20-Gate-Kaskade. Der Fortschritt ist die
    Historie (entdeckte Zellen) plus der Fund der letzten OSM-Fahrt.

    Der Aufrufer entscheidet, OB sie gezeigt wird: während der Aufnahmeprüfung
    (§7) nicht — siehe user_quests."""
    # „Zuletzt" = jüngste Fahrt; die id bricht Gleichstände bei gleichem
    # start_time nach Upload-Reihenfolge (mehrere Fahrten am selben Tag).
    last_new = next(
        (
            r.new_gravel_m
            for r in sorted(rides, key=lambda r: (r.start_time, r.id), reverse=True)
            if r.new_gravel_m is not None
        ),
        None,
    )
    return {
        "quest": exploration_quest(),
        "explored_cell_count": len(user.explored_cells or []),
        "last_new_gravel_m": round(last_new, 1) if last_new is not None else None,
        "completed": bool(last_new is not None and last_new >= EXPLORATION_MIN_NEW_GRAVEL_M),
    }


#: Gültige Tree-Namen der JSON-Spalte `rides.skill_points`.
_SKILL_TREE_NAMES = frozenset(tree.value for tree in SkillTree)


def _skill_totals(rides: Sequence[RideRow]) -> dict[str, float]:
    """Gesamt-Skillpunkte je Tree (§12) — Summe über alle verbuchten Fahrten."""
    totals = {tree.value: 0.0 for tree in SkillTree}
    for ride in rides:
        for tree, value in (ride.skill_points or {}).items():
            if tree in totals:
                totals[tree] += value
    return {tree: round(value, 1) for tree, value in totals.items()}


def _ride_summary(row: RideRow) -> RideSummary:
    """DB-Zeile -> das, was der Verlauf braucht (der Kern kennt kein SQLAlchemy)."""
    return RideSummary(
        day=row.start_time.date(),
        effort_score=row.effort_score,
        distance_m=row.distance_m,
        duration_s=row.duration_s,
        best_20min_w=row.best_20min_w,
        normalized_power_w=row.normalized_power_w,
        moving_time_s=row.moving_time_s,
        top_speed_mps=row.top_speed_mps,
        # Unbekannte Tree-Namen ignorieren: Die JSON-Spalte ist aelter als jede
        # kuenftige Umbenennung, und ein KeyError beim Zeichnen waere absurd.
        skill_points={
            SkillTree(name): value
            for name, value in (row.skill_points or {}).items()
            if name in _SKILL_TREE_NAMES
        },
    )


def user_history(
    user: UserRow, span: HistorySpan, today: date | None = None
) -> dict:
    """Verlaufskurve fuer die Verlaufsansicht (§3/§5)."""
    today = today or date.today()
    since, bucket = span_window(span, today)
    points = build_history(
        [_ride_summary(r) for r in user.rides], bucket, today=today, since=since
    )
    return {
        "span": span.value,
        "bucket": bucket.value,
        "points": [
            {
                "day": p.day,
                "fitness": round(p.fitness, 2),
                "fatigue": round(p.fatigue, 2),
                "mana": round(p.mana, 4),
                "skills": {tree.value: round(v, 1) for tree, v in p.skills.items()},
                "load": round(p.load, 1),
                "distance_m": round(p.distance_m, 1),
                "duration_s": round(p.duration_s, 1),
                "ride_count": p.ride_count,
                "moving_time_s": round(p.moving_time_s, 1),
                "best_20min_w": round(p.best_20min_w, 1) if p.best_20min_w else None,
                "top_speed_mps": (
                    round(p.top_speed_mps, 2) if p.top_speed_mps is not None else None
                ),
                "avg_speed_mps": (
                    round(p.avg_speed_mps, 2) if p.avg_speed_mps is not None else None
                ),
                "normalized_power_w": (
                    round(p.normalized_power_w, 1)
                    if p.normalized_power_w is not None
                    else None
                ),
            }
            for p in points
        ],
    }


def _suggested_focus(rides: Sequence[RideRow]) -> str | None:
    """Fokus-Vorschlag als roher Tree-Name (§12); None ohne verwertbare Fahrten."""
    totals = {SkillTree(name): value for name, value in _skill_totals(rides).items()}
    suggestion = suggested_focus(totals)
    return suggestion.value if suggestion is not None else None


def user_calibration(rides: Sequence[RideRow]) -> float:
    """RPE-Kalibrier-Faktor des Nutzers (§8) aus allen beantworteten Fahrten."""
    pairs = [
        (srpe_score(r.rpe, r.duration_s), r.effort_score)
        for r in rides
        if r.rpe is not None and r.effort_score is not None
    ]
    return calibration_factor(pairs)


def _daily_load(rides: Sequence[RideRow], calibration: float = 1.0) -> dict[date, float]:
    """Effort-Score-Summe je Kalendertag (UTC) — Futter für PMC und Quest-Engine.

    `calibration` skaliert die Last für Coaching-Zwecke; XP-Rechnungen rufen
    ohne Faktor auf (rohe Scores, §5)."""
    daily: dict[date, float] = defaultdict(float)
    for r in rides:
        if r.effort_score is not None:
            daily[r.start_time.date()] += r.effort_score * calibration
    return dict(daily)


# --- POI-Erkundung (§10.1) ---------------------------------------------------
# Kachel-basiertes Nachladen: Ein Kartenausschnitt wird in ein festes Grad-Raster
# zerlegt; jede berührte Kachel wird EINMAL aus Overpass geholt (Platten-Cache in
# fetch_pois) und ihre POIs per osm_ref in die DB dedupliziert. So füllt sich
# „ganz Deutschland" nach und nach, ohne je einen Massen-Import zu fahren.
