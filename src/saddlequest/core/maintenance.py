"""Werkstatt: Verschleißzähler und Wartungs-Quests (Konzept 06.12.2026, §13 Stall).

Rein funktional wie der Rest von core/: Fahrten + Bauteil + Wartungs-Einträge
rein → Kilometerstand, Zustand und Gold-Anspruch raus. Kein DB, kein FastAPI.

Grundsatz (§3, kein zweiter Wahrheitsspeicher): Gespeichert wird nur, was der
Nutzer TUT (Teil eingebaut, Wartung eingetragen). Jeder Kilometerstand wird hier
bei jedem Aufruf neu aus den Fahrten gerechnet.

Wartung ist Selbstauskunft und nicht an Fahrtdaten prüfbar. Darum zahlt sie nur
Gold (Ausdrucks-Ökonomie, §11), nie XP/Form/Skill — und nur, wenn die Aufgabe
durch echtes Fahren fällig wurde (ab 80 %), gemessen auch am Katalog-Intervall.
So lässt sich nichts grinden.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from .constants import (
    CHAIN_LUBES,
    INDOOR_WEAR_FACTORS,
    MAINTENANCE_CATALOG,
    MAINTENANCE_DUE_SHARE,
    MAINTENANCE_GOLD,
    MAINTENANCE_GOLD_MIN_CATALOG_SHARE,
    MAINTENANCE_LUBE_FACTORS,
    MAINTENANCE_OVERDUE_SHARE,
    MAINTENANCE_POSITION_FACTORS,
    MAINTENANCE_RAIN_LUBE_M,
    MAINTENANCE_RAIN_LUBE_M_WAX,
    MAINTENANCE_REPLACE_GOLD,
    MAINTENANCE_SOON_SHARE,
    MAINTENANCE_WORN_SOON_FACTOR,
    WEAR_EBIKE_FACTORS,
    WEAR_SURFACE_FACTORS,
    WEAR_WET_FACTORS,
)

#: Tage je Monat für Zeit-Intervalle (gregorianisches Mittel).
DAYS_PER_MONTH = 30.4375
#: Schotter-Klassen für die Aufschlüsselung „davon x km Schotter".
_GRAVEL_KEYS = ("gravel_compacted", "gravel_rough", "trail")

#: Ergebnis eines Wartungs-Eintrags.
RESULTS = ("ok", "worn_soon", "replaced")


class WearState(Enum):
    OK = "ok"
    SOON = "soon"
    DUE = "due"
    OVERDUE = "overdue"


@dataclass(frozen=True, slots=True)
class RideWear:
    """Was der Zähler über EINE Fahrt wissen muss — nur Aggregat-Spalten, keine
    Tracks (läuft auf dem Pi in Millisekunden). `rain_m` None = kein Wetter."""

    start_time: datetime
    distance_m: float
    moving_time_s: float | None
    surface_shares: Mapping[str, float]
    rain_m: float | None
    is_ebike: bool = False
    #: Heimtrainer (core/indoor.py): kein Untergrund, kein Regen; Verschleiß je
    #: Gruppe nach INDOOR_WEAR_FACTORS (Kette ja, Reifen/Bremsen nein).
    indoor: bool = False


@dataclass(frozen=True, slots=True)
class ComponentFacts:
    """Ein eingebautes Teil, wie der Kern es braucht."""

    kind: str
    bike_type: str
    installed_at: datetime
    removed_at: datetime | None = None
    start_offset_km: float = 0.0
    interval_overrides: Mapping[str, Mapping[str, float]] | None = None
    #: "front"/"rear" bei Reifen und Belägen (s. MAINTENANCE_POSITION_FACTORS),
    #: sonst None.
    position: str | None = None
    #: Kettenschmierung des Rads (CHAIN_LUBES), None = nicht angegeben (wie Öl).
    chain_lube: str | None = None


@dataclass(frozen=True, slots=True)
class EventFacts:
    task: str
    result: str
    done_at: datetime


@dataclass(frozen=True, slots=True)
class TaskStatus:
    """Stand EINER Aufgabe eines Bauteils seit der letzten Erledigung."""

    task: str
    km_driven: float
    km_effective: float
    km_gravel: float
    km_rain: float
    hours: float
    days: float
    interval: dict[str, float]  # gültiges Intervall (Overrides, „noch gut genug")
    catalog_interval: dict[str, float]
    share: float  # Anteil am gültigen Intervall (Maximum über die Metriken)
    catalog_share: float  # Anteil am Katalog-Intervall (Grundlage fürs Gold)
    state: WearState
    rain_triggered: bool
    first_interval: bool  # noch nie eingetragen (Start-Offset zählt mit)
    effective: bool  # zählt die Aufgabe effektive km?
    quest: bool  # erzeugt sie bei Fälligkeit eine Quest?


def catalog_entry(kind: str) -> dict:
    return MAINTENANCE_CATALOG.get(kind, MAINTENANCE_CATALOG["custom"])


def default_kinds(bike_type: str) -> list[str]:
    """Die Standard-Bauteile für einen Radtyp (Katalog-Reihenfolge)."""
    return [k for k, spec in MAINTENANCE_CATALOG.items() if bike_type in spec["types"]]


def positions(kind: str) -> tuple[str, ...]:
    """Die Einbau-Positionen eines Bauteils: ("front", "rear") bei Reifen und
    Belägen, sonst leer (ein Teil je Rad)."""
    return tuple(catalog_entry(kind).get("positions", ()))


def position_factor(kind: str, position: str | None) -> float:
    """Faktor aufs Katalog-Intervall je Position (1,0 ohne Position)."""
    if not position:
        return 1.0
    return float(MAINTENANCE_POSITION_FACTORS.get(kind, {}).get(position, 1.0))


def normalize_lube(lube: str | None) -> str | None:
    """Gültige Kettenschmierung oder None (unbekannte Werte zählen wie keine Angabe)."""
    return lube if lube in CHAIN_LUBES else None


def is_wax(lube: str | None) -> bool:
    return normalize_lube(lube) in ("drip_wax", "hot_wax")


def lube_factor(kind: str, task: str, lube: str | None) -> float:
    """Faktor aufs Katalog-Intervall je Kettenschmierung (1,0 bei Öl/ohne Angabe
    und für alle Teile außerhalb des Antriebs)."""
    lube = normalize_lube(lube)
    if lube is None:
        return 1.0
    return float(MAINTENANCE_LUBE_FACTORS.get(lube, {}).get(f"{kind}.{task}", 1.0))


def rain_lube_threshold_m(lube: str | None) -> float:
    """Ab so viel Regen [m] auf einer Fahrt ist das Nachschmieren sofort fällig."""
    return MAINTENANCE_RAIN_LUBE_M_WAX if is_wax(lube) else MAINTENANCE_RAIN_LUBE_M


def component_tasks(kind: str) -> list[str]:
    return list(catalog_entry(kind)["tasks"].keys())


def is_safety(kind: str) -> bool:
    return bool(catalog_entry(kind)["safety"])


def wear_factor(ride: RideWear, wear_group: str) -> float:
    """Verschleiß-Faktor einer Fahrt: Gelände gewichtet nach Anteilen, Regen-Anteil
    mit Nässe-Faktor, E-Bike obendrauf. Fehlt Untergrund oder Wetter (alte Fahrt,
    Netzfehler), zählt der jeweilige Teil mit 1,0 — nie eine erfundene Zahl."""
    if ride.indoor:
        f_ebike = WEAR_EBIKE_FACTORS[wear_group] if ride.is_ebike else 1.0
        return INDOOR_WEAR_FACTORS[wear_group] * f_ebike
    surf = WEAR_SURFACE_FACTORS[wear_group]
    known = 0.0
    weighted = 0.0
    for key, factor in surf.items():
        share = float((ride.surface_shares or {}).get(key, 0.0) or 0.0)
        if share > 0:
            known += share
            weighted += share * factor
    known = min(known, 1.0)
    f_surface = weighted + (1.0 - known) * 1.0 if known > 0 else 1.0
    rain_share = 0.0
    if ride.rain_m and ride.distance_m > 0:
        rain_share = min(max(ride.rain_m / ride.distance_m, 0.0), 1.0)
    f_wet = 1.0 + rain_share * (WEAR_WET_FACTORS[wear_group] - 1.0)
    f_ebike = WEAR_EBIKE_FACTORS[wear_group] if ride.is_ebike else 1.0
    return f_surface * f_wet * f_ebike


def effective_km(ride: RideWear, wear_group: str) -> float:
    return ride.distance_m / 1000.0 * wear_factor(ride, wear_group)


def catalog_interval(
    kind: str,
    task: str,
    bike_type: str,
    position: str | None = None,
    chain_lube: str | None = None,
) -> dict[str, float]:
    """Katalog-Intervall einer Aufgabe für Radtyp, Position und Kettenschmierung.
    Die Faktoren gelten nur für Strecke und Stunden; Monate (Gummi altert vorn wie
    hinten) bleiben."""
    intervals = catalog_entry(kind)["tasks"][task]["intervals"]
    if bike_type in intervals:
        base = dict(intervals[bike_type])
    else:
        # Teil, das der Radtyp normalerweise nicht hat (z. B. Tubeless am Rennrad):
        # das erste vorhandene Intervall.
        base = dict(next(iter(intervals.values())))
    factor = position_factor(kind, position) * lube_factor(kind, task, chain_lube)
    if factor == 1.0:
        return base
    return {m: (v * factor if m in ("km", "hours") else v) for m, v in base.items()}


def _metric_shares(values: Mapping[str, float], interval: Mapping[str, float]) -> float:
    shares = [values[m] / v for m, v in interval.items() if v and v > 0 and m in values]
    return max(shares, default=0.0)


def _state_for(share: float) -> WearState:
    if share >= MAINTENANCE_OVERDUE_SHARE:
        return WearState.OVERDUE
    if share >= MAINTENANCE_DUE_SHARE:
        return WearState.DUE
    if share >= MAINTENANCE_SOON_SHARE:
        return WearState.SOON
    return WearState.OK


def task_status(
    component: ComponentFacts,
    task: str,
    rides: Sequence[RideWear],
    events: Sequence[EventFacts],
    now: datetime,
) -> TaskStatus:
    """Stand einer Aufgabe: Zähler laufen ab der letzten Erledigung DIESER Aufgabe
    (sonst ab Einbau). Fahrten vor dem Einbau oder nach dem Ausbau zählen nie."""
    spec = catalog_entry(component.kind)
    task_spec = spec["tasks"][task]
    wear_group = spec["wear"]

    own = sorted(
        (e for e in events if e.task == task and e.done_at <= now), key=lambda e: e.done_at
    )
    last = own[-1] if own else None
    since = max(last.done_at, component.installed_at) if last else component.installed_at
    until = min(component.removed_at, now) if component.removed_at else now

    km_driven = km_eff = km_gravel = km_rain = hours = 0.0
    rain_triggered = False
    rain_threshold = rain_lube_threshold_m(component.chain_lube)
    for ride in rides:
        if not (since <= ride.start_time < until):
            continue
        km = ride.distance_m / 1000.0
        km_driven += km
        km_eff += effective_km(ride, wear_group)
        gravel_share = sum(
            float((ride.surface_shares or {}).get(k, 0.0) or 0.0) for k in _GRAVEL_KEYS
        )
        km_gravel += km * min(gravel_share, 1.0)
        km_rain += (ride.rain_m or 0.0) / 1000.0
        hours += (ride.moving_time_s or 0.0) / 3600.0
        if task_spec.get("rain_trigger") and (ride.rain_m or 0.0) >= rain_threshold:
            rain_triggered = True

    first_interval = last is None
    if first_interval and component.start_offset_km > 0:
        km_driven += component.start_offset_km
        km_eff += component.start_offset_km

    days = max((until - since).total_seconds() / 86400.0, 0.0)
    catalog_iv = catalog_interval(
        component.kind, task, component.bike_type, component.position, component.chain_lube
    )
    overrides = (component.interval_overrides or {}).get(task)
    interval = {m: float(v) for m, v in (overrides or catalog_iv).items() if v}
    if last is not None and last.result == "worn_soon":
        interval = {m: v * MAINTENANCE_WORN_SOON_FACTOR for m, v in interval.items()}

    effective = bool(task_spec.get("effective"))
    values = {
        "km": km_eff if effective else km_driven,
        "hours": hours,
        "months": days / DAYS_PER_MONTH,
    }
    share = _metric_shares(values, interval)
    catalog_share = _metric_shares(values, catalog_iv)
    if rain_triggered:
        share = max(share, MAINTENANCE_DUE_SHARE)
        catalog_share = max(catalog_share, MAINTENANCE_DUE_SHARE)

    return TaskStatus(
        task=task,
        km_driven=km_driven,
        km_effective=km_eff,
        km_gravel=km_gravel,
        km_rain=km_rain,
        hours=hours,
        days=days,
        interval=interval,
        catalog_interval=catalog_iv,
        share=share,
        catalog_share=catalog_share,
        state=_state_for(share),
        rain_triggered=rain_triggered,
        first_interval=first_interval,
        effective=effective,
        quest=bool(task_spec.get("quest", True)),
    )


def component_status(
    component: ComponentFacts,
    rides: Sequence[RideWear],
    events: Sequence[EventFacts],
    now: datetime,
) -> list[TaskStatus]:
    return [task_status(component, t, rides, events, now) for t in component_tasks(component.kind)]


@dataclass(frozen=True, slots=True)
class GoldDecision:
    was_due: bool
    gold: int


def gold_for_entry(
    status: TaskStatus, result: str, *, start_offset_km: float = 0.0
) -> GoldDecision:
    """Was ein Eintrag zahlt (vor dem Wochen-Deckel).

    - Gold nur, wenn die Aufgabe ab 80 % fällig war (`was_due`) …
    - … UND gegen das Katalog-Intervall genug gefahren wurde (Intervall auf 10 km
      stellen bringt nichts).
    - Teile aus der Erst-Einrichtung mit geschätztem Kilometerstand zahlen erst ab
      dem zweiten Intervall (Offset hochdrehen bringt nichts).
    - Je Intervall höchstens einmal: der Eintrag setzt den Zähler auf null."""
    was_due = status.share >= MAINTENANCE_SOON_SHARE
    if not was_due or status.catalog_share < MAINTENANCE_GOLD_MIN_CATALOG_SHARE:
        return GoldDecision(was_due=was_due, gold=0)
    if status.first_interval and start_offset_km > 0:
        return GoldDecision(was_due=was_due, gold=0)
    gold = MAINTENANCE_GOLD.get(status.task, 0)
    if result == "replaced":
        gold = max(gold, MAINTENANCE_REPLACE_GOLD)
    return GoldDecision(was_due=was_due, gold=gold)


def apply_weekly_cap(gold: int, already_this_week: int, cap: int) -> int:
    """Kürzt auf den Rest des Wochen-Deckels (nie negativ)."""
    return max(0, min(gold, cap - max(already_this_week, 0)))


def needs_quest(status: TaskStatus) -> bool:
    """Wird die Aufgabe zur Quest? Ab „fällig", und nur Aufgaben mit Quest-Flag —
    Kettenpflege bloß nach einer Regenfahrt (sonst nur Balken in der Werkstatt)."""
    if status.state not in (WearState.DUE, WearState.OVERDUE):
        return False
    return status.quest or status.rain_triggered


def quest_sort_key(kind: str, status: TaskStatus) -> tuple:
    """Reihenfolge auf der Quest-Seite: zuerst Sicherheit (Bremsen, Reifen), dann
    nach Anteil über dem Intervall."""
    return (not is_safety(kind), -status.share)


#: Stufen, zu denen eine Handy-Erinnerung kommt: einmal bei „fällig“, einmal
#: bei „überfällig“ — danach nicht mehr (kein Dauer-Nörgeln).
REMINDER_STATES = (WearState.DUE, WearState.OVERDUE)


def reminder_key(
    component_id: int,
    task: str,
    status: TaskStatus,
    *,
    last_event_id: int | None,
    snoozed_until: str | None = None,
) -> str | None:
    """Schlüssel einer Handy-Erinnerung, oder None, wenn keine fällig ist.

    Das Gerät merkt sich, welche Schlüssel es schon gemeldet hat. Der Schlüssel
    bleibt gleich, solange sich am Stand nichts ändert, und wechselt, wenn
    - die Aufgabe von „fällig“ auf „überfällig“ springt (zweite und letzte Mahnung),
    - sie erledigt und später wieder fällig wird (neuer letzter Eintrag),
    - ein „Später erinnern“ abgelaufen ist (genau dann soll erinnert werden)."""
    if not needs_quest(status) or status.state not in REMINDER_STATES:
        return None
    key = f"{component_id}:{task}:{last_event_id or 0}:{status.state.value}"
    if snoozed_until:
        key += f":s{snoozed_until}"
    return key
