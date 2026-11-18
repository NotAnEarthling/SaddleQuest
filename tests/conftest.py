"""Gemeinsame Test-Hilfen.

`mark_verified`: Testkonten müssen nach der Registrierung sofort als bestätigt
gelten, sonst blockiert das Pflicht-Verifizierungs-Gate (§17,
api/routes/common.get_current_user) fast jede geschützte Route — alle Test-Dateien,
die sich selbst Konten anlegen, rufen das direkt nach `/auth/register` auf.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest


def mark_verified(app, user_id: int) -> None:
    from saddlequest.db.models import User

    with app.state.session_factory() as session:
        row = session.get(User, user_id)
        row.email_verified_at = datetime.now(timezone.utc).replace(tzinfo=None)
        session.commit()


# --- Rohe Tokens hinter den gespeicherten Hashes ---------------------------------
# Die DB hält Session-/Reset-/Bestätigungs-Tokens nur als SHA-256
# (api/security.hash_token). Tests, die einen Mail-Link „anklicken", brauchen
# aber das ROHE Token. Darum merkt sich diese Fixture jedes ausgegebene Token
# unter seinem Hash; `raw_token(hash)` liefert es zurück.

_ISSUED: dict[str, str] = {}


@pytest.fixture(autouse=True)
def _record_issued_tokens(monkeypatch):
    from saddlequest.api import routes
    from saddlequest.api.security import hash_token, new_session_token

    def recording() -> str:
        raw = new_session_token()
        _ISSUED[hash_token(raw)] = raw
        return raw

    # Jedes Routen-Modul, das Tokens erzeugt, hat seinen eigenen Namen dafür
    # (from ..security import new_session_token) — darum alle drei ersetzen.
    for modul in (routes.common, routes.mails, routes.auth):
        monkeypatch.setattr(modul, "new_session_token", recording)
    yield
    _ISSUED.clear()


def raw_token(stored_hash: str) -> str:
    """Das rohe Token (wie im Mail-Link/Cookie) zu einem gespeicherten Hash."""
    return _ISSUED[stored_hash]
