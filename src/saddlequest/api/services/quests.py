"""Tages- und Wochen-Quests (§10).

Teil der Service-Schicht (api/services/, s. dortiges __init__.py)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from ...core.classification import (
    FormStufe,
    classify_form_stufe,
)
from ...core.constants import (
    Sex,
    SkillTree,
)
from ...core.quests import (
    HARD_QUEST_TYPES,
    QUEST_DAILY_GOLD,
    WEEKLY_CONSISTENCY_GOLD,
    DailyRideFacts,
    Quest,
    QuestType,
    SwapKind,
    daily_quest_check,
    daily_quest_done,
    quest_variant,
    swap_options,
    weekly_progress,
    weekly_quest,
    weekly_quest_done,
)
from ...core.terrain import (
    Terrain,
)
from ...core.season_goal import GoalKind, SeasonGoal, goal_focus, goal_phase, season_quest
from ...core.week_plan import RiddenDay, WeekPlan, project_week
from ...db.models import DailyQuest as DailyQuestRow
from ...db.models import User as UserRow

from .bikes import (
    user_is_ebike_only,
)
from .campaigns import (
    _campaign_view_readonly,
    _hard_rides_by_day,
    _ride_is_hard,
    sync_campaign,
)
from .forecast import (
    _last_ride_location,
    calendar_busy_days,
)
from .maintenance import (
    due_overview,
)
from .history import (
    _daily_load,
    _exploration_status,
    user_calibration,
)
from .progress import (
    _location_terrain,
    availability_of,
    _terrain_profile,
    _windy_today,
    ftp_for_classification,
    onboarding_done,
    qualifying_ebike_rides,
    qualifying_rides,
)




def _quest_to_payload(quest: Quest) -> dict:
    """Quest → JSON-fähiges Dict fürs Einfrieren (db.models.DailyQuest.payload)."""
    return {
        "quest_type": quest.quest_type.value,
        "title": quest.title,
        "narrative": quest.narrative,
        "workout": quest.workout,
        "duration_min": quest.duration_min,
        "intervals": list(quest.intervals) if quest.intervals is not None else None,
        "reason": quest.reason,
        "title_key": quest.title_key,
        "narrative_key": quest.narrative_key,
        "workout_key": quest.workout_key,
        "reason_key": quest.reason_key,
        "params": dict(quest.params),
    }


def _quest_from_payload(payload: dict) -> Quest:
    """Eingefrorenes Dict → Quest (identisch zur ursprünglich erzeugten)."""
    intervals = payload.get("intervals")
    return Quest(
        quest_type=QuestType(payload["quest_type"]),
        title=payload["title"],
        narrative=payload["narrative"],
        workout=payload["workout"],
        duration_min=payload["duration_min"],
        intervals=tuple(intervals) if intervals is not None else None,
        reason=payload["reason"],
        title_key=payload.get("title_key", ""),
        narrative_key=payload.get("narrative_key", ""),
        workout_key=payload.get("workout_key", ""),
        reason_key=payload.get("reason_key", ""),
        params=payload.get("params", {}),
    )


#: „Harte" Quest-Typen (Intervalle/Boss). Nur diese darf die Bereitschafts-Bremse
#: nachträglich herunterstufen (siehe _frozen_daily_quest).
_HARD_QUEST_TYPES = HARD_QUEST_TYPES


def _is_hard_quest(quest: Quest) -> bool:
    return quest.quest_type in _HARD_QUEST_TYPES


def _should_downgrade_frozen(
    stored: Quest, fresh: Quest, rides_today: Sequence[DailyRideFacts]
) -> bool:
    """Darf die Sicherheit die eingefrorene Quest herunterstufen? Nur wenn ein
    HARTER Auftrag steht, die frische Rechnung heute etwas Lockeres ergibt (Rast/
    Grundlage) UND der harte Auftrag noch NICHT erledigt ist. In EINE Richtung."""
    return (
        _is_hard_quest(stored)
        and not _is_hard_quest(fresh)
        and not daily_quest_done(stored, rides_today)
    )


def _frozen_daily_quest(
    session, user_id: int, day: date, fresh: Quest, rides_today: Sequence[DailyRideFacts] = ()
) -> Quest:
    """Die Tages-Quest des Tages festschreiben und zurückgeben (§9 Gedächtnis).

    Beim ERSTEN Abruf eines Tages wird `fresh` gespeichert; jeder weitere Abruf
    desselben Tages liefert exakt diese Quest — auch wenn inzwischen die Kampagne
    weitergesprungen ist oder das Mana gekippt ist. So bleibt eine erledigte
    Einheit den ganzen Tag „erledigt ✓"; Änderungen wirken erst morgen.

    EINE Ausnahme, in EINE Richtung: Sicherheit darf herunterstufen. Steht ein
    HARTER Auftrag (Boss/Intervalle) fest, den die Bereitschaft heute nicht mehr
    hergibt (`fresh` ist locker — Rast oder Grundlage, z. B. nach einem Logik-Deploy
    oder einer auslaugenden Fahrt), wird der stehende Boss durch die lockere Einheit
    ERSETZT und neu festgeschrieben — außer er ist schon erledigt (dann zählt die
    Leistung, §11). Nie umgekehrt: eine lockere Einheit wird nie zum Boss
    hochgestuft (Stabilität), und ein erledigter Boss bleibt stehen.
    """
    row = session.scalar(
        select(DailyQuestRow).where(
            DailyQuestRow.user_id == user_id, DailyQuestRow.quest_date == day
        )
    )
    if row is not None:
        stored = _quest_from_payload(row.payload)
        if _should_downgrade_frozen(stored, fresh, rides_today):
            row.payload = _quest_to_payload(fresh)
            session.commit()
            return fresh
        return stored
    session.add(
        DailyQuestRow(
            user_id=user_id,
            quest_date=day,
            payload=_quest_to_payload(fresh),
            created_at=datetime.now(timezone.utc).replace(tzinfo=None),
        )
    )
    try:
        session.commit()
    except IntegrityError:
        # Zwei fast gleichzeitige Abrufe: der andere war zuerst da — dessen
        # Fassung gilt, unsere verwerfen und die gespeicherte lesen.
        session.rollback()
        row = session.scalar(
            select(DailyQuestRow).where(
                DailyQuestRow.user_id == user_id, DailyQuestRow.quest_date == day
            )
        )
        if row is not None:
            return _quest_from_payload(row.payload)
    return fresh


def _grant_daily_quest_gold(
    session, user: UserRow, day: date, quest: Quest, rides_today: Sequence[DailyRideFacts]
) -> None:
    """Zahlt QUEST_DAILY_GOLD einmalig aus, sobald die eingefrorene Tages-Quest
    erledigt ist (§11 Ausdrucks-Ökonomie). Bewusst getrennt von
    `_frozen_daily_quest`: die bleibt ausschließlich fürs Einfrieren zuständig,
    hier geht es nur um die EINMALIGE Gutschrift (Idempotenz über
    `DailyQuestRow.gold_granted`, s. db/models.py — der Erledigt-Status selbst
    bleibt aus den Fahrten ableitbar, kein zweiter Wahrheitsspeicher)."""
    if not daily_quest_done(quest, rides_today):
        return
    row = session.scalar(
        select(DailyQuestRow).where(
            DailyQuestRow.user_id == user.id, DailyQuestRow.quest_date == day
        )
    )
    if row is None or row.gold_granted:
        return
    user.gold = (user.gold or 0) + QUEST_DAILY_GOLD
    row.gold_granted = True
    session.commit()


def _grant_weekly_quest_gold(session, user: UserRow, today: date) -> None:
    """Zahlt WEEKLY_CONSISTENCY_GOLD einmalig je Kalenderwoche aus, sobald die
    Wochen-Konsistenz-Quest erfüllt ist — NUR außerhalb einer Kampagne: läuft
    eine, zahlt stattdessen deren Kapitel-Abschluss (campaigns.py CHAPTER_GOLD)
    — keine doppelte Vergütung für dieselbe Woche."""
    monday = today - timedelta(days=today.weekday())
    if user.last_weekly_gold_week == monday:
        return
    user.gold = (user.gold or 0) + WEEKLY_CONSISTENCY_GOLD
    user.last_weekly_gold_week = monday
    session.commit()


def _quest_brief(quest: Quest | None) -> dict | None:
    """Schmale Quest-Form für die Wochenvorschau: Typ, Titel-Schlüssel, Zahlen."""
    if quest is None:
        return None
    return {
        "quest_type": quest.quest_type.value,
        "title": quest.title,
        "title_key": quest.title_key,
        "workout": quest.workout,
        "workout_key": quest.workout_key,
        "params": dict(quest.params),
    }


def _week_plan_payload(plan: WeekPlan) -> dict:
    return {
        "monday": plan.monday.isoformat(),
        "planned_min": plan.planned_min,
        "ridden_min": plan.ridden_min,
        "rides_target": plan.rides_target,
        "rides_done": plan.rides_done,
        "hard_target": plan.hard_target,
        "hard_done": plan.hard_done,
        "days": [
            {
                "day": d.day.isoformat(),
                "status": d.status.value,
                "quest": _quest_brief(d.quest),
                "planned_min": d.planned_min,
                "ridden_min": d.ridden_min,
                "ridden_hard": d.ridden_hard,
            }
            for d in plan.days
        ],
    }


def _ridden_this_week(rides, monday: date, today: date, calibration: float) -> dict[date, RiddenDay]:
    """Gefahrene Minuten und Härte je Tag der laufenden Woche (bis heute)."""
    minutes: dict[date, float] = {}
    hard: dict[date, bool] = {}
    for r in rides:
        d = r.start_time.date()
        if not (monday <= d <= today):
            continue
        minutes[d] = minutes.get(d, 0.0) + (r.moving_time_s or 0.0) / 60.0
        hard[d] = hard.get(d, False) or _ride_is_hard(r, calibration)
    return {d: RiddenDay(minutes=round(m), hard=hard[d]) for d, m in minutes.items()}


def _frozen_quests_between(db, user_id: int, start: date, end: date) -> dict[date, Quest]:
    """Eingefrorene Tages-Quests im Zeitraum [start, end) — fürs Soll vergangener Tage."""
    if db is None:
        return {}
    rows = db.scalars(
        select(DailyQuestRow).where(
            DailyQuestRow.user_id == user_id,
            DailyQuestRow.quest_date >= start,
            DailyQuestRow.quest_date < end,
        )
    )
    return {row.quest_date: _quest_from_payload(row.payload) for row in rows}


def _quest_stufe(user: UserRow, rides, today: date) -> tuple[FormStufe | None, bool]:
    """Dosier-/Gate-Stufe der Quests und ob der Nutzer nur E-Bike fährt.

    E-Bike-Explorer (§13): kein Watt-Fitness-Rang (form_stufe bleibt None fürs
    Display), aber nach der dauerbasierten Prüfung echte Quests + Kampagnen —
    dosiert auf einer neutralen Default-Stufe (WANDERER). Vor der Prüfung None →
    Aufnahme-Quest wie beim Muskelrad. Die Stufe hier ist rein die Dosier-/Gate-
    Stufe; der ANGEZEIGTE Rang (status.form_stufe) bleibt davon unberührt."""
    ebike = user_is_ebike_only(user)
    if ebike:
        return (FormStufe.WANDERER if onboarding_done(user, rides) else None), True
    ftp = ftp_for_classification(rides)
    if ftp is None:
        return None, False
    age_years = today.year - user.birth_year
    return classify_form_stufe(ftp, user.rider_weight_kg, Sex(user.sex), age_years), False


class SwapError(Exception):
    """Tausch nicht möglich; `code` ist ein i18n-tauglicher Fehlerschlüssel."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


