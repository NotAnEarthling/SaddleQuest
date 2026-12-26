"""Kampagnen / Story-Bögen (§10 Typ 3) und der Rückblick.

Teil der Service-Schicht (api/services/, s. dortiges __init__.py)."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import replace
from datetime import date, datetime, timezone

from sqlalchemy import func, select

from ...core.campaigns import (
    CAMPAIGNS,
    RECOVERY_CHAPTER_DAYS,
    CampaignState,
    ChapterKind,
    ChapterStats,
    evaluate_chapter,
    step_campaign,
    suggest_campaign,
)
from ...core.classification import (
    classify_form_stufe,
)
from ...core.constants import (
    HARD_DAY_SCORE,
    Sex,
    SkillTree,
)
from ...core.recap import (
    RecapRide,
    month_bounds,
    monthly_recap,
    months_with_rides,
)
from ...db.models import CampaignRecord as CampaignRecordRow
from ...db.models import PoiDiscovery as PoiDiscoveryRow
from ...db.models import Ride as RideRow
from ...db.models import User as UserRow

from .rides import counted_distance_m
from .history import (
    user_calibration,
)
from .progress import (
    _terrain_profile,
    ftp_for_classification,
)




def _utcnow_naive() -> datetime:
    """Aktuelle Zeit als naives UTC — passend zu den naiv-UTC-Startzeiten der DB."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _campaign_state_from_json(data: dict | None) -> CampaignState | None:
    if not data:
        return None
    try:
        return CampaignState(
            campaign_id=str(data["campaign_id"]),
            chapter_index=int(data["chapter_index"]),
            chapter_started_at=datetime.fromisoformat(data["chapter_started_at"]),
            xp_granted_chapters=tuple(data.get("xp_granted_chapters", [])),
        )
    except (KeyError, ValueError, TypeError):
        return None


def _campaign_state_to_json(state: CampaignState) -> dict:
    return {
        "campaign_id": state.campaign_id,
        "chapter_index": state.chapter_index,
        "chapter_started_at": state.chapter_started_at.isoformat(),
        "xp_granted_chapters": list(state.xp_granted_chapters),
    }


def _ride_is_hard(ride: RideRow, calibration: float) -> bool:
    """Eine „harte" Fahrt (Bossfight-Kandidat): kalibrierter Effort ≥ Tages-Schwelle."""
    return ride.effort_score is not None and ride.effort_score * calibration >= HARD_DAY_SCORE


def _hard_rides_by_day(rides: Sequence[RideRow], calibration: float) -> dict[date, int]:
    """Anzahl EINZELNER harter Fahrten je Kalendertag (§ Wochen-Bossfight).

    Bewusst je Fahrt, nicht die Tages-Summe: Der Wochen-Bossfight verlangt eine
    einzelne intensive Einheit — drei lockere Fahrten an einem Tag ergeben keinen
    Bossfight (siehe quests.weekly_progress)."""
    counts: dict[date, int] = defaultdict(int)
    for ride in rides:
        if _ride_is_hard(ride, calibration):
            counts[ride.start_time.date()] += 1
    return dict(counts)


def _chapter_stats(
    rides: Sequence[RideRow], since: datetime, calibration: float
) -> ChapterStats:
    """Verdichtete Kennzahlen der Fahrten seit `since` fürs aktuelle Kapitel.

    Grundlagen-Stunden zählen HÖCHSTENS EINE lockere Einheit je Kalendertag (die
    längste): Eine zweite Runde am selben Tag treibt den Kampagnen-Fortschritt
    nicht weiter — Übertrainings-Bremse (§14), bewusst enger als die reine
    Fahrtenzeit. Fitness/Historie sehen die zweite Fahrt weiter ehrlich (der
    Spiegel bleibt vollständig); nur die spielhafte Kampagnen-Gutschrift ist
    auf einen Trainingstag je Tag gedeckelt."""
    ride_count = hard = 0
    dist_m = ascent = 0.0
    best_dist_km = best_asc = best_speed_kmh = 0.0
    base_s_by_day: dict[date, float] = {}
    for r in rides:
        if r.start_time < since:
            continue
        ride_count += 1
        if _ride_is_hard(r, calibration):
            hard += 1
        else:
            day = r.start_time.date()
            base_s_by_day[day] = max(base_s_by_day.get(day, 0.0), r.moving_time_s or 0.0)
        dist_m += counted_distance_m(r)
        best_dist_km = max(best_dist_km, counted_distance_m(r) / 1000.0)
        if r.ascent_m is not None:
            ascent += r.ascent_m
            best_asc = max(best_asc, r.ascent_m)
        if r.top_speed_mps is not None:
            best_speed_kmh = max(best_speed_kmh, r.top_speed_mps * 3.6)
    return ChapterStats(
        ride_count=ride_count,
        hard_ride_count=hard,
        base_hours=sum(base_s_by_day.values()) / 3600.0,
        total_distance_km=dist_m / 1000.0,
        total_ascent_m=ascent,
        best_single_distance_km=best_dist_km,
        best_single_ascent_m=best_asc,
        best_single_top_speed_kmh=best_speed_kmh,
    )


