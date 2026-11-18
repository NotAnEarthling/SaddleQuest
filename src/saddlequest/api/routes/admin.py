"""Interne Verwaltung unter `/door` (nur Admins, require_admin)."""

from __future__ import annotations


from fastapi import (
    APIRouter,
    Depends,
    Request,
)
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ...db.models import (
    AuthSession,
    Ride,
    User,
)
from ...db.purge import delete_photo_files, purge_user
from ...db.session import get_session
from ..schemas import (
    AdminUserOut,
    GoldGrantIn,
    TempPasswordOut,
)
from ..security import (
    generate_temp_password,
    hash_password,
)

from .common import (
    _api_error,
    require_admin,
)

router = APIRouter()


@router.get("/door/users", response_model=list[AdminUserOut])
def admin_list_users(
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
) -> list[AdminUserOut]:
    """Alle Nutzer mit Fahrten-Anzahl — sparsam (kein Hash, keine Geheimnisse)."""
    rows = session.execute(
        select(User, func.count(Ride.id))
        .outerjoin(Ride, Ride.user_id == User.id)
        .group_by(User.id)
        .order_by(User.id)
    ).all()
    return [
        AdminUserOut(
            id=u.id,
            name=u.name,
            email=u.email,
            username=u.username,
            created_at=u.created_at,
            ride_count=ride_count,
            is_admin=u.is_admin,
            gold=u.gold,
        )
        for u, ride_count in rows
    ]


@router.post("/door/users/{user_id}/reset-password", response_model=TempPasswordOut)
def admin_reset_password(
    user_id: int,
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
) -> TempPasswordOut:
    """Setzt ein Einweg-Passwort und meldet den Nutzer überall ab.

    Der Klartext wird EINMALIG zurückgegeben (gespeichert wird nur der Hash). Alle
    Sitzungen des Nutzers werden verworfen — ein evtl. mitlesender Angreifer fliegt
    dadurch sofort raus, und der Nutzer meldet sich mit dem neuen Passwort neu an
    (und ändert es dann selbst über die normale Passwort-Änderung)."""
    target = session.get(User, user_id)
    if target is None:
        raise _api_error(404, "user_not_found", "Nutzer nicht gefunden.")
    temporary = generate_temp_password()
    target.password_hash = hash_password(temporary)
    session.execute(delete(AuthSession).where(AuthSession.user_id == target.id))
    session.commit()
    return TempPasswordOut(temporary_password=temporary)


@router.post("/door/users/{user_id}/gold")
def admin_grant_gold(
    user_id: int,
    payload: GoldGrantIn,
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
) -> dict:
    """Vergibt (oder korrigiert) Gold — `amount` wird ADDIERT, Ergebnis nie negativ.

    Reine Ausdrucks-Währung (§11): Gold kauft nur Kosmetik, nie einen Vorteil —
    das Vergeben verändert also keinen Rang, keine Liga, keine Fitness."""
    target = session.get(User, user_id)
    if target is None:
        raise _api_error(404, "user_not_found", "Nutzer nicht gefunden.")
    target.gold = max(0, (target.gold or 0) + payload.amount)
    session.commit()
    return {"id": target.id, "gold": target.gold}


@router.delete("/door/users/{user_id}", status_code=204)
def admin_delete_user(
    user_id: int,
    request: Request,
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
) -> None:
    """Löscht ein fremdes Konto samt Fahrten/Sitzungen (unwiderruflich).

    Das EIGENE Konto lässt sich hier bewusst nicht löschen — sonst könnte sich ein
    Admin versehentlich selbst aussperren. Fürs eigene Konto gibt es den normalen
    Weg (DELETE /auth/me)."""
    if user_id == admin.id:
        raise _api_error(
            400,
            "cannot_delete_self",
            "Das eigene Admin-Konto lässt sich hier nicht löschen.",
        )
    target = session.get(User, user_id)
    if target is None:
        raise _api_error(404, "user_not_found", "Nutzer nicht gefunden.")
    photo_refs = purge_user(session, target)
    session.commit()
    delete_photo_files(request.app.state.photos_dir, photo_refs)
