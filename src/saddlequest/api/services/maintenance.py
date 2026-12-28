"""Werkstatt: Bauteile, Serviceheft und Wartungs-Quests (Konzept 06.12.2026).

Teil der Service-Schicht (api/services/, s. dortiges __init__.py). Verdrahtet die
Tabellen bike_components/maintenance_events mit dem reinen Kern
core/maintenance.py. Gespeichert wird nur, was der Nutzer tut; jeder
Kilometerstand kommt bei jedem Abruf frisch aus den Fahrten.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...core.constants import (
    CHAIN_LUBES,
    MAINTENANCE_CATALOG,
    MAINTENANCE_MAX_QUESTS,
    MAINTENANCE_SNOOZE_DAYS,
    MAINTENANCE_UNDO_HOURS,
    MAINTENANCE_WEEKLY_GOLD_CAP,
)
from ...core.maintenance import (
    RESULTS,
    ComponentFacts,
    EventFacts,
    RideWear,
    TaskStatus,
    WearState,
    apply_weekly_cap,
    catalog_entry,
    component_status,
    component_tasks,
    default_kinds,
    effective_km,
    gold_for_entry,
    is_safety,
    is_wax,
    needs_quest,
    normalize_lube,
    positions,
    quest_sort_key,
    reminder_key,
    task_status,
)
from ...db.models import Bike as BikeRow
from ...db.models import BikeComponent as ComponentRow
from ...db.models import MaintenanceEvent as EventRow
from ...db.models import Ride as RideRow
from ...db.models import User as UserRow
from .bikes import BikeNotFoundError, _owned_bike


class ComponentNotFoundError(Exception):
    """Bauteil gibt es nicht (oder gehört einem anderen Nutzer). API -> 404."""


class EventNotFoundError(Exception):
    """Eintrag gibt es nicht (oder gehört einem anderen Nutzer). API -> 404."""


class UndoExpiredError(Exception):
    """Ein Eintrag lässt sich nur binnen 24 h zurücknehmen. API -> 409."""


class InvalidTaskError(Exception):
    """Aufgabe/Ergebnis passt nicht zum Bauteil. API -> 422."""


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


# --- Übersetzung DB → Kern ------------------------------------------------------


def _ride_wear(ride: RideRow) -> RideWear:
    weather = ride.weather or {}
    rain = weather.get("rain_m")
    return RideWear(
        start_time=ride.start_time,
        distance_m=ride.distance_m or 0.0,
        moving_time_s=ride.moving_time_s if ride.moving_time_s is not None else ride.duration_s,
        surface_shares=ride.surface_shares or {},
        rain_m=float(rain) if rain is not None else None,
        is_ebike=ride.is_ebike,
        indoor=bool(ride.indoor),
    )


def _facts(component: ComponentRow) -> ComponentFacts:
    return ComponentFacts(
        kind=component.kind,
        bike_type=component.bike.bike_type,
        installed_at=component.installed_at,
        removed_at=component.removed_at,
        start_offset_km=component.start_offset_km or 0.0,
        interval_overrides=component.interval_overrides,
        position=component.position,
        chain_lube=normalize_lube(component.bike.chain_lube),
    )


def _event_facts(component: ComponentRow) -> list[EventFacts]:
    return [EventFacts(task=e.task, result=e.result, done_at=e.done_at) for e in component.events]


def _bike_rides(bike: BikeRow) -> list[RideWear]:
    return [_ride_wear(r) for r in bike.rides]


def _owned_component(user: UserRow, component_id: int) -> ComponentRow:
    for bike in user.bikes:
        for comp in bike.components:
            if comp.id == component_id:
                return comp
    raise ComponentNotFoundError(f"Bauteil {component_id} nicht gefunden.")


def _snoozed(component: ComponentRow, task: str, today: date) -> bool:
    raw = (component.snoozed_until or {}).get(task)
    if not raw:
        return False
    try:
        return date.fromisoformat(raw) > today
    except ValueError:
        return False


# --- Bauteile anlegen -----------------------------------------------------------


def ensure_components(session: Session, bike: BikeRow, now: datetime | None = None) -> bool:
    """Legt beim ersten Öffnen der Werkstatt die Katalog-Bauteile an (idempotent).

    Neues Rad ohne Fahrten: alles „neu", kein Assistent. Bestandsrad MIT Fahrten:
    Zähler starten JETZT (keine Quest-Lawine aus 5.000 alten Kilometern), die Teile
    stehen auf „unbekannt" und fragen einmal freundlich nach (Assistent bzw.
    Bestandsaufnahme-Quest ohne Gold). Gibt True zurück, wenn etwas angelegt wurde."""
    if bike.components:
        return False
    now = now or _now()
    unknown = bool(bike.rides)
    for kind in default_kinds(bike.bike_type):
        # Reifen und Beläge je Seite ein eigenes Teil (vorn verschleißt anders).
        for position in positions(kind) or (None,):
            session.add(
                ComponentRow(
                    bike=bike,
                    kind=kind,
                    position=position,
                    installed_at=now,
                    inventory_pending=unknown,
                    created_at=now,
                )
            )
    session.flush()
    return True


def _active_components(bike: BikeRow) -> list[ComponentRow]:
    return [c for c in bike.components if c.removed_at is None]


# --- Ansichten ------------------------------------------------------------------


def _task_view(component: ComponentRow, status: TaskStatus, today: date) -> dict:
    return {
        "task": status.task,
        "state": status.state.value,
        "share": round(status.share, 3),
        "km_driven": round(status.km_driven, 1),
        "km_effective": round(status.km_effective, 1),
        "km_gravel": round(status.km_gravel, 1),
        "km_rain": round(status.km_rain, 1),
        "hours": round(status.hours, 1),
        "days": round(status.days, 1),
        "interval": status.interval,
        "catalog_interval": status.catalog_interval,
        "effective": status.effective,
        "rain_triggered": status.rain_triggered,
        "quest": needs_quest(status),
        "snoozed": _snoozed(component, status.task, today),
    }


def _component_view(component: ComponentRow, rides: list[RideWear], now: datetime) -> dict:
    component_facts = _facts(component)
    statuses = component_status(component_facts, rides, _event_facts(component), now)
    tasks = [_task_view(component, s, now.date()) for s in statuses]
    worst = max((s.share for s in statuses), default=0.0)
    events = sorted(component.events, key=lambda e: e.done_at, reverse=True)
    return {
        "id": component.id,
        "kind": component.kind,
        "position": component.position,
        "label": component.label,
        "safety": is_safety(component.kind),
        "installed_at": component.installed_at,
        "start_offset_km": component_facts.start_offset_km,
        "interval_overrides": component.interval_overrides,
        "hidden": component.hidden,
        "inventory_pending": component.inventory_pending,
        "worst_share": round(worst, 3),
        "tasks": tasks,
        "events": [_event_view(e, now) for e in events],
        "previous_lifetimes_km": _previous_lifetimes(component),
    }


def _event_view(event: EventRow, now: datetime) -> dict:
    return {
        "id": event.id,
        "task": event.task,
        "result": event.result,
        "done_at": event.done_at,
        "note": event.note,
        "was_due": event.was_due,
        "gold_granted": event.gold_granted,
        "undoable": now - event.created_at <= timedelta(hours=MAINTENANCE_UNDO_HOURS),
    }


def _lifetime_km(component: ComponentRow) -> float:
    """Gefahrene km eines (ausgebauten) Teils: Einbau bis Ausbau plus Offset."""
    until = component.removed_at or _now()
    km = sum(
        (r.distance_m or 0.0) / 1000.0
        for r in component.bike.rides
        if component.installed_at <= r.start_time < until
    )
    return km + (component.start_offset_km or 0.0)


def _previous_lifetimes(component: ComponentRow) -> list[float]:
    """Lebensdauer der Vorgänger dieses Teils (jüngster zuerst) — „deine letzte
    Kette hielt 3.400 km"."""
    by_id = {c.id: c for c in component.bike.components}
    out: list[float] = []
    seen: set[int] = set()
    cur = component
    while cur.replaces_id is not None and cur.replaces_id in by_id and cur.replaces_id not in seen:
        seen.add(cur.replaces_id)
        cur = by_id[cur.replaces_id]
        out.append(round(_lifetime_km(cur), 0))
    return out