_SWAP_META_KEYS = ("swapped_from", "swap_kind")


def _swap_state(db, user_id: int, day: date, stufe: FormStufe | None, done: bool) -> dict | None:
    """Tausch-Stand der heutigen Quest fürs Frontend: gewählte Variante + Optionen.

    Varianten beziehen sich immer auf den ursprünglichen Vorschlag der Engine,
    nicht auf eine schon getauschte Fassung (kein Hochschaukeln durch Ketten)."""
    if db is None or stufe is None:
        return None
    row = db.scalar(
        select(DailyQuestRow).where(DailyQuestRow.user_id == user_id, DailyQuestRow.quest_date == day)
    )
    if row is None:
        return None
    original = row.payload.get("swapped_from") or row.payload
    options = [] if done else [k.value for k in swap_options(_quest_from_payload(original), stufe)]
    return {"kind": row.payload.get("swap_kind"), "options": options}


def swap_daily_quest(session, user: UserRow, kind: str, today: date | None = None) -> None:
    """Tauscht die heutige Quest gegen eine Variante (kürzer/leichter/länger) oder
    stellt mit `reset` den Vorschlag der Engine wieder her.

    Nur solange die Quest nicht erledigt ist: danach zählt die Leistung (§11), und
    ein nachträglicher Tausch wäre ein Weg, Gold umzubuchen."""
    today = today or date.today()
    rides = list(user.rides)
    stufe, _ = _quest_stufe(user, rides, today)
    if stufe is None:
        raise SwapError("onboarding")
    # Sicherstellen, dass die heutige Quest festgeschrieben ist (erster Abruf).
    state = user_quests(user, today, session=session)
    if state["daily_done"]:
        raise SwapError("done")
    row = session.scalar(
        select(DailyQuestRow).where(DailyQuestRow.user_id == user.id, DailyQuestRow.quest_date == today)
    )
    if row is None:  # pragma: no cover - user_quests schreibt die Zeile immer
        raise SwapError("missing")
    original = row.payload.get("swapped_from") or {
        k: v for k, v in row.payload.items() if k not in _SWAP_META_KEYS
    }
    if kind == "reset":
        row.payload = dict(original)
    else:
        try:
            swap = SwapKind(kind)
        except ValueError as exc:
            raise SwapError("unknown") from exc
        variant = quest_variant(_quest_from_payload(original), swap, stufe)
        if variant is None:
            raise SwapError("unavailable")
        row.payload = {**_quest_to_payload(variant), "swapped_from": original, "swap_kind": swap.value}
    session.commit()


