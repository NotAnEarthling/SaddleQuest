"""Gemeinsame Bausteine aller Routen: Login-Sitzung, Cookie, Abhängigkeiten
(get_current_user, require_admin) und Fehlerformat."""

from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta, timezone

from fastapi import (
    APIRouter,
    Cookie,
    Depends,
    HTTPException,
    Request,
    Response,
)
from sqlalchemy import delete
from sqlalchemy.orm import Session

from ...db.models import (
    AuthSession,
    PasswordResetToken,
    User,
)
from ...db.session import get_session
from ..security import (
    hash_token,
    new_session_token,
)



router = APIRouter()


logger = logging.getLogger(__name__)


#: Name des Session-Cookies. httponly (kein JS-Zugriff), samesite=lax.
SESSION_COOKIE = "sq_session"


#: Öffentlicher Betrieb hinter HTTPS (Cloudflare Tunnel → https://saddlequest.de):
#: Cookie nur über HTTPS senden. Per Env schaltbar, weil die lokale Entwicklung
#: (Vite-Proxy, http://localhost) und die Tests über http laufen.
COOKIE_SECURE_ENV = "SADDLEQUEST_COOKIE_SECURE"


def _cookie_secure() -> bool:
    return os.environ.get(COOKIE_SECURE_ENV, "").strip().lower() in {"1", "true", "yes", "on"}


#: „Angemeldet bleiben": dauerhaftes Cookie + lange Server-Laufzeit.
_REMEMBER_TTL = timedelta(days=30)


#: Normale Anmeldung: Sitzungs-Cookie (endet beim Browser-Schließen), kurze Laufzeit.
_SESSION_TTL = timedelta(hours=12)


#: Gültigkeit der Mail-Links (§17). Verifizierung großzügig — „irgendwann mal
#: die erste Mail durchklicken" ist normal; Reset knapp, weil ein alter Link in
#: fremden Händen (altes, gehacktes Postfach o. ä.) ein echtes Risiko wäre.
_EMAIL_VERIFY_TTL = timedelta(hours=48)


_PASSWORD_RESET_TTL = timedelta(hours=1)


#: Abkühlzeit für „Nutzername vergessen" (kein Token/Ablauf wie oben, nur eine
#: Info-Mail — der Zeitstempel selbst ist die Spam-Bremse, s. User.username_recovery_sent_at).
_USERNAME_RECOVERY_COOLDOWN = timedelta(hours=1)


def _frontend_url() -> str:
    """Öffentliche Basis-URL fürs Frontend, für Links in E-Mails.

    Der Server kennt seine eigene öffentliche Adresse sonst nicht (Single-
    Origin-Proxy, §17) — darum per Env, mit dem produktiven Default."""
    return os.environ.get("SADDLEQUEST_FRONTEND_URL", "https://saddlequest.de").rstrip("/")


def _resend_api_key() -> str:
    return os.environ.get("RESEND_API_KEY", "").strip()