def _campaign_view(campaign, state: CampaignState, stats: ChapterStats, stufe, now: datetime) -> dict:
    """API-Sicht der aktiven Kampagne: Kapitel, Ziele, Fortschritt (nachprüfbar, §3)."""
    chapter = campaign.chapters[state.chapter_index]
    if chapter.kind is ChapterKind.RECOVERY:
        # Zeitbasiert (§9): das Kapitel schaltet nach RECOVERY_CHAPTER_DAYS weiter,
        # egal ob gefahren oder geruht — Rast lässt sich nicht „erarbeiten". Der
        # Balken zählt deshalb die verstrichenen TAGE der Erholungswoche. Bewusst
        # NICHT „Rasttage": das behauptete sonst, man habe an den Tagen geruht,
        # auch wenn man gefahren ist (§3 ehrlicher Spiegel).
        tage = max(0, (now - state.chapter_started_at).days)
        goals = [{"label": "Erholungswoche", "current": float(tage), "target": float(RECOVERY_CHAPTER_DAYS), "done": tage >= RECOVERY_CHAPTER_DAYS}]
        fraction = min(1.0, tage / RECOVERY_CHAPTER_DAYS)
    elif stufe is None:
        goals, fraction = [], 0.0
    else:
        prog = evaluate_chapter(chapter, stats, stufe)
        goals = [{"label": g.label, "current": g.current, "target": g.target, "done": g.done} for g in prog.items]
        fraction = prog.fraction
    return {
        "campaign_id": campaign.id,
        "title": campaign.title,
        "subtitle": campaign.subtitle,
        "narrative": campaign.narrative,
        "title_reward": campaign.title_reward,
        "focus": campaign.focus.value,
        "chapter_index": state.chapter_index,
        "chapter_count": len(campaign.chapters),
        "chapter_title": chapter.title,
        "chapter_narrative": chapter.narrative,
        "chapter_workout": chapter.workout,
        "chapter_kind": chapter.kind.value,
        "rides_target": chapter.rides_target,
        "hard_rides_target": chapter.hard_rides_target,
        "goals": goals,
        "fraction": fraction,
        # Kurzliste aller Etappen für den Kartenpfad (Titel + Art je Kapitel).
        "chapters": [{"title": c.title, "kind": c.kind.value} for c in campaign.chapters],
    }


def _campaign_view_readonly(
    user: UserRow, stufe, rides: Sequence[RideRow], calibration: float, now: datetime | None = None
) -> dict | None:
    """Aktive Kampagne NUR ansehen, ohne fortzuschreiben/persistieren (ohne
    Session, z. B. in Tests)."""
    state = _campaign_state_from_json(user.active_campaign)
    if state is None:
        return None
    campaign = CAMPAIGNS.get(state.campaign_id)
    if campaign is None:
        return None
    now = now or _utcnow_naive()
    stats = _chapter_stats(rides, state.chapter_started_at, calibration)
    return _campaign_view(campaign, state, stats, stufe, now)


