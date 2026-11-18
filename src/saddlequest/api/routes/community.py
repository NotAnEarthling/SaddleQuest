"""Community: Freunde, Statistik-Sichtbarkeit, geplante Ausfahrten (§20)."""

from __future__ import annotations


from fastapi import (
    APIRouter,
    Depends,
)
from sqlalchemy.orm import Session

from ...db.models import (
    User,
)
from ...db.session import get_session
from .. import services
from ..schemas import (
    FriendCodeOut,
    FriendItemOut,
    FriendRequestIn,
    FriendRequestItemOut,
    FriendsOverviewOut,
    FriendStatsOut,
    MyPlannedRidesOut,
    PlannedRideCreateIn,
    PlannedRideOut,
    SendFriendRequestOut,
    StatsVisibilityIn,
    StatsVisibilityOut,
)

from .common import (
    _api_error,
    get_current_user,
)

router = APIRouter()


def _friends_overview(session: Session, user: User) -> FriendsOverviewOut:
    """Bestätigte Freunde + offene Anfragen (beide Richtungen) in einer Sicht."""
    friends = [
        FriendItemOut(friendship_id=fr.id, id=other.id, name=other.name)
        for fr, other in services.list_friends(session, user)
    ]
    incoming_pairs, outgoing_pairs = services.pending_requests(session, user)
    incoming = [
        FriendRequestItemOut(
            friendship_id=fr.id, id=other.id, name=other.name, created_at=fr.created_at
        )
        for fr, other in incoming_pairs
    ]
    outgoing = [
        FriendRequestItemOut(
            friendship_id=fr.id, id=other.id, name=other.name, created_at=fr.created_at
        )
        for fr, other in outgoing_pairs
    ]
    return FriendsOverviewOut(friends=friends, incoming=incoming, outgoing=outgoing)