def _now_utc() -> datetime:
    """Naives UTC — dieselbe Konvention wie rides.start_time (models.py)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _issue_session(session: Session, response: Response, user: User, *, remember: bool) -> None:
    """Neue Sitzung anlegen und als Cookie setzen. `remember` = Auto-Login."""
    token = new_session_token()
    now = _now_utc()
    ttl = _REMEMBER_TTL if remember else _SESSION_TTL
    # In der DB nur der Hash (security.hash_token), im Cookie das rohe Token.
    session.add(
        AuthSession(token=hash_token(token), user_id=user.id, created_at=now, expires_at=now + ttl)
    )
    session.commit()
    response.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        httponly=True,
        samesite="lax",
        path="/",
        # Nur bei „angemeldet bleiben" ein Verfallsdatum -> dauerhaftes Cookie.
        # Ohne max_age ist es ein Sitzungs-Cookie und verschwindet mit dem Browser.
        max_age=int(_REMEMBER_TTL.total_seconds()) if remember else None,
        secure=_cookie_secure(),
    )


def _revoke_sessions(session: Session, user: User, *, keep_token: str | None) -> None:
    """Nach einem Passwortwechsel: alle Sitzungen des Nutzers beenden (außer
    `keep_token`, der gerade benutzten) und offene Reset-Links entwerten.
    Committet nicht selbst — das tut der Aufrufer zusammen mit dem neuen Hash."""
    stmt = delete(AuthSession).where(AuthSession.user_id == user.id)
    if keep_token:
        stmt = stmt.where(AuthSession.token != hash_token(keep_token))
    session.execute(stmt)
    session.execute(delete(PasswordResetToken).where(PasswordResetToken.user_id == user.id))


def _clear_session_cookie(response: Response) -> None:
    """Cookie mit denselben Attributen löschen, mit denen es gesetzt wurde."""
    response.delete_cookie(SESSION_COOKIE, path="/", httponly=True, samesite="lax", secure=_cookie_secure())


def _api_error(status_code: int, code: str, message: str, **params: object) -> HTTPException:
    """HTTPException mit strukturiertem ``detail`` (Block B / i18n).

    ``detail`` ist ein Objekt ``{code, message[, params]}``: Das Frontend
    übersetzt über ``errors.<code>`` und nutzt den deutschen ``message`` als
    Fallback. Dynamische Domänen-Fehler nutzen den Code ``"detail"`` — dafür
    gibt es bewusst keine Übersetzung, sie zeigen ihren Klartext.
    """
    detail: dict[str, object] = {"code": code, "message": message}
    if params:
        detail["params"] = params
    return HTTPException(status_code=status_code, detail=detail)


#: Pfade, die trotz fälliger Pflicht-Verifizierung erreichbar bleiben müssen
#: (§17, Nutzerentscheidung 08.10.2026) — sonst gäbe es für eine verpasste erste
#: Mail oder eine vertippte Adresse keinen Weg zurück außer der automatischen
#: Löschung nach einer Woche (db/cleanup.py). Exakte Pfade, keine Platzhalter/
#: Prefixe, damit die Ausnahmeliste klein und auf einen Blick vollständig bleibt.
_VERIFICATION_EXEMPT_PATHS = frozenset(
    {
        "/auth/me",  # GET (wer bin ich, auch gesperrt) UND DELETE (Selbstlöschung)
        "/auth/logout",
        "/auth/resend-verification",
        "/me/email",  # Tippfehler in der Adresse selbst korrigieren können
        "/me/export",  # Auskunft (Art. 15 DSGVO) auch ohne bestätigte Adresse
    }
)


def get_current_user(
    request: Request,
    sq_session: str | None = Cookie(default=None),
    session: Session = Depends(get_session),
) -> User:
    """Aktueller Nutzer aus dem Session-Cookie; 401, wenn nicht/ungültig angemeldet.

    Pflicht-Verifizierung (§17, 08.10.2026): Ein NEUES Konto (nicht
    `verification_exempt`) mit noch leerem `email_verified_at` erreicht nur die
    Ausnahmepfade oben, sonst 403. Bestandskonten von VOR dieser Funktion sind
    per Migration dauerhaft `verification_exempt` ("Alte haben Glück",
    Nutzerentscheidung) — UNABHÄNGIG von ihrem aktuellen `email_verified_at`,
    das z. B. ein E-Mail-Wechsel zurücksetzen darf, ohne sie zu sperren. Bleibt
    ein neues Konto zu lange unbestätigt, löscht es `db/cleanup.py` automatisch
    (eigener Job) — diese Prüfung hier blockiert nur die Nutzung in der
    Zwischenzeit, löscht selbst nichts."""
    if not sq_session:
        raise _api_error(401, "not_authenticated", "Nicht angemeldet.")
    row = session.get(AuthSession, hash_token(sq_session))
    if row is None or row.expires_at < _now_utc():
        raise _api_error(401, "session_expired", "Sitzung abgelaufen oder ungültig.")
    user = row.user
    if user.verification_required and request.url.path not in _VERIFICATION_EXEMPT_PATHS:
        raise _api_error(
            403,
            "email_verification_required",
            "Bitte bestätige zuerst deine E-Mail-Adresse.",
        )
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    """Wie ``get_current_user``, aber nur für Admins (Allowlist, ``saddlequest.admin``).

    Wer angemeldet, aber kein Admin ist, bekommt **404** statt 403: Die Verwaltung
    soll für Unbefugte gar nicht erst als „vorhanden, aber verboten" erkennbar sein
    (dieselbe Nicht-Verräter-Haltung wie beim Login und beim Passwort-Reset). Die
    Prüfung läuft bei JEDEM Aufruf frisch gegen die Server-Umgebung — ein
    Session-Cookie allein macht niemanden zum Admin.
    """
    if not user.is_admin:
        raise _api_error(404, "not_found", "Nicht gefunden.")
    return user