def bike_workshop(session: Session, user: UserRow, bike_id: int, now: datetime | None = None) -> dict:
    """Die Werkstatt eines Rads: alle Bauteile mit Zustand je Aufgabe."""
    now = now or _now()
    bike = _owned_bike(user, bike_id)
    if ensure_components(session, bike, now):
        session.commit()
        session.refresh(bike)
    rides = _bike_rides(bike)
    comps = [_component_view(c, rides, now) for c in _active_components(bike)]
    visible = [c for c in comps if not c["hidden"]]
    # Fälliges zuerst, dann Katalog-Reihenfolge.
    order = list(MAINTENANCE_CATALOG.keys())
    comps.sort(
        key=lambda c: (c["hidden"], -c["worst_share"] if c["worst_share"] >= 0.8 else 0,
                       order.index(c["kind"]) if c["kind"] in order else len(order),
                       _POSITION_ORDER.get(c["position"], 0))
    )
    due_count = sum(
        1 for c in visible for t in c["tasks"] if t["state"] in ("due", "overdue")
    )
    return {
        "bike": {
            "id": bike.id,
            "name": bike.name,
            "bike_type": bike.bike_type,
            "is_ebike": bike.is_ebike,
            "archived": bike.archived,
            "chain_lube": normalize_lube(bike.chain_lube),
        },
        "chain_lubes": list(CHAIN_LUBES),
        "total_km": round(sum(r.distance_m for r in rides) / 1000.0, 1),
        "due_count": due_count,
        "top_shape": due_count == 0,
        "setup_pending": any(c["inventory_pending"] for c in visible),
        "components": comps,
        "weekly_gold": _weekly_gold(session, user, now),
        "weekly_gold_cap": MAINTENANCE_WEEKLY_GOLD_CAP,
        "reminders_enabled": bool(user.workshop_reminders),
    }