def season_goal_of(user: UserRow, today: date) -> SeasonGoal | None:
    """Das gesetzte Saisonziel, solange es nicht vorbei ist."""
    if not (user.goal_name and user.goal_date and user.goal_kind):
        return None
    if user.goal_date < today:
        return None
    try:
        kind = GoalKind(user.goal_kind)
    except ValueError:
        return None
    return SeasonGoal(name=user.goal_name, day=user.goal_date, kind=kind)


def _goal_payload(goal: SeasonGoal | None, today: date) -> dict | None:
    if goal is None:
        return None
    phase = goal_phase(goal, today)
    return {
        "name": goal.name,
        "date": goal.day.isoformat(),
        "kind": goal.kind.value,
        "phase": phase.value if phase else None,
        "days_left": (goal.day - today).days,
    }


def _candidate_days(user: UserRow, monday: date, cache_dir: Path | None):
    """An welchen Tagen der Woche kann gefahren werden? Wochentags-Verfügbarkeit
    (Einstellungen) und, mit Cache, belegte Kalendertage (§9)."""
    available = availability_of(user)
    busy = (
        calendar_busy_days(user, cache_dir, monday, monday + timedelta(days=7))
        if cache_dir is not None
        else set()
    )
    return lambda day: available[day.weekday()] and day not in busy


