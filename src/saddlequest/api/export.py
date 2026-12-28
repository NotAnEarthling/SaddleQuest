"""Datenexport eines Kontos (Start-Vorbereitung 11/2026).

``write_export_zip`` sammelt alles, was zu einem Konto gespeichert ist, als ZIP
(Art. 15 und 20 DSGVO: Auskunft und Datenübertragbarkeit) — maschinenlesbares
JSON plus die eigenen Trophäen-Fotos.
"""

from __future__ import annotations

import json
import zipfile
from datetime import date, datetime
from pathlib import Path
from typing import IO, Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..legal import TERMS_VERSION
from ..db.models import (
    AuthSession,
    Friendship,
    PlannedRide,
    Poi,
    PoiDiscovery,
    RideParticipant,
    User,
)

#: Felder, die NIE in den Export gehören (Geheimnisse, keine Nutzerdaten).
_SECRET_USER_FIELDS = {"password_hash", "calendar_ics_url", "intervals_api_key"}


def _plain(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def _row(obj: Any, skip: set[str] | None = None) -> dict[str, Any]:
    skip = skip or set()
    return {
        col.key: _plain(getattr(obj, col.key))
        for col in obj.__table__.columns
        if col.key not in skip
    }


def collect_user_data(session: Session, user: User) -> dict[str, Any]:
    """Alle personenbezogenen Daten eines Kontos als JSON-fähiges dict."""
    user_data = _row(user, _SECRET_USER_FIELDS)
    user_data["calendar_connected"] = bool(user.calendar_ics_url)
    user_data["intervals_connected"] = bool(user.intervals_api_key)

    rides = []
    for ride in sorted(user.rides, key=lambda r: r.start_time):
        entry = _row(ride)
        entry["track"] = ride.track.data if ride.track is not None else None
        rides.append(entry)

    friendships = session.scalars(
        select(Friendship).where(
            or_(Friendship.requester_id == user.id, Friendship.addressee_id == user.id)
        )
    ).all()
    friends = []
    for f in friendships:
        other = f.addressee if f.requester_id == user.id else f.requester
        friends.append(
            {
                "with": other.name if other is not None else None,
                "direction": "sent" if f.requester_id == user.id else "received",
                "status": f.status,
                "created_at": _plain(f.created_at),
                "responded_at": _plain(f.responded_at),
            }
        )

    organized = session.scalars(
        select(PlannedRide).where(PlannedRide.organizer_id == user.id)
    ).all()
    participations = session.scalars(
        select(RideParticipant).where(RideParticipant.user_id == user.id)
    ).all()

    discoveries = session.scalars(
        select(PoiDiscovery).where(PoiDiscovery.user_id == user.id)
    ).all()
    created_pois = session.scalars(select(Poi).where(Poi.created_by_user_id == user.id)).all()
    sessions = session.scalars(select(AuthSession).where(AuthSession.user_id == user.id)).all()

    return {
        "export_format": 1,
        "exported_at": _plain(datetime.now().astimezone()),
        "terms_version_current": TERMS_VERSION,
        "account": user_data,
        "bikes": [_row(b) for b in user.bikes],
        # Werkstatt: eingebaute Teile und Serviceheft (Konzept 06.12.2026).
        "bike_components": [_row(c) for b in user.bikes for c in b.components],
        "maintenance_events": [
            _row(e) for b in user.bikes for c in b.components for e in c.events
        ],
        "rides": rides,
        "daily_quests": [_row(q) for q in user.daily_quests],
        "campaign_records": [_row(c) for c in user.campaign_records],
        "friendships": friends,
        "planned_rides_organized": [_row(r) for r in organized],
        "planned_ride_participations": [_row(p) for p in participations],
        "poi_discoveries": [_row(d) for d in discoveries],
        "pois_created": [_row(p) for p in created_pois],
        # Nur Zeitpunkte, nie das Sitzungs-Token selbst.
        "login_sessions": [
            {"created_at": _plain(s.created_at), "expires_at": _plain(s.expires_at)}
            for s in sessions
        ],
    }


def write_export_zip(
    session: Session, user: User, photos_dir: str | Path, out: IO[bytes]
) -> None:
    """Schreibt den Export als ZIP nach ``out``: ``saddlequest-daten.json`` plus
    ``fotos/`` mit den eigenen Trophäen-Fotos (soweit noch vorhanden)."""
    data = collect_user_data(session, user)
    base = Path(photos_dir).resolve()
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "saddlequest-daten.json",
            json.dumps(data, ensure_ascii=False, indent=2, default=str),
        )
        for disc in data["poi_discoveries"]:
            ref = disc.get("photo_ref")
            if not ref:
                continue
            path = (base / ref).resolve()
            # Nur Dateien IM Foto-Verzeichnis (photo_ref kommt aus der DB, aber
            # sicher ist sicher).
            if base in path.parents and path.is_file():
                zf.write(path, f"fotos/{path.name}")