#: Vorn vor hinten, wie man am Rad entlang schaut.
_POSITION_ORDER = {"front": 0, "rear": 1}


def due_overview(session: Session, user: UserRow, now: datetime | None = None) -> dict:
    """Alles Fällige über alle aktiven Räder: Quests (höchstens drei, Sicherheit
    zuerst), Rest-Zähler und die Ampel je Rad für den Stall."""
    now = now or _now()
    today = now.date()
    created = False
    candidates: list[tuple[tuple, dict]] = []
    per_bike: dict[int, int] = {}
    inventory: list[dict] = []
    for bike in user.bikes:
        if bike.archived:
            continue
        created = ensure_components(session, bike, now) or created
        rides = _bike_rides(bike)
        pending = 0
        count = 0
        for comp in _active_components(bike):
            if comp.hidden:
                continue
            if comp.inventory_pending:
                pending += 1
            facts = _facts(comp)
            events = _event_facts(comp)
            for task in component_tasks(comp.kind):
                st = task_status(facts, task, rides, events, now)
                if st.state in (WearState.DUE, WearState.OVERDUE):
                    count += 1
                if needs_quest(st) and not _snoozed(comp, task, today):
                    candidates.append(
                        (
                            quest_sort_key(comp.kind, st),
                            {
                                "bike_id": bike.id,
                                "bike_name": bike.name,
                                "component_id": comp.id,
                                "kind": comp.kind,
                                "position": comp.position,
                                "label": comp.label,
                                "chain_lube": normalize_lube(bike.chain_lube),
                                "safety": is_safety(comp.kind),
                                **_task_view(comp, st, today),
                            },
                        )
                    )
        per_bike[bike.id] = count
        if pending:
            inventory.append({"bike_id": bike.id, "bike_name": bike.name, "parts": pending})
    if created:
        session.commit()
    candidates.sort(key=lambda kv: kv[0])
    items = [item for _, item in candidates]
    return {
        "quests": items[:MAINTENANCE_MAX_QUESTS],
        "more": max(0, len(items) - MAINTENANCE_MAX_QUESTS),
        "per_bike": [{"bike_id": k, "due": v} for k, v in per_bike.items()],
        "inventory": inventory,
        "weekly_gold": _weekly_gold(session, user, now),
        "weekly_gold_cap": MAINTENANCE_WEEKLY_GOLD_CAP,
    }


