"""Nächtliche Aufräumung: unbestätigte Neu-Konten und abgelaufene Tokens.

1. Unbestätigte Neu-Konten nach Ablauf löschen (§17, Pflicht-Verifizierung).
2. Abgelaufene Login-Sitzungen und Mail-Tokens löschen (`purge_expired_tokens`).

Verifizierung ist seit dem 08.10.2026 für NEUE Konten Pflicht (Nutzerentscheidung;
Bestandskonten sind per Migration dauerhaft `verification_exempt` — "Alte haben
Glück", s. Revision 6fe467fb2d5b). api/routes/common.py sperrt die Nutzung eines
unbestätigten neuen Kontos bereits (get_current_user), löscht aber nichts —
das übernimmt dieser separate, periodisch laufende Job, NACH einer Gnadenfrist.

    docker:  python -m saddlequest.db.cleanup
    Cron:    deploy/saddlequest-*-cleanup.{service,timer} (täglich, s. dort)
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.orm import sessionmaker

from .models import AuthSession, EmailVerificationToken, PasswordResetToken, User
from .purge import purge_user
from .session import make_engine

#: Wie lange ein frisches Konto Zeit hat, die E-Mail zu bestätigen, bevor es
#: gelöscht wird (Nutzerentscheidung 08.10.2026).
VERIFY_GRACE_DAYS = 7


def delete_unverified(database_url: str | None = None, now: datetime | None = None) -> int:
    """Löscht alle unbestätigten, überfälligen Konten. Gibt ihre Anzahl zurück.

    `verification_exempt` ausgeschlossen: Bestandskonten von vor der Pflicht-
    Verifizierung ("Alte haben Glück", §17) — unabhängig von ihrem aktuellen
    `email_verified_at`, das z. B. ein E-Mail-Wechsel zurücksetzen darf, ohne
    sie der Löschung auszusetzen. `created_at IS NULL` ebenfalls ausgeschlossen:
    das sind rein intern angelegte, profil-only Nutzer (nie über die echte
    Registrierung entstanden) — kein Konto, das je eine Bestätigungs-Mail
    bekommen hätte."""
    engine = make_engine(database_url)
    session_factory = sessionmaker(engine, expire_on_commit=False)
    now = now or datetime.now(timezone.utc).replace(tzinfo=None)
    cutoff = now - timedelta(days=VERIFY_GRACE_DAYS)
    deleted = 0
    with session_factory() as session:
        faellig = session.scalars(
            select(User).where(
                User.verification_exempt.is_(False),
                User.email_verified_at.is_(None),
                User.created_at.is_not(None),
                User.created_at < cutoff,
            )
        ).all()
        for user in faellig:
            purge_user(session, user)
            deleted += 1
        session.commit()
    return deleted


#: Tabellen mit befristeten Zeilen. Abgelaufene Zeilen weist die API ohnehin
#: ab (api/routes/ prüft `expires_at`), sie blieben aber für immer liegen:
#: Jede Anmeldung ohne Abmelden hinterließ eine Sitzung, jede angeforderte,
#: nie eingelöste Mail ein Token. Das ist Datenmüll mit Personenbezug
#: (user_id, Zeitpunkte), den es nach DSGVO-Speicherbegrenzung nicht braucht.
_BEFRISTET = (AuthSession, EmailVerificationToken, PasswordResetToken)


def purge_expired_tokens(
    database_url: str | None = None, now: datetime | None = None
) -> dict[str, int]:
    """Löscht abgelaufene Sitzungen und Mail-Tokens. Gibt je Tabelle die Anzahl
    gelöschter Zeilen zurück. Idempotent. Noch gültige Zeilen bleiben unberührt,
    niemand wird also abgemeldet. `expires_at` ist naives UTC (Projektkonvention)."""
    engine = make_engine(database_url)
    session_factory = sessionmaker(engine, expire_on_commit=False)
    now = now or datetime.now(timezone.utc).replace(tzinfo=None)
    counts: dict[str, int] = {}
    with session_factory() as session:
        for model in _BEFRISTET:
            result = session.execute(delete(model).where(model.expires_at < now))
            counts[model.__tablename__] = result.rowcount or 0
        session.commit()
    return counts


if __name__ == "__main__":  # pragma: no cover - Container-Entrypoint
    n = delete_unverified()
    print(
        f"Konto-Aufräumung: {n} unbestätigte Konten nach {VERIFY_GRACE_DAYS} Tagen gelöscht.",
        flush=True,
    )
    abgelaufen = purge_expired_tokens()
    print(
        "Abgelaufen gelöscht: "
        + ", ".join(f"{name} {anzahl}" for name, anzahl in abgelaufen.items()),
        flush=True,
    )
