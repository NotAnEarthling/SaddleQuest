"""Community: geplante Ausfahrten (§20).

Teil der Service-Schicht (api/services/, s. dortiges __init__.py)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ...core.social import (
    region_of,
)
from ...db.models import PlannedRide as PlannedRideRow
from ...db.models import RideParticipant as RideParticipantRow
from ...db.models import User as UserRow

from .friends import (
    _are_friends,
)
from .rides import (
    _naive_utc,
)




#: Wie lange eine Ausfahrt nach Startbeginn noch „aktuell" bleibt (in Listen und
#: Discovery sichtbar) — eine gerade laufende Tour soll nicht sofort verschwinden.
_RIDE_STALE_AFTER = timedelta(hours=6)


_RIDE_VISIBILITIES = frozenset({"public", "private"})


class PlannedRideNotFoundError(Exception):
    """Ausfahrt gibt es nicht oder der Nutzer darf sie nicht sehen. API -> 404.

    Bewusst „nicht gefunden" auch bei fehlender Berechtigung: eine private
    Ausfahrt soll für Nicht-Eingeladene gar nicht erst als vorhanden erkennbar
    sein (§15, dieselbe Nicht-Verräter-Haltung wie bei /door)."""


class PlannedRideForbiddenError(Exception):
    """Aktion im falschen Zustand (z. B. Organisator will austreten). API -> 409."""


class RideValidationError(Exception):
    """Ungültige Eingabe (Sichtbarkeit, Termin in der Vergangenheit). API -> 422."""


def _ride_cutoff(now: datetime) -> datetime:
    return now - _RIDE_STALE_AFTER


def _participant(
    session: Session, ride_id: int, user_id: int
) -> RideParticipantRow | None:
    return session.scalar(
        select(RideParticipantRow).where(
            RideParticipantRow.planned_ride_id == ride_id,
            RideParticipantRow.user_id == user_id,
        )
    )


def _can_view_ride(session: Session, viewer: UserRow, ride: PlannedRideRow) -> bool:
    """Darf der Nutzer diese Ausfahrt sehen? Öffentliche ja; private nur der
    Organisator und eingeladene/zugesagte Teilnehmer (§20)."""
    if ride.visibility == "public" or ride.organizer_id == viewer.id:
        return True
    return _participant(session, ride.id, viewer.id) is not None


def create_planned_ride(
    session: Session,
    user: UserRow,
    *,
    title: str,
    note: str | None,
    meetup_lat: float,
    meetup_lon: float,
    meetup_name: str,
    start_time: datetime,
    visibility: str,
    distance_km: float | None,
    invite_user_ids: Sequence[int] | None,
    now: datetime | None = None,
) -> PlannedRideRow:
    """Eine geplante Ausfahrt anlegen (§20). Der Treffpunkt bestimmt die grobe
    Regions-Kachel (Discovery-Schlüssel). Eingeladen werden nur BESTÄTIGTE
    Freunde — Fremde werden still übersprungen (Privacy, kein Zuspammen)."""
    if visibility not in _RIDE_VISIBILITIES:
        raise RideValidationError("Ungültige Sichtbarkeit (public/private).")
    now = now or _naive_utc(datetime.now(timezone.utc))
    start = _naive_utc(start_time)
    if start <= now:
        raise RideValidationError("Der Termin muss in der Zukunft liegen.")

    rx, ry = region_of(meetup_lat, meetup_lon)
    ride = PlannedRideRow(
        organizer_id=user.id,
        title=title.strip(),
        note=(note.strip() or None) if note else None,
        meetup_lat=meetup_lat,
        meetup_lon=meetup_lon,
        meetup_name=meetup_name.strip(),
        region_x=rx,
        region_y=ry,
        start_time=start,
        visibility=visibility,
        distance_km=distance_km,
        created_at=now,
    )
    session.add(ride)
    session.flush()  # ride.id für die Einladungs-Zeilen

    for uid in dict.fromkeys(invite_user_ids or []):  # entdoppelt, Reihenfolge egal
        if uid == user.id or not _are_friends(session, user.id, uid):
            continue  # nur bestätigte Freunde, nie sich selbst
        session.add(
            RideParticipantRow(
                planned_ride_id=ride.id, user_id=uid, status="invited", created_at=now
            )
        )
    session.commit()
    session.refresh(ride)
    return ride


def get_viewable_ride(
    session: Session, viewer: UserRow, ride_id: int
) -> PlannedRideRow:
    """Eine Ausfahrt, die der Nutzer sehen darf — sonst „nicht gefunden" (§20)."""
    ride = session.get(PlannedRideRow, ride_id)
    if ride is None or not _can_view_ride(session, viewer, ride):
        raise PlannedRideNotFoundError("Ausfahrt nicht gefunden.")
    return ride


