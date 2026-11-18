"""Mails rund ums Konto: Bestätigung, Passwort-Reset, Nutzername vergessen (§17)."""

from __future__ import annotations

from datetime import datetime
from html import escape

from fastapi import (
    APIRouter,
)
from sqlalchemy.orm import Session

from ...adapters.mail import MailError, send_mail
from ...db.models import (
    EmailVerificationToken,
    User,
)
from ..security import (
    hash_token,
    new_session_token,
)

from .common import (
    _EMAIL_VERIFY_TTL,
    _frontend_url,
    _resend_api_key,
    logger,
)

router = APIRouter()


def _create_email_verification_token(session: Session, user: User, now: datetime) -> str:
    token = new_session_token()
    session.add(
        EmailVerificationToken(
            token=hash_token(token), user_id=user.id, created_at=now, expires_at=now + _EMAIL_VERIFY_TTL
        )
    )
    session.commit()
    return token


def _greeting(user: User) -> str:
    """Anrede für Mails — mit Namen NUR bei bestätigter Adresse.

    Name und Adresse sind beide frei eingebbar: Wer sich mit einer FREMDEN
    Adresse registriert, bestimmt sonst den Text einer echten Mail von
    noreply@saddlequest.de an diese Person (z. B. einen „Namen" wie
    „Konto gesperrt, siehe evil.example"). Ist die Adresse bestätigt, gehört
    der Name nachweislich der Person, die das Postfach liest. Im HTML wird
    zusätzlich escaped (s. Aufrufer)."""
    return f"Hallo {user.name}," if user.email_verified_at is not None else "Hallo,"


def _send_verification_mail(user: User, token: str) -> None:
    """Bestätigungs-Mail verschicken — schlägt NIE auf den Aufrufer durch.

    Siehe adapters/mail.py: eine tote Mail (kein Key, Netzfehler) darf nie die
    Registrierung/den E-Mail-Wechsel blockieren; sie wird nur geloggt."""
    link = f"{_frontend_url()}/email-bestaetigen?token={token}"
    try:
        send_mail(
            api_key=_resend_api_key(),
            to=user.email,
            subject="Bestätige deine E-Mail-Adresse — SaddleQuest",
            html=(
                f"<p>{escape(_greeting(user))}</p>"
                "<p>bitte bestätige deine E-Mail-Adresse für dein SaddleQuest-Konto:</p>"
                f'<p><a href="{link}">{link}</a></p>'
                "<p>Der Link ist 48 Stunden gültig. Hast du kein Konto erstellt, "
                "kannst du diese Mail ignorieren.</p>"
            ),
            text=(
                f"{_greeting(user)}\n\n"
                f"bitte bestätige deine E-Mail-Adresse:\n{link}\n\n"
                "Der Link ist 48 Stunden gültig. Hast du kein Konto erstellt, "
                "kannst du diese Mail ignorieren."
            ),
            idempotency_key=f"verify-{token}",
        )
    except MailError as err:
        logger.warning("Verifizierungs-Mail übersprungen (%s): %s", type(err).__name__, err)


def _send_password_reset_mail(user: User, token: str) -> None:
    """Reset-Mail verschicken — schlägt NIE auf den Aufrufer durch (s. oben).

    Nennt nebenbei den Nutzernamen (falls vorhanden): wer das Passwort
    vergisst, hat oft auch den Nutzernamen nicht mehr parat — eine zweite
    Mail dafür wäre unnötig, da hier ohnehin schon die Adresse bestätigt ist."""
    link = f"{_frontend_url()}/passwort-zuruecksetzen?token={token}"
    username_zeile_html = (
        f"<p>Dein Nutzername: <strong>{escape(user.username)}</strong></p>" if user.username else ""
    )
    username_zeile_text = f"Dein Nutzername: {user.username}\n\n" if user.username else ""
    try:
        send_mail(
            api_key=_resend_api_key(),
            to=user.email,
            subject="Neues Passwort setzen — SaddleQuest",
            html=(
                f"<p>{escape(_greeting(user))}</p>"
                "<p>jemand (hoffentlich du) hat ein neues Passwort für dein "
                "SaddleQuest-Konto angefordert:</p>"
                f'<p><a href="{link}">{link}</a></p>'
                f"{username_zeile_html}"
                "<p>Der Link ist 1 Stunde gültig und nur einmal nutzbar. Hast du "
                "das nicht angefordert, kannst du diese Mail ignorieren — dein "
                "Passwort bleibt unverändert.</p>"
            ),
            text=(
                f"{_greeting(user)}\n\n"
                f"jemand (hoffentlich du) hat ein neues Passwort angefordert:\n{link}\n\n"
                f"{username_zeile_text}"
                "Der Link ist 1 Stunde gültig und nur einmal nutzbar. Hast du das "
                "nicht angefordert, kannst du diese Mail ignorieren."
            ),
            idempotency_key=f"reset-{token}",
        )
    except MailError as err:
        logger.warning("Reset-Mail übersprungen (%s): %s", type(err).__name__, err)


def _send_username_recovery_mail(user: User) -> None:
    """„Nutzername vergessen"-Mail verschicken — schlägt NIE auf den Aufrufer
    durch (s. oben). Kein Token: reine Information, nichts einzulösen."""
    try:
        send_mail(
            api_key=_resend_api_key(),
            to=user.email,
            subject="Dein Nutzername — SaddleQuest",
            html=(
                f"<p>{escape(_greeting(user))}</p>"
                "<p>jemand (hoffentlich du) hat nach deinem Nutzernamen für dein "
                "SaddleQuest-Konto gefragt:</p>"
                f"<p>Dein Nutzername: <strong>{escape(user.username)}</strong></p>"
                "<p>Du kannst dich übrigens auch direkt mit deiner E-Mail-Adresse "
                "statt des Nutzernamens anmelden. Hast du das nicht angefordert, "
                "kannst du diese Mail ignorieren.</p>"
            ),
            text=(
                f"{_greeting(user)}\n\n"
                f"Dein Nutzername: {user.username}\n\n"
                "Du kannst dich übrigens auch direkt mit deiner E-Mail-Adresse "
                "statt des Nutzernamens anmelden. Hast du das nicht angefordert, "
                "kannst du diese Mail ignorieren."
            ),
        )
    except MailError as err:
        logger.warning("Nutzername-Erinnerung übersprungen (%s): %s", type(err).__name__, err)