# --- Eintragen, Tauschen, Zurücknehmen ------------------------------------------


def _week_start(now: datetime) -> datetime:
    monday = now.date() - timedelta(days=now.date().weekday())
    return datetime(monday.year, monday.month, monday.day)


def _weekly_gold(session: Session, user: UserRow, now: datetime) -> int:
    total = session.scalar(
        select(func.coalesce(func.sum(EventRow.gold_granted), 0))
        .join(ComponentRow, EventRow.component_id == ComponentRow.id)
        .join(BikeRow, ComponentRow.bike_id == BikeRow.id)
        .where(BikeRow.user_id == user.id, EventRow.created_at >= _week_start(now))
    )
    return int(total or 0)


def log_event(
    session: Session,
    user: UserRow,
    component_id: int,
    *,
    task: str,
    result: str,
    done_at: datetime | None = None,
    note: str | None = None,
    new_label: str | None = None,
    now: datetime | None = None,
) -> dict:
    """Wartung eintragen. Zahlt Gold nach core/maintenance.gold_for_entry, gekürzt
    auf den Wochen-Deckel. „getauscht" baut das Teil aus und legt ein neues an —
    alle seine Aufgaben starten neu."""
    now = now or _now()
    comp = _owned_component(user, component_id)
    if comp.removed_at is not None:
        raise InvalidTaskError("Das Teil ist schon ausgebaut.")
    if task not in component_tasks(comp.kind):
        raise InvalidTaskError(f"Aufgabe {task!r} gibt es für {comp.kind!r} nicht.")
    if result not in RESULTS:
        raise InvalidTaskError(f"Ergebnis {result!r} ist unbekannt.")
    when = min(done_at or now, now)
    when = max(when, comp.installed_at)

    rides = _bike_rides(comp.bike)
    status = task_status(_facts(comp), task, rides, _event_facts(comp), when)
    decision = gold_for_entry(status, result, start_offset_km=comp.start_offset_km or 0.0)
    gold = apply_weekly_cap(decision.gold, _weekly_gold(session, user, now), MAINTENANCE_WEEKLY_GOLD_CAP)

    event = EventRow(
        component=comp,
        task=task,
        result=result,
        done_at=when,
        note=(note or None),
        was_due=decision.was_due,
        gold_granted=gold,
        created_at=now,
    )
    session.add(event)
    comp.inventory_pending = False
    snoozed = dict(comp.snoozed_until or {})
    if snoozed.pop(task, None) is not None:
        comp.snoozed_until = snoozed or None
    user.gold = (user.gold or 0) + gold

    replaced_km: float | None = None
    new_component_id: int | None = None
    if result == "replaced":
        comp.removed_at = when
        replaced_km = round(_lifetime_km(comp), 0)
        successor = ComponentRow(
            bike=comp.bike,
            kind=comp.kind,
            label=new_label if new_label is not None else comp.label,
            position=comp.position,
            installed_at=when,
            interval_overrides=comp.interval_overrides,
            replaces_id=comp.id,
            created_at=now,
        )
        session.add(successor)
        session.flush()
        new_component_id = successor.id
    session.commit()
    return {
        "event_id": event.id,
        "gold": gold,
        "gold_before_cap": decision.gold,
        "was_due": decision.was_due,
        "replaced_km": replaced_km,
        "new_component_id": new_component_id,
        "user_gold": user.gold,
    }