def sync_campaign(
    session,
    user: UserRow,
    stufe,
    rides: Sequence[RideRow],
    calibration: float,
    now: datetime | None = None,
) -> dict | None:
    """Kampagnen-Fortschritt anhand echter Fahrten fortschreiben + Sicht liefern.

    Schaltet höchstens EIN Kapitel je Aufruf weiter, schreibt Belohnungs-XP gut
    (§5-Ausnahme, verifiziert), trägt eine abgeschlossene Kampagne in die Chronik
    ein und leert dann den aktiven Zustand. Ohne aktive/gültige Kampagne → None.
    """
    state = _campaign_state_from_json(user.active_campaign)
    if state is None:
        return None
    campaign = CAMPAIGNS.get(state.campaign_id)
    if campaign is None:  # unbekannte id (z. B. entfernte Kampagne) → sauber leeren
        user.active_campaign = None
        session.commit()
        return None
    now = now or _utcnow_naive()

    # Vor der Einstufung (§7) wird nicht fortgeschrieben — nur angezeigt.
    if stufe is None:
        return _campaign_view(campaign, state, ChapterStats(), stufe, now)

    # Erholungs-Kapitel: ein harter Reiz (Bossfight) BRICHT die Rast — die Woche
    # beginnt an diesem Tag neu, statt stur die Kalendertage weiterzuzählen. Sonst
    # zeigte der Balken „Erholungswoche 6/7", obwohl man mittendrin hart gefahren
    # ist (§3 ehrlicher Spiegel; §9: Rast = KEIN harter Reiz). Lockere/kurze
    # Fahrten (unter HARD_DAY_SCORE) sind aktive Erholung und setzen NICHT zurück.
    chapter = campaign.chapters[state.chapter_index]
    if chapter.kind is ChapterKind.RECOVERY:
        harte_reize = [
            r.start_time
            for r in rides
            if r.start_time >= state.chapter_started_at and _ride_is_hard(r, calibration)
        ]
        if harte_reize:
            neuer_start = max(harte_reize)
            if neuer_start > state.chapter_started_at:
                state = replace(state, chapter_started_at=neuer_start)
                user.active_campaign = _campaign_state_to_json(state)
                session.commit()

    stats = _chapter_stats(rides, state.chapter_started_at, calibration)
    result = step_campaign(campaign, state, stats, stufe, now)

    changed = False
    if result.reward_awarded:
        user.campaign_bonus_xp = (user.campaign_bonus_xp or 0.0) + result.reward_awarded
        changed = True
    if result.gold_awarded:
        user.gold = (user.gold or 0) + result.gold_awarded
        changed = True
    if result.campaign_completed:
        session.add(
            CampaignRecordRow(
                user_id=user.id,
                campaign_id=campaign.id,
                title=result.title_awarded or campaign.title_reward,
                completed_at=now,
            )
        )
        user.active_campaign = None
        session.commit()
        return {
            "campaign_id": campaign.id,
            "just_completed": True,
            "title_reward": campaign.title_reward,
            "title": campaign.title,
        }
    if result.state is not None and result.state != state:
        user.active_campaign = _campaign_state_to_json(result.state)
        changed = True
    if changed:
        session.commit()

    final = result.state or state
    final_stats = _chapter_stats(rides, final.chapter_started_at, calibration)
    return _campaign_view(campaign, final, final_stats, stufe, now)


def start_campaign(session, user: UserRow, campaign_id: str, now: datetime | None = None) -> None:
    """Kampagne starten. Überschreibt eine laufende (Fortschritt verfällt — die
    UI warnt davor); das ist der bewusst gewählte Wechsel-Weg."""
    if campaign_id not in CAMPAIGNS:
        raise ValueError(f"Unbekannte Kampagne: {campaign_id}")
    now = now or _utcnow_naive()
    user.active_campaign = _campaign_state_to_json(CampaignState(campaign_id, 0, now, ()))
    session.commit()


def abandon_campaign(session, user: UserRow) -> None:
    """Kampagne abbrechen — Fortschritt verfällt, kein Chronik-Eintrag."""
    user.active_campaign = None
    session.commit()


def _form_stufe(user: UserRow, rides: Sequence[RideRow], today: date):
    """Aktuelle Form-Stufe (oder None vor der Einstufung, §7)."""
    ftp = ftp_for_classification(rides)
    if ftp is None:
        return None
    return classify_form_stufe(ftp, user.rider_weight_kg, Sex(user.sex), today.year - user.birth_year)


def _recap_rides(rides: Sequence[RideRow], calibration: float) -> list[RecapRide]:
    """DB-Zeilen → das, was der Rückblick-Kern braucht. Der Effort wird
    RPE-kalibriert übergeben, damit die Monats-XP zu der zählt, die der Held
    real gewonnen hat (dieselbe Kalibrierung wie Status/Formkurve)."""
    return [
        RecapRide(
            day=r.start_time.date(),
            distance_m=r.distance_m,
            ascent_m=r.ascent_m,
            moving_time_s=r.moving_time_s,
            effort_score=(r.effort_score * calibration) if r.effort_score is not None else None,
            best_20min_w=r.best_20min_w,
            top_speed_mps=r.top_speed_mps,
        )
        for r in rides
    ]


