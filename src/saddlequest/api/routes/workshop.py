"""Werkstatt (Konzept 06.12.2026): Bauteile je Rad, Serviceheft, Wartungs-Quests.

Die Kilometerstände rechnet der Kern bei jedem Abruf aus den Fahrten neu
(core/maintenance.py); gespeichert wird nur, was der Nutzer einträgt.
"""

from __future__ import annotations

from datetime import timezone

from fastapi import APIRouter, Depends, Header
from sqlalchemy.orm import Session

from ...db.models import User
from ...db.session import get_session
from .. import services
from ..schemas import (
    ChainLubeIn,
    ComponentIn,
    ComponentUpdateIn,
    MaintenanceEventIn,
    WorkshopRemindersIn,
    WorkshopSetupIn,
)
from .common import _api_error, _now_utc, get_current_user

router = APIRouter()


def _not_found(err: Exception, code: str, **params: object):
    return _api_error(404, code, str(err), **params)


@router.get("/me/bikes/{bike_id}/workshop")
def get_workshop(
    bike_id: int,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    """Alle Bauteile eines Rads mit Zustand je Aufgabe (legt beim ersten Öffnen
    die Katalog-Teile an)."""
    try:
        return services.bike_workshop(session, user, bike_id, now=_now_utc())
    except services.BikeNotFoundError as err:
        raise _not_found(err, "bike_not_found", id=bike_id) from err


@router.get("/me/workshop/due")
def get_workshop_due(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    """Alles Fällige über alle Räder: Quests (max. 3), Ampel je Rad, Bestandsaufnahme."""
    return services.due_overview(session, user, now=_now_utc())


@router.get("/me/workshop/reminders")
def get_workshop_reminders(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
    accept_language: str | None = Header(default=None),
) -> dict:
    """Für die Handy-Apps: Fälliges mit stabilem Schlüssel und fertigem Text. Die
    App zeigt daraus eine lokale Mitteilung (kein Push-Dienst) und merkt sich die
    gemeldeten Schlüssel selbst."""
    return services.workshop_reminders(
        session, user, now=_now_utc(), lang=services.reminder_lang(accept_language)
    )


@router.put("/me/workshop/reminders", status_code=204)
def put_workshop_reminders(
    payload: WorkshopRemindersIn,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> None:
    services.set_workshop_reminders(session, user, payload.enabled)


@router.put("/me/bikes/{bike_id}/workshop/chain-lube", status_code=204)
def put_chain_lube(
    bike_id: int,
    payload: ChainLubeIn,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> None:
    """Kette mit Öl, Tropfwachs oder Heißwachs? Verlängert bei Wachs die Intervalle
    von Kette, Kassette und Kettenblättern (core/maintenance.lube_factor)."""
    try:
        services.set_chain_lube(session, user, bike_id, payload.chain_lube)
    except services.BikeNotFoundError as err:
        raise _not_found(err, "bike_not_found", id=bike_id) from err


@router.post("/me/bikes/{bike_id}/workshop/setup", status_code=204)
def post_workshop_setup(
    bike_id: int,
    payload: WorkshopSetupIn,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> None:
    try:
        services.setup_bike(
            session, user, bike_id, [e.model_dump() for e in payload.entries], now=_now_utc()
        )
    except services.BikeNotFoundError as err:
        raise _not_found(err, "bike_not_found", id=bike_id) from err
    except services.ComponentNotFoundError as err:
        raise _not_found(err, "component_not_found") from err
    except services.InvalidTaskError as err:
        raise _api_error(422, "detail", str(err)) from err


@router.post("/me/bikes/{bike_id}/components", status_code=201)
def post_component(
    bike_id: int,
    payload: ComponentIn,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    try:
        comp = services.add_custom_component(
            session,
            user,
            bike_id,
            kind=payload.kind,
            label=payload.label,
            interval_km=payload.interval_km,
            interval_months=payload.interval_months,
            position=payload.position,
            now=_now_utc(),
        )
    except services.BikeNotFoundError as err:
        raise _not_found(err, "bike_not_found", id=bike_id) from err
    except services.InvalidTaskError as err:
        raise _api_error(422, "detail", str(err)) from err
    return {"id": comp.id}


@router.patch("/me/components/{component_id}", status_code=204)
def patch_component(
    component_id: int,
    payload: ComponentUpdateIn,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> None:
    try:
        services.update_component(
            session,
            user,
            component_id,
            label=payload.label,
            interval_overrides=payload.interval_overrides,
            reset_intervals=payload.reset_intervals,
            hidden=payload.hidden,
            start_offset_km=payload.start_offset_km,
            snooze_task=payload.snooze_task,
            now=_now_utc(),
        )
    except services.ComponentNotFoundError as err:
        raise _not_found(err, "component_not_found", id=component_id) from err
    except services.InvalidTaskError as err:
        raise _api_error(422, "detail", str(err)) from err


@router.post("/me/components/{component_id}/events", status_code=201)
def post_event(
    component_id: int,
    payload: MaintenanceEventIn,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    """Wartung eintragen (bei „getauscht" inkl. Teiletausch). Antwort enthält das
    verdiente Gold."""
    done_at = payload.done_at
    if done_at is not None and done_at.tzinfo is not None:
        done_at = done_at.astimezone(timezone.utc).replace(tzinfo=None)
    try:
        return services.log_event(
            session,
            user,
            component_id,
            task=payload.task,
            result=payload.result,
            done_at=done_at,
            note=payload.note,
            new_label=payload.new_label,
            now=_now_utc(),
        )
    except services.ComponentNotFoundError as err:
        raise _not_found(err, "component_not_found", id=component_id) from err
    except services.InvalidTaskError as err:
        raise _api_error(422, "detail", str(err)) from err


@router.delete("/me/maintenance-events/{event_id}", status_code=204)
def delete_event(
    event_id: int,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> None:
    """Eigenen Eintrag binnen 24 h zurücknehmen; Gold wird wieder abgezogen."""
    try:
        services.undo_event(session, user, event_id, now=_now_utc())
    except services.EventNotFoundError as err:
        raise _not_found(err, "event_not_found", id=event_id) from err
    except services.UndoExpiredError as err:
        raise _api_error(409, "undo_expired", str(err)) from err


@router.get("/me/rides/{ride_id}/wear")
def get_ride_wear(
    ride_id: int,
    user: User = Depends(get_current_user),
) -> dict | None:
    """Verschleiß dieser Fahrt (Zeile in der Fahrt-Auswertung). null ohne Werkstatt."""
    return services.ride_wear(user, ride_id, now=_now_utc())