def undo_event(session: Session, user: UserRow, event_id: int, now: datetime | None = None) -> None:
    """Eigenen Eintrag binnen 24 h zurücknehmen; das Gold wird wieder abgezogen.
    War es ein Tausch, verschwindet das neue Teil und das alte ist wieder drin."""
    now = now or _now()
    event = None
    for bike in user.bikes:
        for comp in bike.components:
            for ev in comp.events:
                if ev.id == event_id:
                    event = ev
    if event is None:
        raise EventNotFoundError(f"Eintrag {event_id} nicht gefunden.")
    if now - event.created_at > timedelta(hours=MAINTENANCE_UNDO_HOURS):
        raise UndoExpiredError("Einträge lassen sich nur binnen 24 Stunden zurücknehmen.")
    comp = event.component
    user.gold = max(0, (user.gold or 0) - (event.gold_granted or 0))
    if event.result == "replaced":
        for succ in list(comp.bike.components):
            if succ.replaces_id == comp.id and succ.removed_at is None:
                comp.bike.components.remove(succ)
                session.delete(succ)
        comp.removed_at = None
    comp.events.remove(event)
    session.delete(event)
    session.commit()


def update_component(
    session: Session,
    user: UserRow,
    component_id: int,
    *,
    label: str | None = None,
    interval_overrides: dict | None = None,
    reset_intervals: bool = False,
    hidden: bool | None = None,
    start_offset_km: float | None = None,
    snooze_task: str | None = None,
    now: datetime | None = None,
) -> ComponentRow:
    """Name, Intervalle, Ausblenden, Offset oder „Später erinnern"."""
    now = now or _now()
    comp = _owned_component(user, component_id)
    if label is not None:
        comp.label = label.strip() or None
    if reset_intervals:
        comp.interval_overrides = None
    elif interval_overrides is not None:
        clean: dict[str, dict[str, float]] = {}
        for task, metrics in interval_overrides.items():
            if task not in component_tasks(comp.kind):
                raise InvalidTaskError(f"Aufgabe {task!r} gibt es für {comp.kind!r} nicht.")
            vals = {m: float(v) for m, v in (metrics or {}).items() if m in ("km", "hours", "months") and v and float(v) > 0}
            if vals:
                clean[task] = vals
        comp.interval_overrides = {**(comp.interval_overrides or {}), **clean} or None
    if hidden is not None:
        comp.hidden = hidden
    if start_offset_km is not None:
        comp.start_offset_km = max(0.0, float(start_offset_km))
    if snooze_task is not None:
        if snooze_task not in component_tasks(comp.kind):
            raise InvalidTaskError(f"Aufgabe {snooze_task!r} gibt es für {comp.kind!r} nicht.")
        until = (now.date() + timedelta(days=MAINTENANCE_SNOOZE_DAYS)).isoformat()
        comp.snoozed_until = {**(comp.snoozed_until or {}), snooze_task: until}
    session.commit()
    return comp


def add_custom_component(
    session: Session,
    user: UserRow,
    bike_id: int,
    *,
    kind: str,
    label: str | None,
    interval_km: float | None = None,
    interval_months: float | None = None,
    position: str | None = None,
    now: datetime | None = None,
) -> ComponentRow:
    """Eigenes Bauteil (oder ein Katalog-Teil, das der Radtyp sonst nicht hat,
    z. B. Federgabel am Gravelbike) in die Werkstatt stellen."""
    now = now or _now()
    bike = _owned_bike(user, bike_id)
    if kind not in MAINTENANCE_CATALOG:
        raise InvalidTaskError(f"Bauteil {kind!r} ist unbekannt.")
    allowed = positions(kind)
    if position is not None and position not in allowed:
        raise InvalidTaskError(f"Position {position!r} gibt es für {kind!r} nicht.")
    if allowed and position is None:
        raise InvalidTaskError(f"Für {kind!r} bitte vorn oder hinten wählen.")
    ensure_components(session, bike, now)
    overrides = None
    if interval_km or interval_months:
        task = component_tasks(kind)[0]
        metrics: dict[str, float] = {}
        if interval_km:
            metrics["km"] = float(interval_km)
        if interval_months:
            metrics["months"] = float(interval_months)
        overrides = {task: metrics}
    comp = ComponentRow(
        bike=bike, kind=kind, position=position, label=(label or None), installed_at=now,
        interval_overrides=overrides, created_at=now,
    )
    session.add(comp)
    session.commit()
    return comp