def join_planned_ride(
    session: Session, viewer: UserRow, ride_id: int
) -> PlannedRideRow:
    """Einer Ausfahrt zusagen (§20). Öffentlich: direkt; privat: nur, wenn man
    eingeladen ist (sonst ist sie ohnehin unsichtbar → 404)."""
    ride = get_viewable_ride(session, viewer, ride_id)
    if ride.organizer_id == viewer.id:
        raise PlannedRideForbiddenError("Als Organisator bist du ohnehin dabei.")
    part = _participant(session, ride.id, viewer.id)
    if part is not None and part.status == "joined":
        raise PlannedRideForbiddenError("Du bist bereits zugesagt.")
    if part is not None:  # war "invited" → jetzt Zusage
        part.status = "joined"
    else:  # öffentliche Ausfahrt, erste Zusage
        session.add(
            RideParticipantRow(
                planned_ride_id=ride.id,
                user_id=viewer.id,
                status="joined",
                created_at=_naive_utc(datetime.now(timezone.utc)),
            )
        )
    session.commit()
    return ride


def leave_planned_ride(session: Session, viewer: UserRow, ride_id: int) -> None:
    """Aus einer Ausfahrt austreten oder eine Einladung ablehnen (§20). Der
    Organisator kann nicht austreten — er löscht die Ausfahrt (409)."""
    ride = session.get(PlannedRideRow, ride_id)
    if ride is None:
        raise PlannedRideNotFoundError("Ausfahrt nicht gefunden.")
    if ride.organizer_id == viewer.id:
        raise PlannedRideForbiddenError("Der Organisator kann nicht austreten — lösche die Ausfahrt.")
    part = _participant(session, ride.id, viewer.id)
    if part is None:
        raise PlannedRideNotFoundError("Du nimmst an dieser Ausfahrt nicht teil.")
    session.delete(part)
    session.commit()


def delete_planned_ride(session: Session, viewer: UserRow, ride_id: int) -> None:
    """Eine Ausfahrt absagen/löschen (§20) — nur der Organisator. Sonst 404
    (verrät nicht, ob es sie gibt)."""
    ride = session.get(PlannedRideRow, ride_id)
    if ride is None or ride.organizer_id != viewer.id:
        raise PlannedRideNotFoundError("Ausfahrt nicht gefunden.")
    session.delete(ride)
    session.commit()


def _ride_role(session: Session, viewer: UserRow, ride: PlannedRideRow) -> str:
    """Die Rolle des Betrachters: organizer | joined | invited | none."""
    if ride.organizer_id == viewer.id:
        return "organizer"
    part = _participant(session, ride.id, viewer.id)
    return part.status if part is not None else "none"


