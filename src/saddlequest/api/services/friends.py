"""Community: Freundes-Code, Freundschaften, Statistik-Sichtbarkeit (§20).

Teil der Service-Schicht (api/services/, s. dortiges __init__.py)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from ...core.social import (
    generate_friend_code,
    normalize_friend_code,
    resolve_stats_visibility,
    sanitize_stats_visibility_update,
)
from ...db.models import Friendship as FriendshipRow
from ...db.models import PoiDiscovery as PoiDiscoveryRow
from ...db.models import Ride as RideRow
from ...db.models import User as UserRow

from .achievements import (
    user_achievements,
)
from .progress import (
    user_status,
)
from .rides import (
    counted_distance_m,
    _naive_utc,
)




class FriendCodeInvalidError(Exception):
    """Die Eingabe ist kein Freundes-Code (Format/Alphabet). API -> 422."""


class FriendCodeUnknownError(Exception):
    """Kein Nutzer trägt diesen Code (nie vergeben oder inzwischen rotiert). -> 404."""


class FriendSelfError(Exception):
    """Man kann sich nicht mit dem eigenen Code selbst adden. API -> 400."""


class AlreadyFriendsError(Exception):
    """Die beiden sind bereits befreundet. API -> 409."""


class FriendRequestExistsError(Exception):
    """Es läuft schon eine offene Anfrage in dieselbe Richtung. API -> 409."""


class FriendRequestNotFoundError(Exception):
    """Anfrage/Freundschaft gibt es nicht oder betrifft diesen Nutzer nicht. -> 404."""


def _assign_new_friend_code(session: Session, user: UserRow) -> str:
    """Würfelt einen eindeutigen Code und schreibt ihn dem Nutzer zu (committet).

    Der UNIQUE-Index auf `friend_code` schließt Kollisionen aus; bei einer (extrem
    unwahrscheinlichen) Doppelung wird einfach neu gewürfelt. Nur für die
    Erstvergabe (§20) — der Code ist danach FIX (Entscheidung 23.09.2026, keine
    Rotation mehr).
    """
    for _ in range(10):
        code = generate_friend_code()
        clash = session.scalar(select(UserRow.id).where(UserRow.friend_code == code))
        if clash is None:
            user.friend_code = code
            session.commit()
            return code
    # 31^8 Möglichkeiten gegen eine Handvoll Nutzer — hierher kommt man realistisch nie.
    raise RuntimeError("Konnte keinen eindeutigen Freundes-Code erzeugen.")


def ensure_friend_code(session: Session, user: UserRow) -> str:
    """Der Freundes-Code des Nutzers — beim ersten Abruf lazy erzeugt (§20)."""
    if user.friend_code:
        return user.friend_code
    return _assign_new_friend_code(session, user)


def _friendship_between(session: Session, a_id: int, b_id: int) -> FriendshipRow | None:
    """Die (höchstens eine) Beziehungszeile zwischen zwei Nutzern, egal welche
    Richtung — eine Freundschaft ist ungerichtet, nur die Anfrage hatte eine
    Richtung."""
    return session.scalar(
        select(FriendshipRow).where(
            or_(
                and_(
                    FriendshipRow.requester_id == a_id,
                    FriendshipRow.addressee_id == b_id,
                ),
                and_(
                    FriendshipRow.requester_id == b_id,
                    FriendshipRow.addressee_id == a_id,
                ),
            )
        )
    )


def send_friend_request(
    session: Session, user: UserRow, raw_code: str
) -> tuple[str, FriendshipRow]:
    """Eine Freundschaftsanfrage per Freundes-Code stellen (§20).

    Deutet den Code, findet den Zielnutzer und legt eine offene Anfrage an.
    Zwei freundliche Sonderfälle: Hat der andere MIR schon eine Anfrage
    geschickt, wird sie hier direkt bestätigt (kein Ping-Pong); sind wir schon
    befreundet oder läuft meine Anfrage bereits, sagt das der jeweilige Fehler.

    Rückgabe: ``("accepted", …)`` wenn eine Gegenanfrage sofort bestätigt wurde,
    sonst ``("requested", …)`` für die frisch gestellte Anfrage.
    """
    code = normalize_friend_code(raw_code)
    if code is None:
        raise FriendCodeInvalidError("Das ist kein gültiger Freundes-Code.")
    target = session.scalar(select(UserRow).where(UserRow.friend_code == code))
    if target is None:
        raise FriendCodeUnknownError("Zu diesem Code gibt es niemanden.")
    if target.id == user.id:
        raise FriendSelfError("Mit dem eigenen Code kann man sich nicht selbst hinzufügen.")

    existing = _friendship_between(session, user.id, target.id)
    if existing is not None:
        if existing.status == "accepted":
            raise AlreadyFriendsError("Ihr seid bereits befreundet.")
        # Offen: entweder hat der andere MIR schon geschrieben (dann bestätige ich
        # jetzt), oder meine eigene Anfrage läuft schon.
        if existing.addressee_id == user.id:
            existing.status = "accepted"
            existing.responded_at = _naive_utc(datetime.now(timezone.utc))
            session.commit()
            return ("accepted", existing)
        raise FriendRequestExistsError("Deine Anfrage läuft bereits.")

    friendship = FriendshipRow(
        requester_id=user.id,
        addressee_id=target.id,
        status="pending",
        created_at=_naive_utc(datetime.now(timezone.utc)),
    )
    session.add(friendship)
    session.commit()
    session.refresh(friendship)
    return ("requested", friendship)


def accept_friend_request(
    session: Session, user: UserRow, friendship_id: int
) -> FriendshipRow:
    """Eine EINGEHENDE offene Anfrage bestätigen (§20).

    Nur der Empfänger (addressee) einer noch offenen Anfrage kann sie annehmen;
    alles andere ist aus seiner Sicht „nicht gefunden" (verrät keine fremden
    Anfragen, §15)."""
    friendship = session.get(FriendshipRow, friendship_id)
    if (
        friendship is None
        or friendship.addressee_id != user.id
        or friendship.status != "pending"
    ):
        raise FriendRequestNotFoundError("Anfrage nicht gefunden.")
    friendship.status = "accepted"
    friendship.responded_at = _naive_utc(datetime.now(timezone.utc))
    session.commit()
    return friendship


def remove_friendship(session: Session, user: UserRow, friendship_id: int) -> None:
    """Eine Beziehung entfernen (§20) — deckt drei Fälle mit einer Geste ab:
    eingehende Anfrage ablehnen, eigene Anfrage zurückziehen, Freundschaft
    beenden. Erlaubt nur, wenn der Nutzer selbst beteiligt ist."""
    friendship = session.get(FriendshipRow, friendship_id)
    if friendship is None or user.id not in (
        friendship.requester_id,
        friendship.addressee_id,
    ):
        raise FriendRequestNotFoundError("Beziehung nicht gefunden.")
    session.delete(friendship)
    session.commit()


def list_friends(
    session: Session, user: UserRow
) -> list[tuple[FriendshipRow, UserRow]]:
    """Alle bestätigten Freunde als (Beziehung, der-andere-Nutzer), nach Name
    sortiert. Die Beziehungs-ID braucht die UI zum Entfernen."""
    rows = (
        session.execute(
            select(FriendshipRow).where(
                FriendshipRow.status == "accepted",
                or_(
                    FriendshipRow.requester_id == user.id,
                    FriendshipRow.addressee_id == user.id,
                ),
            )
        )
        .scalars()
        .all()
    )
    pairs = [
        (fr, fr.addressee if fr.requester_id == user.id else fr.requester)
        for fr in rows
    ]
    return sorted(pairs, key=lambda p: (p[1].name or "").lower())


def pending_requests(
    session: Session, user: UserRow
) -> tuple[list[tuple[FriendshipRow, UserRow]], list[tuple[FriendshipRow, UserRow]]]:
    """Offene Anfragen des Nutzers als (eingehend, ausgehend). Eingehend =
    andere warten auf meine Bestätigung; ausgehend = ich warte auf ihre."""
    rows = (
        session.execute(
            select(FriendshipRow).where(
                FriendshipRow.status == "pending",
                or_(
                    FriendshipRow.requester_id == user.id,
                    FriendshipRow.addressee_id == user.id,
                ),
            )
        )
        .scalars()
        .all()
    )
    incoming = [(fr, fr.requester) for fr in rows if fr.addressee_id == user.id]
    outgoing = [(fr, fr.addressee) for fr in rows if fr.requester_id == user.id]
    incoming.sort(key=lambda p: p[0].created_at, reverse=True)
    outgoing.sort(key=lambda p: p[0].created_at, reverse=True)
    return incoming, outgoing


# --- Community Schritt 2: Statistik-Sichtbarkeit + Freund-Statistiken (§20) ----
# Was ein Fahrer seinen bestätigten Freunden zeigt, steuert er selbst — pro
# Kategorie. Sichtbar wird immer nur, was der ANDERE freigegeben hat (nie, was
# der Betrachter sehen will). Die Politik (Kategorien/Default) liegt im Kern; die
# Zahlen kommen aus denselben Rechnungen wie der eigene Spiegel (kein zweiter
# Wahrheitsspeicher, §3).


class FriendStatsForbiddenError(Exception):
    """Statistik eines Nicht-Freundes (oder unbekannten Nutzers) angefragt. -> 404.

    Bewusst „nicht gefunden" statt „verboten": verrät nicht, ob es den Nutzer
    gibt oder ob eine (unbestätigte) Beziehung besteht (§15)."""


def get_stats_visibility(user: UserRow) -> dict[str, bool]:
    """Die eigene Sichtbarkeits-Einstellung, vollständig aufgelöst (§20)."""
    return resolve_stats_visibility(user.stats_visibility)


def set_stats_visibility(
    session: Session, user: UserRow, updates: dict | None
) -> dict[str, bool]:
    """Sichtbarkeit (teil-)aktualisieren und den vollen, aufgelösten Stand geben.

    Nur bekannte Kategorien wirken; gespeichert wird die zusammengeführte Karte,
    damit spätere Default-Änderungen bewusste Entscheidungen nicht überschreiben."""
    clean = sanitize_stats_visibility_update(updates)
    merged = {**(user.stats_visibility or {}), **clean}
    user.stats_visibility = merged
    session.commit()
    return resolve_stats_visibility(merged)


def _are_friends(session: Session, a_id: int, b_id: int) -> bool:
    """Sind die beiden BESTÄTIGT befreundet (§20)?"""
    fr = _friendship_between(session, a_id, b_id)
    return fr is not None and fr.status == "accepted"


def _weekly_activity(rides: Sequence[RideRow], today: date) -> dict:
    """Aktivität der letzten 7 Tage (inkl. heute) + aktuelle Fahr-Serie (§20).

    Fenster = [today-6 … today]. Die Serie zählt aufeinanderfolgende Kalendertage
    mit mindestens einer Fahrt, endend am jüngsten Fahrtag (0, wenn die letzte
    Fahrt länger als „gestern" her ist — sie ist dann nicht mehr aktuell)."""
    window_start = today - timedelta(days=6)
    dist_m = 0.0
    ascent = 0.0
    count = 0
    ride_days: set[date] = set()
    for r in rides:
        day = r.start_time.date()
        ride_days.add(day)
        if window_start <= day <= today:
            dist_m += counted_distance_m(r)
            ascent += r.ascent_m or 0.0
            count += 1
    # Serie: nur „lebendig", wenn der jüngste Fahrtag heute oder gestern war.
    streak = 0
    if ride_days:
        newest = max(ride_days)
        if (today - newest).days <= 1:
            cursor = newest
            while cursor in ride_days:
                streak += 1
                cursor = cursor - timedelta(days=1)
    return {
        "week_distance_km": round(dist_m / 1000.0, 1),
        "week_ascent_m": round(ascent),
        "week_ride_count": count,
        "streak_days": streak,
    }


def friend_stats(session: Session, viewer: UserRow, target_id: int) -> dict:
    """Die Statistik EINES Freundes — nur die Kategorien, die er freigegeben hat (§20).

    Zwei Riegel: (1) es muss eine BESTÄTIGTE Freundschaft bestehen, sonst
    „nicht gefunden"; (2) es kommen ausschließlich die Kategorien zurück, die der
    ANDERE sichtbar geschaltet hat (seine Einstellung, nicht die des Betrachters).
    Nicht freigegebene Kategorien sind schlicht ``None`` — die UI zeigt sie gar
    nicht. Die Zahlen stammen aus denselben Rechnungen wie der eigene Spiegel."""
    target = session.get(UserRow, target_id)
    if target is None or not _are_friends(session, viewer.id, target.id):
        raise FriendStatsForbiddenError("Statistik nicht verfügbar.")

    vis = resolve_stats_visibility(target.stats_visibility)
    rides = list(target.rides)
    today = date.today()
    result: dict = {
        "id": target.id,
        "name": target.name,
        "profile": None,
        "activity": None,
        "exploration": None,
        "badges": None,
        "capacity": None,
    }

    # Status einmal rechnen (deckt Profil + Kapazität ab) — nur wenn gebraucht.
    status = user_status(target, today) if (vis["profile"] or vis["capacity"]) else None

    if vis["profile"] and status is not None:
        result["profile"] = {
            "level": status["level"],
            "form_stufe": status["form_stufe"],
            "form_division": status["form_division"],
            "focus": status["focus"],
            "is_ebike": status["is_ebike"],
        }
    if vis["activity"]:
        result["activity"] = _weekly_activity(rides, today)
    if vis["exploration"]:
        poi_count = session.scalar(
            select(func.count())
            .select_from(PoiDiscoveryRow)
            .where(PoiDiscoveryRow.user_id == target.id)
        )
        result["exploration"] = {
            "explored_area_count": len(target.explored_areas or []),
            "discovered_poi_count": int(poi_count or 0),
        }
    if vis["badges"]:
        # Die VOLLE Abzeichen-Liste (wie /me/achievements), damit die Profilseite
        # sie 1:1 wie beim eigenen Spiegel rendern kann — alle Abzeichen, mit Stufe
        # und Fortschritt, nicht nur eine Kurzfassung.
        result["badges"] = user_achievements(session, target)
    if vis["capacity"] and status is not None:
        result["capacity"] = {
            "ftp_w": status["ftp_w"],
            "wkg_age_graded": status["wkg_age_graded"],
        }
    return result


# --- Community Schritt 3: geplante gemeinsame Ausfahrten (§20) -----------------
# Treffpunkt + Termin + Zusagen. Zwei Sichtbarkeiten (§3, Privacy): „public" ist
# über die grobe REGION auffindbar, in der ein Sucher gerade ist (nie über die
# exakte Position); „private" ist nur für eingeladene Freunde sichtbar. Einladen
# kann man ausschließlich BESTÄTIGTE Freunde (kein Zuspammen Fremder).