def setup_bike(
    session: Session, user: UserRow, bike_id: int, entries: list[dict], now: datetime | None = None
) -> None:
    """Einrichtungs-Assistent: je Teil „neu", „ca. ___ km", „weiß ich nicht" oder
    „habe ich nicht". „ca. ___ km" setzt den Offset (zahlt im ersten Intervall kein
    Gold), „weiß ich nicht" lässt die Bestandsaufnahme offen."""
    now = now or _now()
    bike = _owned_bike(user, bike_id)
    ensure_components(session, bike, now)
    by_id = {c.id: c for c in _active_components(bike)}
    for entry in entries:
        comp = by_id.get(int(entry.get("component_id", -1)))
        if comp is None:
            raise ComponentNotFoundError(f"Bauteil {entry.get('component_id')} nicht gefunden.")
        state = entry.get("state")
        if state == "new":
            comp.start_offset_km = 0.0
            comp.inventory_pending = False
            comp.hidden = False
            comp.installed_at = now
        elif state == "km":
            comp.start_offset_km = max(0.0, float(entry.get("km") or 0.0))
            comp.inventory_pending = False
            comp.hidden = False
        elif state == "unknown":
            comp.inventory_pending = True
            comp.hidden = False
        elif state == "absent":
            comp.hidden = True
            comp.inventory_pending = False
        else:
            raise InvalidTaskError(f"Zustand {state!r} ist unbekannt.")
    session.commit()


def ride_wear(user: UserRow, ride_id: int, now: datetime | None = None) -> dict | None:
    """Verschleiß einer Fahrt für die Fahrt-Auswertung: effektive km je Gruppe und
    was durch genau diese Fahrt fällig wurde. None ohne Rad oder Werkstatt."""
    now = now or _now()
    ride = next((r for r in user.rides if r.id == ride_id), None)
    if ride is None or ride.bike is None or not ride.bike.components:
        return None
    wear = _ride_wear(ride)
    chain_eff = effective_km(wear, catalog_entry("chain")["wear"])
    rain_share = (wear.rain_m or 0.0) / wear.distance_m if wear.distance_m else 0.0
    rides_all = _bike_rides(ride.bike)
    rides_without = [r for r in rides_all if r.start_time != ride.start_time]
    newly_due = []
    for comp in _active_components(ride.bike):
        if comp.hidden:
            continue
        facts = _facts(comp)
        events = _event_facts(comp)
        for task in component_tasks(comp.kind):
            after = task_status(facts, task, rides_all, events, now)
            before = task_status(facts, task, rides_without, events, now)
            if after.state in (WearState.DUE, WearState.OVERDUE) and before.state not in (
                WearState.DUE, WearState.OVERDUE
            ):
                newly_due.append({
                    "component_id": comp.id, "kind": comp.kind, "position": comp.position,
                    "label": comp.label, "task": task,
                    "chain_lube": normalize_lube(ride.bike.chain_lube),
                })
    return {
        "bike_id": ride.bike.id,
        "km": round(wear.distance_m / 1000.0, 1),
        "chain_km_effective": round(chain_eff, 1),
        "rain_share": round(min(max(rain_share, 0.0), 1.0), 2),
        "newly_due": newly_due,
    }


# --- Handy-Erinnerungen (Werkstatt-Ausbau 27.12.2026) -----------------------------
#
# Kein Push-Dienst: Die iOS- und die Android-App fragen diesen Stand selbst ab
# (nach einer hochgeladenen Fahrt und regelmäßig im Hintergrund) und zeigen eine
# LOKALE Mitteilung. Das Gerät merkt sich die gemeldeten Schlüssel; der Server
# speichert nichts dafür (§3, kein zweiter Wahrheitsspeicher).

