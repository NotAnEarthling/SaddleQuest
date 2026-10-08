"""Gemeinsame Test-Hilfen.

`mark_verified`: Testkonten müssen nach der Registrierung sofort als bestätigt
gelten, sonst blockiert das Pflicht-Verifizierungs-Gate (§17,
api/routes.get_current_user) fast jede geschützte Route — alle Test-Dateien,
die sich selbst Konten anlegen, rufen das direkt nach `/auth/register` auf.
"""

from __future__ import annotations

from datetime import datetime, timezone


def mark_verified(app, user_id: int) -> None:
    from saddlequest.db.models import User

    with app.state.session_factory() as session:
        row = session.get(User, user_id)
        row.email_verified_at = datetime.now(timezone.utc).replace(tzinfo=None)
        session.commit()