def ride_view(session: Session, viewer: UserRow, ride: PlannedRideRow) -> dict:
    """Anzeige-Sicht einer Ausfahrt: Eckdaten + Teilnehmer (Organisator + Zusagen)
    + die Rolle des Betrachters (steuert die Buttons in der UI)."""
    attendees = [{"id": ride.organizer.id, "name": ride.organizer.name}]
    attendees += [
        {"id": p.user.id, "name": p.user.name}
        for p in ride.participants
        if p.status == "joined"
    ]
    invited_count = sum(1 for p in ride.participants if p.status == "invited")
    return {
        "id": ride.id,
        "title": ride.title,
        "note": ride.note,
        "meetup_lat": ride.meetup_lat,
        "meetup_lon": ride.meetup_lon,
        "meetup_name": ride.meetup_name,
        "start_time": ride.start_time,
        "visibility": ride.visibility,
        "distance_km": ride.distance_km,
        "organizer": {"id": ride.organizer.id, "name": ride.organizer.name},
        "attendees": attendees,
        "attendee_count": len(attendees),
        "invited_count": invited_count,
        "my_role": _ride_role(session, viewer, ride),
    }


def my_planned_rides(
    session: Session, viewer: UserRow, now: datetime | None = None
) -> dict:
    """Alle Ausfahrten, an denen ich beteiligt bin (§20): organisiert, zugesagt,
    eingeladen — jeweils nur kommende (bis 6 h nach Start). Nach Startzeit sortiert."""
    now = now or _naive_utc(datetime.now(timezone.utc))
    cutoff = _ride_cutoff(now)

    organizing_rows = (
        session.execute(
            select(PlannedRideRow)
            .where(
                PlannedRideRow.organizer_id == viewer.id,
                PlannedRideRow.start_time >= cutoff,
            )
            .order_by(PlannedRideRow.start_time)
        )
        .scalars()
        .all()
    )
    part_rows = (
        session.execute(
            select(RideParticipantRow, PlannedRideRow)
            .join(PlannedRideRow, RideParticipantRow.planned_ride_id == PlannedRideRow.id)
            .where(
                RideParticipantRow.user_id == viewer.id,
                PlannedRideRow.start_time >= cutoff,
            )
            .order_by(PlannedRideRow.start_time)
        )
        .all()
    )
    joined = [r for part, r in part_rows if part.status == "joined"]
    invited = [r for part, r in part_rows if part.status == "invited"]
    return {
        "organizing": [ride_view(session, viewer, r) for r in organizing_rows],
        "joined": [ride_view(session, viewer, r) for r in joined],
        "invited": [ride_view(session, viewer, r) for r in invited],
    }


def discover_planned_rides(
    session: Session,
    viewer: UserRow,
    lat: float,
    lon: float,
    now: datetime | None = None,
) -> list[dict]:
    """Öffentliche Ausfahrten in der REGION um (lat, lon) (§20). Grob (3×3
    Regions-Kacheln), nie über die exakte Position. Ausfahrten, an denen ich schon
    beteiligt bin, fallen raus (die stehen in „meine")."""
    now = now or _naive_utc(datetime.now(timezone.utc))
    cutoff = _ride_cutoff(now)
    rx, ry = region_of(lat, lon)

    # Die 3×3-Umgebung ist ein zusammenhängendes Rechteck → einfache BETWEEN-Filter
    # decken sie exakt ab (kein Nachfiltern nötig).
    rows = (
        session.execute(
            select(PlannedRideRow)
            .where(
                PlannedRideRow.visibility == "public",
                PlannedRideRow.start_time >= cutoff,
                PlannedRideRow.region_x >= rx - 1,
                PlannedRideRow.region_x <= rx + 1,
                PlannedRideRow.region_y >= ry - 1,
                PlannedRideRow.region_y <= ry + 1,
                PlannedRideRow.organizer_id != viewer.id,
            )
            .order_by(PlannedRideRow.start_time)
        )
        .scalars()
        .all()
    )
    # Schon-beteiligt (zugesagt/eingeladen) rausfiltern.
    mine = {
        pid
        for (pid,) in session.execute(
            select(RideParticipantRow.planned_ride_id).where(
                RideParticipantRow.user_id == viewer.id
            )
        ).all()
    }
    return [ride_view(session, viewer, r) for r in rows if r.id not in mine]