def user_quests(
    user: UserRow,
    today: date | None = None,
    *,
    location: tuple[float, float] | None = None,
    cache_dir: Path | None = None,
    session=None,
    read_session=None,
) -> dict:
    """Tages- und Wochen-Quest für den Quest-Endpoint (§9/§10).

    Die Gates entscheiden über die RPE-kalibrierte Last — wer die Fahrten
    härter erlebt, als das GPS-Modell schätzt, bekommt früher Erholung.

    `location` (§9, standortbasiert): der Ort, für den Gelände + Wetter gelten.
    Übergeben = aktueller Standort (GPS, „ich fahre HIER"); sonst der Start der
    jüngsten Fahrt mit Track. So passen sich Boss-Narrative und Wind dem
    Urlaubsort an, während Form/Mana (der Trainingsstand) mit dem Körper reisen.
    Ohne `cache_dir` (Tests, Offline) bleibt alles fahrtenbasiert wie zuvor.

    `read_session` (nur ohne `session`): rein LESENDER Blick auf die heute schon
    eingefrorene Tages-Quest — für den öffentlichen Widget-Feed. Er schreibt
    nichts fest und zahlt kein Gold aus; das bleibt dem Abruf in der App."""
    today = today or date.today()
    rides = list(user.rides)
    calibration = user_calibration(rides)
    daily_load = _daily_load(rides, calibration)
    focus = SkillTree(user.focus) if user.focus else None

    quest_stufe, ebike = _quest_stufe(user, rides, today)

    # Kampagne (§10 Typ 3): schaltet anhand echter Fahrten fort (nur mit Session,
    # sonst nur-lesend) und setzt für ihre Dauer den Fokus. Das aktuelle Kapitel
    # liefert später die Wochenziele. Die Gates bleiben unangetastet.
    campaign_view = None
    if session is not None:
        campaign_view = sync_campaign(session, user, quest_stufe, rides, calibration)
    else:
        campaign_view = _campaign_view_readonly(user, quest_stufe, rides, calibration)
    # Die Kampagne setzt Fokus UND Trainingsphase: eine Aufbau-Etappe gibt
    # Grundlage statt Boss, eine Erholungs-Etappe die Rast — echte Periodisierung.
    campaign_base_phase = False
    campaign_rest = False
    if campaign_view and not campaign_view.get("just_completed"):
        focus = SkillTree(campaign_view["focus"])
        kind = campaign_view.get("chapter_kind")
        campaign_base_phase = kind == "build"
        campaign_rest = kind == "recovery"
    # Saisonziel (core/season_goal): setzt Erholungswochen, Tapering und Tag X.
    # Den Schwerpunkt schlägt es nur vor, wenn keine Kampagne einen setzt.
    goal = season_goal_of(user, today)
    if not (campaign_view and not campaign_view.get("just_completed")):
        focus = goal_focus(goal, today) or focus
    # Zeitbudget: Minuten je Trainingstag = Wochenstunden / Wochenziel-Ausfahrten.
    session_cap = None
    if user.weekly_hours and quest_stufe is not None:
        target = (
            campaign_view["rides_target"]
            if campaign_view and not campaign_view.get("just_completed")
            else weekly_quest(quest_stufe).rides_target
        )
        session_cap = round(user.weekly_hours * 60 / max(1, target))

    # Ort bestimmen: expliziter Standort (GPS) schlägt den letzten Fahrort.
    if location is not None:
        loc, location_source = location, "gps"
    else:
        loc = _last_ride_location(rides)
        location_source = "last_ride" if loc is not None else None

    # Revier verpackt den harten Slot als „am Anstieg" oder „gegen den Wind"
    # (§9 Gelände-Boss). Vorrang hat das ORTS-Relief (weiß sofort am Urlaubsort,
    # ob es Anstiege gibt); scheitert der Abruf, greift die fahrtenbasierte
    # Ableitung. Unbekanntes wird wie flach behandelt.
    terrain: Terrain | None = None
    terrain_source: str | None = None
    if loc is not None and cache_dir is not None:
        terrain = _location_terrain(loc, cache_dir)
        if terrain is not None:
            terrain_source = "location"
    if terrain is None:
        terrain = _terrain_profile(rides).terrain
        terrain_source = "history" if terrain is not None else None

    windy = (
        _windy_today(loc, cache_dir, today)
        if loc is not None and cache_dir is not None
        else False
    )

    # Nur die 20-Min-Fahrten zaehlen fuer die Pruefung — genau das verspricht
    # der Quest-Text (§7).
    quest = season_quest(
        daily_load,
        today,
        quest_stufe,
        goal=goal,
        rest_week=campaign_rest,
        focus=focus,
        rides_done=len(qualifying_ebike_rides(rides) if ebike else qualifying_rides(rides)),
        terrain=terrain,
        windy_today=windy,
        base_phase=campaign_base_phase,
        ebike=ebike,
        session_cap_min=session_cap,
    )
    # Erledigt-Status der Tages-Quest gegen die HEUTIGEN Fahrten (§10 „verifizierbar",
    # §3.4 gesundes Coaching): Ist sie erfüllt, zeigt der Spiegel „erledigt ✓, jetzt
    # ist Ruhe Teil des Plans" statt weiter zur selben Einheit zu drängen. Eine zweite
    # Einheit ändert daran nichts — der Tages-XP-Cap (§14) bremst das Farmen ohnehin.
    # Steht VOR dem Einfrieren, weil das Sicherheits-Downgrade (unten) wissen muss,
    # ob ein festgeschriebener Boss schon erledigt ist.
    rides_today = [
        DailyRideFacts(
            moving_time_s=r.moving_time_s,
            is_hard=_ride_is_hard(r, calibration),
            zone2_s=r.zone2_s,
        )
        for r in rides
        if r.start_time.date() == today
    ]
    # Tages-Quest einfrieren (§9 Gedächtnis): Nach der Einstufung wird die eben
    # berechnete Quest beim ersten Abruf des Tages festgeschrieben und danach
    # unverändert wiedergegeben — so kippt sie nicht mitten am Tag um (Kampagnen-
    # Sprung, Mana-Wechsel). Die Aufnahmeprüfung (stufe None) bleibt bewusst
    # lebendig: Sie zählt die Prüf-Ritte mit. Ohne Session (nur-lesend) wird nicht
    # eingefroren — der einzige Aufrufer liefert aber ohnehin eine.
    if quest_stufe is not None and session is not None:
        quest = _frozen_daily_quest(session, user.id, today, quest, rides_today)
        _grant_daily_quest_gold(session, user, today, quest, rides_today)
    elif quest_stufe is not None and read_session is not None:
        stored_row = read_session.scalar(
            select(DailyQuestRow).where(
                DailyQuestRow.user_id == user.id, DailyQuestRow.quest_date == today
            )
        )
        if stored_row is not None:
            stored = _quest_from_payload(stored_row.payload)
            if not _should_downgrade_frozen(stored, quest, rides_today):
                quest = stored
    # Terra incognita erst nach bestandener Aufnahmeprüfung: Wer neu ist,
    # bekommt genau EINEN Auftrag (§7). Zwei Quests am ersten Tag verwässern
    # den Einstieg — entschieden am 16.07.2026 am echten Neu-Account.
    daily_check = daily_quest_check(quest, rides_today)
    campaign = campaign_view if (campaign_view and not campaign_view.get("just_completed")) else None
    result: dict = {
        "daily": quest,
        "daily_done": daily_check.done,
        # „measured" = echt mit Watt/Puls geprüft, „estimated" = Näherung ohne
        # Messdaten (reine GPS-Fahrt) — das Frontend kennzeichnet sie (§15).
        "daily_done_basis": daily_check.basis.value if daily_check.basis else None,
        # Quest-Tausch (kürzer/leichter/länger): nur im App-Abruf mit Session.
        "swap": _swap_state(session, user.id, today, quest_stufe, daily_check.done),
        "weekly": None,
        "week": None,
        "exploration": _exploration_status(user, rides) if quest_stufe is not None else None,
        "context": {
            "terrain": terrain.value if terrain is not None else None,
            "terrain_source": terrain_source,
            "location_source": location_source,
            "windy": windy,
        },
        "campaign": campaign,
        "goal": _goal_payload(goal, today),
        "weekly_hours": user.weekly_hours,
        # Wartungs-Quests (Werkstatt, Konzept 06.12.2026): additiv neben dem
        # Trainings-Slot wie die Erkundung, erst nach der Aufnahmeprüfung, nie Teil
        # der 80/20-Gates. Nur im App-Abruf (mit Session) — der Widget-Feed bleibt
        # schmal.
        "maintenance": (
            due_overview(session, user) if quest_stufe is not None and session is not None else None
        ),
    }
    if quest_stufe is not None:
        progress = weekly_progress(daily_load, today, _hard_rides_by_day(rides, calibration))
        # Läuft eine Kampagne, liefert das aktuelle Kapitel die Wochenziele —
        # EIN stimmiger Zielsatz statt zwei konkurrierender.
        if campaign is not None:
            # Kampagnen-Woche: Titel/Erzählung sind Kampagnen-Inhalt. Das Frontend
            # setzt sie aus dem ohnehin mitgelieferten `campaign`-Objekt zusammen
            # (campaign_id + Kapitel-Index) — darum hier keine eigenen i18n-Keys,
            # nur der deutsche Fallback-Text. Gold zahlt hier NICHT der Wochen-
            # Bonus, sondern der Kapitel-Abschluss (campaign_progress/step_campaign).
            result["weekly"] = {
                "title": f"{campaign['title']} — {campaign['chapter_title']}",
                "narrative": campaign["chapter_narrative"],
                "rides_target": campaign["rides_target"],
                "hard_rides_target": 0 if ebike else campaign["hard_rides_target"],
                "rides_done": progress.rides_done,
                "hard_rides_done": progress.hard_rides_done,
            }
        else:
            weekly = weekly_quest(quest_stufe)
            # E-Bike-Explorer (§13): keine Bossfights fordern — mit Motor sind
            # harte Intervalle sinnlos. Das Wochenziel bleibt reines Volumen
            # (Ausfahrten). Muss VOR dem Gold-Check greifen, sonst verlangt die
            # Auszahlung einen Bossfight, den die Anzeige gar nicht fordert.
            if ebike:
                weekly = replace(weekly, hard_rides_target=0)
            result["weekly"] = {
                "title": weekly.title,
                "narrative": weekly.narrative,
                "rides_target": weekly.rides_target,
                "hard_rides_target": weekly.hard_rides_target,
                "rides_done": progress.rides_done,
                "hard_rides_done": progress.hard_rides_done,
                "title_key": weekly.title_key,
                "narrative_key": weekly.narrative_key,
                "params": dict(weekly.params),
            }
            if session is not None and weekly_quest_done(progress, weekly):
                _grant_weekly_quest_gold(session, user, today)
        # Wochenvorschau (Soll/Ist): dieselbe Engine über die restliche Woche gelegt.
        # Wird bei jedem Abruf aus den echten Fahrten neu gerechnet, nichts wird
        # festgeschrieben (§9 „um die echte Fahrt herum planen").
        monday = today - timedelta(days=today.weekday())
        plan = project_week(
            daily_load,
            today,
            quest_stufe,
            quest,
            ridden=_ridden_this_week(rides, monday, today, calibration),
            past_quests=_frozen_quests_between(session or read_session, user.id, monday, today),
            rides_target=result["weekly"]["rides_target"],
            hard_target=result["weekly"]["hard_rides_target"],
            hard_done=progress.hard_rides_done,
            quest_fn=lambda load, day: season_quest(
                load,
                day,
                quest_stufe,
                goal=goal,
                rest_week=campaign_rest,
                focus=focus,
                terrain=terrain,
                base_phase=campaign_base_phase,
                ebike=ebike,
                session_cap_min=session_cap,
            ),
            fixed_days=frozenset({goal.day}) if goal is not None else frozenset(),
            candidate_days=_candidate_days(user, monday, cache_dir),
        )
        result["week"] = _week_plan_payload(plan)
    return result