def user_recap(
    session, user: UserRow, year: int | None = None, month: int | None = None,
    today: date | None = None,
) -> dict:
    """Monats-Rückblick (§11): der Monat in ehrlichen Zahlen, „Wrapped"-Stil.

    Ohne (year, month) der jüngste Monat mit Fahrten; gibt es gar keine Fahrten,
    fällt es auf den laufenden Monat zurück (leerer, aber gültiger Rückblick).
    Jede Antwort trägt die Liste wählbarer Monate mit, damit die UI den Umschalter
    daraus bauen kann — ein Abruf genügt.
    """
    today = today or date.today()
    rides = list(user.rides)
    calibration = user_calibration(rides)
    recap_rides = _recap_rides(rides, calibration)

    available = months_with_rides(recap_rides)
    if year is None or month is None:
        year, month = available[0] if available else (today.year, today.month)

    recap = monthly_recap(recap_rides, year, month)
    start, end = month_bounds(year, month)

    # Meilensteine, die über die reinen Fahrtzahlen hinausgehen (Service-Wissen).
    # Stufe zu MonatsBEGINN vs. -ENDE: nur Fahrten bis dahin, sonst wäre es kein
    # historischer Vergleich. Die Stufe kann None sein (vor der Einstufung, §7).
    before_start = [r for r in rides if r.start_time.date() < start]
    before_end = [r for r in rides if r.start_time.date() < end]
    stufe_start = _form_stufe(user, before_start, start)
    stufe_end = _form_stufe(user, before_end, end)

    new_pois = session.scalar(
        select(func.count())
        .select_from(PoiDiscoveryRow)
        .where(
            PoiDiscoveryRow.user_id == user.id,
            PoiDiscoveryRow.discovered_at >= _naive_utc_start(start),
            PoiDiscoveryRow.discovered_at < _naive_utc_start(end),
        )
    )

    completed_campaigns = [
        rec.title
        for rec in user.campaign_records
        if start <= rec.completed_at.date() < end
    ]

    return {
        "year": year,
        "month": month,
        "has_rides": recap.has_rides,
        "metrics": _recap_metrics_dict(recap.metrics),
        "previous": _recap_metrics_dict(recap.previous),
        "best": {
            "longest_ride_km": recap.best.longest_ride_km,
            "most_ascent_m": recap.best.most_ascent_m,
            "best_20min_w": recap.best.best_20min_w,
            "top_speed_kmh": recap.best.top_speed_kmh,
        },
        "milestones": {
            "stufe_start": stufe_start.name if stufe_start is not None else None,
            "stufe_end": stufe_end.name if stufe_end is not None else None,
            "new_pois": int(new_pois or 0),
            "completed_campaigns": completed_campaigns,
        },
        "available_months": [{"year": y, "month": m} for y, m in available],
    }


def _recap_metrics_dict(m) -> dict:
    return {
        "ride_count": m.ride_count,
        "distance_km": m.distance_km,
        "ascent_m": m.ascent_m,
        "moving_hours": m.moving_hours,
        "xp": m.xp,
    }


def _naive_utc_start(day: date) -> datetime:
    """Tagesbeginn als naives UTC — dieselbe Konvention wie discovered_at."""
    return datetime(day.year, day.month, day.day)


def campaigns_overview(session, user: UserRow, today: date | None = None) -> dict:
    """Katalog + Vorschlag + aktiver Stand + Chronik (für die Kampagnen-Seite)."""
    today = today or date.today()
    rides = list(user.rides)
    calibration = user_calibration(rides)
    stufe = _form_stufe(user, rides, today)
    active = sync_campaign(session, user, stufe, rides, calibration)
    focus = SkillTree(user.focus) if user.focus else None
    terrain = _terrain_profile(rides).terrain
    catalog = [
        {
            "id": c.id,
            "title": c.title,
            "subtitle": c.subtitle,
            "focus": c.focus.value,
            "narrative": c.narrative,
            "title_reward": c.title_reward,
            "chapter_count": len(c.chapters),
        }
        for c in CAMPAIGNS.values()
    ]
    chronik = [
        {"campaign_id": r.campaign_id, "title": r.title, "completed_at": r.completed_at.isoformat()}
        for r in sorted(user.campaign_records, key=lambda r: r.completed_at, reverse=True)
    ]
    return {
        "active": active if active and not active.get("just_completed") else None,
        "suggested_id": suggest_campaign(focus, terrain).id,
        "catalog": catalog,
        "chronik": chronik,
    }