_PART_NAMES = {
    "de": {
        "chain": "Kette", "brake_pads": "Bremsbeläge", "tires": "Reifen",
        "tubeless": "Tubeless-Milch", "cassette": "Kassette", "chainrings": "Kettenblätter",
        "cables": "Züge", "brake_fluid": "Bremsflüssigkeit", "fork": "Federgabel",
        "bearings": "Lager", "bike": "Rad", "custom": "Bauteil",
    },
    "en": {
        "chain": "chain", "brake_pads": "brake pads", "tires": "tyre",
        "tubeless": "tubeless sealant", "cassette": "cassette", "chainrings": "chainrings",
        "cables": "cables", "brake_fluid": "brake fluid", "fork": "fork",
        "bearings": "bearings", "bike": "bike", "custom": "part",
    },
}
_TASK_TITLES = {
    "de": {
        ("chain", "lube"): "Kette reinigen und ölen",
        ("chain", "check"): "Kettenlängung messen",
        ("tires", "check"): "{tire} prüfen",
        ("brake_pads", "check"): "Bremsbeläge {pos} prüfen",
        ("tubeless", "service"): "Tubeless-Milch nachfüllen",
        ("brake_fluid", "service"): "Bremse entlüften",
        ("fork", "service"): "Gabel-Service",
        ("bike", "inspect"): "Jahresinspektion",
    },
    "en": {
        ("chain", "lube"): "Clean and lube the chain",
        ("chain", "check"): "Measure chain wear",
        ("tires", "check"): "Check the {pos} tyre",
        ("brake_pads", "check"): "Check the {pos} brake pads",
        ("tubeless", "service"): "Top up tubeless sealant",
        ("brake_fluid", "service"): "Bleed the brakes",
        ("fork", "service"): "Fork service",
        ("bike", "inspect"): "Annual inspection",
    },
}
_POS_WORDS = {"de": {"front": "vorn", "rear": "hinten"}, "en": {"front": "front", "rear": "rear"}}
_TIRE_WORDS = {"front": "Vorderreifen", "rear": "Hinterreifen"}


def reminder_lang(accept_language: str | None) -> str:
    """de oder en aus dem Accept-Language-Kopf (Standard de, wie die Web-App)."""
    first = (accept_language or "").split(",")[0].strip().lower()
    return "en" if first.startswith("en") else "de"


_WAX_LUBE_TITLES = {"de": "Kette nachwachsen", "en": "Re-wax the chain"}


def reminder_title(
    kind: str,
    task: str,
    position: str | None,
    label: str | None,
    lang: str = "de",
    *,
    chain_lube: str | None = None,
) -> str:
    """Kurztitel einer Aufgabe für die Mitteilung, mit vorn/hinten. Gewachste
    Ketten werden nachgewachst, nicht geölt."""
    lang = lang if lang in _TASK_TITLES else "de"
    if (kind, task) == ("chain", "lube") and is_wax(chain_lube):
        return _WAX_LUBE_TITLES[lang]
    pos = _POS_WORDS[lang].get(position or "", "")
    template = _TASK_TITLES[lang].get((kind, task))
    if template is None:
        name = label or _PART_NAMES[lang].get(kind, kind)
        if pos:
            name = f"{name} ({pos})"
        template = f"{name} prüfen" if lang == "de" else f"Check {name}"
        return template
    tire = _TIRE_WORDS.get(position or "", "Reifen")
    text = template.format(pos=pos, tire=tire)
    return " ".join(text.split())  # ohne Position: doppeltes Leerzeichen weg


