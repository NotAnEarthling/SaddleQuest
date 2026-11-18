"""Nutzer samt aller abhängigen Daten löschen — verlässlich und vollständig.

Lebt in `db/`, nicht in `api/routes.py` (wo diese Logik zuerst stand): Der
Konto-Aufräum-Job (`db/cleanup.py`, §17 — Pflicht-Verifizierung neuer Konten)
braucht dieselbe Lösch-Garantie AUSSERHALB eines laufenden FastAPI-Requests.
`db/` darf nichts aus `api/` importieren (Architektur-Grundsatz, CLAUDE.md) —
also wandert die Funktion hierher, `api/routes.py` ruft sie importiert auf.
"""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import delete, or_, select, update
from sqlalchemy.orm import Session

from .models import (
    AuthSession,
    EmailVerificationToken,
    Friendship,
    PasswordResetToken,
    PlannedRide,
    Poi,
    PoiDiscovery,
    RideParticipant,
    User,
)


def purge_user(session: Session, user: User) -> list[str]:
    """Löscht einen Nutzer samt aller abhängigen Daten.

    Abhängiges bewusst explizit zuerst, nicht über DB-Cascade: Das ON-DELETE-CASCADE
    der Fremdschlüssel greift auf SQLite nur mit PRAGMA foreign_keys=ON, das hier
    nicht garantiert an ist. So ist das Verhalten überall gleich (§3). Die eigenen
    POIs (source=custom) bleiben global bestehen — nur der Melder-Verweis wird gelöst.

    Gibt die Dateinamen der Trophäen-Fotos zurück: Die liegen nicht in der DB,
    sondern auf Platte. Der Aufrufer löscht sie NACH dem Commit mit
    ``delete_photo_files`` (sonst wären bei einem gescheiterten Commit die Fotos
    weg, die Zeilen aber noch da).
    """
    photo_refs = [
        ref
        for ref in session.scalars(
            select(PoiDiscovery.photo_ref).where(PoiDiscovery.user_id == user.id)
        )
        if ref
    ]
    for ride in list(user.rides):
        session.delete(ride)
    session.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
    # Offene Mail-Tokens ebenfalls (sonst blieben verwaiste Zeilen mit user_id
    # zurück — SQLite ohne PRAGMA foreign_keys löscht sie nicht per Cascade).
    session.execute(
        delete(EmailVerificationToken).where(EmailVerificationToken.user_id == user.id)
    )
    session.execute(delete(PasswordResetToken).where(PasswordResetToken.user_id == user.id))
    session.execute(delete(PoiDiscovery).where(PoiDiscovery.user_id == user.id))
    # Freundschaften/Anfragen in BEIDE Richtungen (§20): der Nutzer kann requester
    # oder addressee sein. Explizit, nicht per DB-Cascade (SQLite ohne PRAGMA).
    session.execute(
        delete(Friendship).where(
            or_(Friendship.requester_id == user.id, Friendship.addressee_id == user.id)
        )
    )
    # Geplante Ausfahrten (§20): die selbst organisierten samt Teilnehmern (ORM-
    # Cascade greift beim delete()), plus die eigenen Teilnahme-/Einladungs-Zeilen
    # in fremden Ausfahrten. Explizit, nicht per DB-Cascade (SQLite ohne PRAGMA).
    for ride in session.scalars(
        select(PlannedRide).where(PlannedRide.organizer_id == user.id)
    ):
        session.delete(ride)
    session.execute(
        delete(RideParticipant).where(RideParticipant.user_id == user.id)
    )
    session.execute(
        update(Poi).where(Poi.created_by_user_id == user.id).values(created_by_user_id=None)
    )
    session.delete(user)
    return photo_refs


def delete_photo_files(photos_dir: str | Path, photo_refs: list[str]) -> None:
    """Löscht die Foto-Dateien eines gelöschten Kontos (Art. 17 DSGVO). Nur
    Dateien direkt im Foto-Verzeichnis; fehlende Dateien sind kein Fehler."""
    base = Path(photos_dir).resolve()
    for ref in photo_refs:
        path = (base / ref).resolve()
        if path.parent == base:
            path.unlink(missing_ok=True)