@router.get("/me/friend-code", response_model=FriendCodeOut)
def get_friend_code(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> FriendCodeOut:
    """Der eigene teilbare Freundes-Code (§20) — beim ersten Abruf lazy erzeugt."""
    return FriendCodeOut(code=services.ensure_friend_code(session, user))


@router.get("/me/friends", response_model=FriendsOverviewOut)
def get_friends(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> FriendsOverviewOut:
    """Die Freundes-Seite in einem Abruf (§20): Freunde + offene Anfragen."""
    return _friends_overview(session, user)


@router.post("/me/friends/requests", response_model=SendFriendRequestOut)
def send_friend_request(
    payload: FriendRequestIn,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> SendFriendRequestOut:
    """Eine Freundschaftsanfrage per Code stellen (§20).

    Freundliche Fehler statt Verräter: ungültiger Code → 422, unbekannter Code →
    404, eigener Code → 400, schon befreundet / Anfrage läuft → 409. Hatte der
    andere MIR schon geschrieben, wird sofort bestätigt (status="accepted")."""
    try:
        status, friendship = services.send_friend_request(session, user, payload.code)
    except services.FriendCodeInvalidError as err:
        raise _api_error(422, "friend_code_invalid", str(err)) from err
    except services.FriendCodeUnknownError as err:
        raise _api_error(404, "friend_code_unknown", str(err)) from err
    except services.FriendSelfError as err:
        raise _api_error(400, "friend_self", str(err)) from err
    except services.AlreadyFriendsError as err:
        raise _api_error(409, "already_friends", str(err)) from err
    except services.FriendRequestExistsError as err:
        raise _api_error(409, "friend_request_exists", str(err)) from err
    # Der Name des anderen Fahrers für die Rückmeldung — je nach Richtung.
    other = friendship.requester if friendship.requester_id != user.id else friendship.addressee
    return SendFriendRequestOut(status=status, name=other.name)


@router.post("/me/friends/requests/{friendship_id}/accept", response_model=FriendsOverviewOut)
def accept_friend_request(
    friendship_id: int,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> FriendsOverviewOut:
    """Eine eingehende Anfrage bestätigen (§20). Gibt die Seite frisch zurück."""
    try:
        services.accept_friend_request(session, user, friendship_id)
    except services.FriendRequestNotFoundError as err:
        raise _api_error(404, "friend_request_not_found", str(err), id=friendship_id) from err
    return _friends_overview(session, user)


@router.delete("/me/friends/{friendship_id}", response_model=FriendsOverviewOut)
def remove_friendship(
    friendship_id: int,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> FriendsOverviewOut:
    """Eine Beziehung entfernen (§20): Anfrage ablehnen, eigene zurückziehen oder
    Freundschaft beenden — je nachdem, in welchem Zustand die Zeile ist. Gibt die
    Seite frisch zurück."""
    try:
        services.remove_friendship(session, user, friendship_id)
    except services.FriendRequestNotFoundError as err:
        raise _api_error(404, "friend_request_not_found", str(err), id=friendship_id) from err
    return _friends_overview(session, user)


# --- Community Schritt 2: Statistik-Sichtbarkeit + Freund-Statistiken (§20) ---
# Jeder steuert selbst, was bestätigte Freunde von ihm sehen (pro Kategorie).
# Sichtbar wird immer nur, was der ANDERE freigegeben hat — nie, was der
# Betrachter sehen will.


@router.get("/me/stats-visibility", response_model=StatsVisibilityOut)
def get_stats_visibility(
    user: User = Depends(get_current_user),
) -> StatsVisibilityOut:
    """Was sehen meine Freunde? — die eigene Sichtbarkeit, vollständig aufgelöst (§20)."""
    return StatsVisibilityOut(visibility=services.get_stats_visibility(user))


@router.put("/me/stats-visibility", response_model=StatsVisibilityOut)
def set_stats_visibility(
    payload: StatsVisibilityIn,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> StatsVisibilityOut:
    """Sichtbarkeit (teil-)ändern (§20). Nur bekannte Kategorien wirken."""
    return StatsVisibilityOut(
        visibility=services.set_stats_visibility(session, user, payload.visibility)
    )


@router.get("/me/friends/{user_id}/stats", response_model=FriendStatsOut)
def get_friend_stats(
    user_id: int,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> FriendStatsOut:
    """Die Statistik eines Freundes (§20) — nur die Kategorien, die ER freigegeben
    hat. Kein Freund / unbekannt → 404 (verrät nichts, §15)."""
    try:
        data = services.friend_stats(session, user, user_id)
    except services.FriendStatsForbiddenError as err:
        raise _api_error(404, "friend_stats_forbidden", str(err), id=user_id) from err
    return FriendStatsOut(**data)


# --- Community Schritt 3: geplante gemeinsame Ausfahrten (§20) ----------------
# Treffpunkt + Termin + Zusagen. Öffentlich = über die grobe Region auffindbar,
# privat = nur eingeladene Freunde. Die Sichtbarkeits-/Zustandslogik liegt in
# services; hier nur HTTP + das Übersetzen der Domänen-Fehler in Statuscodes.


@router.post("/me/planned-rides", response_model=PlannedRideOut, status_code=201)
def create_planned_ride(
    payload: PlannedRideCreateIn,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    """Eine geplante Ausfahrt anlegen (§20). Eingeladen werden nur bestätigte
    Freunde (Fremde werden verworfen)."""
    try:
        ride = services.create_planned_ride(
            session,
            user,
            title=payload.title,
            note=payload.note,
            meetup_lat=payload.meetup_lat,
            meetup_lon=payload.meetup_lon,
            meetup_name=payload.meetup_name,
            start_time=payload.start_time,
            visibility=payload.visibility,
            distance_km=payload.distance_km,
            invite_user_ids=payload.invite_user_ids,
        )
    except services.RideValidationError as err:
        raise _api_error(422, "detail", str(err)) from err
    return services.ride_view(session, user, ride)


@router.get("/me/planned-rides", response_model=MyPlannedRidesOut)
def list_my_planned_rides(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    """Meine Ausfahrten (§20): organisiert, zugesagt, eingeladen — nur kommende."""
    return services.my_planned_rides(session, user)


@router.get("/me/planned-rides/discover", response_model=list[PlannedRideOut])
def discover_planned_rides(
    lat: float,
    lon: float,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> list[dict]:
    """Öffentliche Ausfahrten in der Region um (lat, lon) (§20) — grob, nie über
    die exakte Position. Ausfahrten, an denen ich schon beteiligt bin, fallen raus."""
    return services.discover_planned_rides(session, user, lat, lon)


@router.get("/me/planned-rides/{ride_id}", response_model=PlannedRideOut)
def get_planned_ride(
    ride_id: int,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    """Eine Ausfahrt im Detail (§20) — 404, wenn nicht sichtbar (verrät nichts)."""
    try:
        ride = services.get_viewable_ride(session, user, ride_id)
    except services.PlannedRideNotFoundError as err:
        raise _api_error(404, "planned_ride_not_found", str(err), id=ride_id) from err
    return services.ride_view(session, user, ride)


@router.post("/me/planned-rides/{ride_id}/join", response_model=PlannedRideOut)
def join_planned_ride(
    ride_id: int,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    """Einer Ausfahrt zusagen (§20). Privat nur, wenn eingeladen (sonst 404)."""
    try:
        ride = services.join_planned_ride(session, user, ride_id)
    except services.PlannedRideNotFoundError as err:
        raise _api_error(404, "planned_ride_not_found", str(err), id=ride_id) from err
    except services.PlannedRideForbiddenError as err:
        raise _api_error(409, "detail", str(err)) from err
    return services.ride_view(session, user, ride)


@router.post("/me/planned-rides/{ride_id}/leave", status_code=204)
def leave_planned_ride(
    ride_id: int,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> None:
    """Aus einer Ausfahrt austreten / Einladung ablehnen (§20). Der Organisator
    kann nicht austreten (409) — er löscht die Ausfahrt."""
    try:
        services.leave_planned_ride(session, user, ride_id)
    except services.PlannedRideNotFoundError as err:
        raise _api_error(404, "planned_ride_not_found", str(err), id=ride_id) from err
    except services.PlannedRideForbiddenError as err:
        raise _api_error(409, "detail", str(err)) from err


@router.delete("/me/planned-rides/{ride_id}", status_code=204)
def delete_planned_ride(
    ride_id: int,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> None:
    """Eine Ausfahrt absagen/löschen (§20) — nur der Organisator (sonst 404)."""
    try:
        services.delete_planned_ride(session, user, ride_id)
    except services.PlannedRideNotFoundError as err:
        raise _api_error(404, "planned_ride_not_found", str(err), id=ride_id) from err


# --- Achievements / Abzeichen (§11) -----------------------------------------