def reminders(
    session: Session, user: UserRow, now: datetime | None = None, lang: str = "de"
) -> dict:
    """Was die Handy-App melden soll: jede Aufgabe, die eine Wartungs-Quest wäre
    (fällig oder überfällig, nicht „später erinnern"), mit stabilem Schlüssel
    (core/maintenance.reminder_key) und fertigem Mitteilungstext.

    Legt nichts an: Ein Rad, dessen Werkstatt nie geöffnet wurde, meldet nichts."""
    now = now or _now()
    today = now.date()
    enabled = bool(user.workshop_reminders)
    found: list[tuple[tuple, dict]] = []
    if enabled:
        for bike in user.bikes:
            if bike.archived or not bike.components:
                continue
            rides = _bike_rides(bike)
            for comp in _active_components(bike):
                if comp.hidden:
                    continue
                facts = _facts(comp)
                events = _event_facts(comp)
                for task in component_tasks(comp.kind):
                    if _snoozed(comp, task, today):
                        continue
                    st = task_status(facts, task, rides, events, now)
                    last_id = max((e.id for e in comp.events if e.task == task), default=None)
                    key = reminder_key(
                        comp.id, task, st, last_event_id=last_id,
                        snoozed_until=(comp.snoozed_until or {}).get(task),
                    )
                    if key is None:
                        continue
                    found.append((
                        quest_sort_key(comp.kind, st),
                        {
                            "key": key,
                            "bike_id": bike.id,
                            "bike_name": bike.name,
                            "component_id": comp.id,
                            "kind": comp.kind,
                            "position": comp.position,
                            "task": task,
                            "state": st.state.value,
                            "safety": is_safety(comp.kind),
                            "text": reminder_title(
                                comp.kind, task, comp.position, comp.label, lang,
                                chain_lube=bike.chain_lube,
                            ),
                        },
                    ))
    found.sort(key=lambda kv: kv[0])
    items = [item for _, item in found]
    return {
        "enabled": enabled,
        "items": items,
        **_reminder_summary(items, lang),
    }


def _reminder_summary(items: list[dict], lang: str) -> dict:
    """Titel, Text und Ziel der einen zusammengefassten Mitteilung."""
    if not items:
        return {"title": None, "body": None, "path": None}
    bikes = {i["bike_id"] for i in items}
    first = items[0]
    if lang == "en":
        title = "🔧 Workshop: due now" if len(items) == 1 else f"🔧 Workshop: {len(items)} jobs due"
    else:
        title = "🔧 Werkstatt: jetzt fällig" if len(items) == 1 else f"🔧 Werkstatt: {len(items)} Aufgaben fällig"
    lines = []
    for i in items[:4]:
        line = i["text"]
        if len(bikes) > 1:
            line += f" ({i['bike_name']})"
        if i["state"] == "overdue":
            line += " · überfällig" if lang == "de" else " · overdue"
        lines.append(line)
    if len(items) > 4:
        lines.append(f"+{len(items) - 4} weitere" if lang == "de" else f"+{len(items) - 4} more")
    return {"title": title, "body": "\n".join(lines), "path": f"/werkstatt/{first['bike_id']}"}


def set_reminders(session: Session, user: UserRow, enabled: bool) -> None:
    user.workshop_reminders = bool(enabled)
    session.commit()


def set_chain_lube(session: Session, user: UserRow, bike_id: int, lube: str | None) -> None:
    """Kettenschmierung eines Rads setzen (Öl, Tropfwachs, Heißwachs; None = keine
    Angabe). Wirkt auf alle Antriebs-Zähler dieses Rads, denn die werden bei jedem
    Abruf neu gerechnet."""
    bike = _owned_bike(user, bike_id)
    if lube is not None and lube not in CHAIN_LUBES:
        raise InvalidTaskError(f"Schmierung {lube!r} ist unbekannt.")
    bike.chain_lube = lube
    session.commit()


__all__ = [
    "BikeNotFoundError",
    "ComponentNotFoundError",
    "EventNotFoundError",
    "UndoExpiredError",
    "InvalidTaskError",
    "ensure_components",
    "bike_workshop",
    "due_overview",
    "log_event",
    "undo_event",
    "update_component",
    "add_custom_component",
    "setup_bike",
    "ride_wear",
    "reminders",
    "reminder_lang",
    "reminder_title",
    "set_chain_lube",
    "set_reminders",
]
