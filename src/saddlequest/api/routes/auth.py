"""Anmeldung und Konto-Lebenszyklus: Registrieren, Login/Logout, Passwort-Reset,
E-Mail-Bestätigung, Konto löschen (§17)."""

from __future__ import annotations


from fastapi import (
    APIRouter,
    Cookie,
    Depends,
    Request,
    Response,
)
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ...db.models import (
    AuthSession,
    EmailVerificationToken,
    PasswordResetToken,
    User,
)
from ...db.purge import delete_photo_files, purge_user
from ...db.session import get_session
from .. import services
from ..schemas import (
    normalize_email,
    EmailVerifyIn,
    LoginIn,
    PasswordResetConfirmIn,
    PasswordResetIn,
    RegisterIn,
    UsernameRecoveryIn,
    UserOut,
)
from ..security import (
    hash_password,
    hash_token,
    new_session_token,
    verify_password,
)

from .account import (
    _apply_consent,
)
from .common import (
    _PASSWORD_RESET_TTL,
    _USERNAME_RECOVERY_COOLDOWN,
    _api_error,
    _clear_session_cookie,
    _issue_session,
    _now_utc,
    _revoke_sessions,
    get_current_user,
)
from .mails import (
    _create_email_verification_token,
    _send_password_reset_mail,
    _send_username_recovery_mail,
    _send_verification_mail,
)

router = APIRouter()


@router.post("/auth/register", response_model=UserOut, status_code=201)
def register(
    payload: RegisterIn,
    response: Response,
    session: Session = Depends(get_session),
) -> User:
    """Neues Konto: Login-Daten + Profil in einem Schritt, danach direkt angemeldet.

    E-Mail und Nutzername sind eindeutig; Kollision -> 409 (nicht 422: die Eingabe
    ist wohlgeformt, sie kollidiert nur mit vorhandenem Zustand)."""
    taken = (
        session.execute(
            select(User).where(
                (User.email == payload.email)
                | (func.lower(User.username) == payload.username.lower())
            )
        )
        .scalars()
        .first()
    )
    if taken is not None:
        if taken.email == payload.email:
            raise _api_error(409, "email_taken", "Diese E-Mail-Adresse ist bereits vergeben.")
        raise _api_error(409, "username_taken", "Dieser Nutzername ist bereits vergeben.")

    user = User(
        email=payload.email,
        username=payload.username,
        password_hash=hash_password(payload.password),
        created_at=_now_utc(),
        # Anzeigename = Nutzername, IMMER (Nutzerentscheidung 11.11.2026). Freunde
        # sehen nur `name` (PublicRiderMixin) — wäre er frei wählbar, könnte sich
        # „fake123" per direktem API-Aufruf als „NotAnEarthling" zeigen. Der
        # Nutzername ist case-insensitiv eindeutig und nur ASCII; so erbt der
        # Anzeigename beides. Ein mitgeschicktes `name` wird ignoriert (die
        # Web-Oberfläche schickt ohnehin denselben Wert).
        name=payload.username,
        rider_weight_kg=payload.rider_weight_kg,
        rider_weight_updated_at=_now_utc(),
        sex=payload.sex.value,
        birth_year=payload.birth_year,
        focus=payload.focus.value if payload.focus else None,
    )
    # Zustimmungen nur speichern, wenn sie WIRKLICH gegeben wurden (Häkchen im
    # Formular). Fehlen sie (alter Client), bleibt consent_required wahr und das
    # Frontend holt sie per Zustimmungs-Fenster nach — nie stillschweigend annehmen.
    _apply_consent(
        user, payload.accept_terms, payload.health_consent, payload.age_confirmed, _now_utc()
    )
    session.add(user)
    # Das erste Rad kommt gleich mit in den Stall (§13) und wird Standard — die
    # Registrierung fragt genau ein Rad ab (Typ/Gewicht/E-Bike).
    services.add_bike(
        session,
        user,
        name=services.default_bike_name(payload.bike_type.value, payload.is_ebike),
        bike_type=payload.bike_type.value,
        bike_weight_kg=payload.bike_weight_kg,
        is_ebike=payload.is_ebike,
        make_default=True,
        now=_now_utc(),
    )
    session.commit()
    session.refresh(user)
    # Bestätigungs-Mail (§17): blockiert die Registrierung nicht (s. oben) —
    # das Konto ist sofort nutzbar, auch unbestätigt.
    token = _create_email_verification_token(session, user, _now_utc())
    _send_verification_mail(user, token)
    # Nach der Registrierung als Sitzung angemeldet (ohne „bleiben"-Häkchen);
    # beim nächsten Login kann der Nutzer „angemeldet bleiben" wählen.
    _issue_session(session, response, user, remember=False)
    return user


@router.post("/auth/login", response_model=UserOut)
def login(
    payload: LoginIn,
    response: Response,
    session: Session = Depends(get_session),
) -> User:
    """Anmeldung mit E-Mail ODER Nutzername. `remember_me` = automatisch angemeldet bleiben."""
    ident = payload.identifier.strip()
    # E-Mails liegen normalisiert (klein) in der DB (schemas.normalize_email);
    # Nutzernamen behalten ihre Schreibweise, sind aber case-insensitiv
    # eindeutig (models.User, uq_users_username_lower) — darum hier ebenso
    # case-insensitiv gesucht: höchstens EIN Treffer je Kennung.
    user = (
        session.execute(
            select(User).where(
                (User.email == normalize_email(ident))
                | (func.lower(User.username) == ident.lower())
            )
        )
        .scalars()
        .first()
    )
    if (
        user is None
        or user.password_hash is None
        or not verify_password(payload.password, user.password_hash)
    ):
        # Bewusst dieselbe Antwort fuer „kein Konto" und „falsches Passwort":
        # sonst verraet die API, welche E-Mails/Namen existieren.
        raise _api_error(401, "invalid_credentials", "E-Mail/Nutzername oder Passwort ist falsch.")
    _issue_session(session, response, user, remember=payload.remember_me)
    return user


@router.post("/auth/logout", status_code=204)
def logout(
    response: Response,
    sq_session: str | None = Cookie(default=None),
    session: Session = Depends(get_session),
) -> None:
    """Meldet ab: Sitzungszeile loeschen (echtes serverseitiges Logout) + Cookie raus."""
    if sq_session:
        row = session.get(AuthSession, hash_token(sq_session))
        if row is not None:
            session.delete(row)
            session.commit()
    _clear_session_cookie(response)


@router.post("/auth/password-reset", status_code=204)
def request_password_reset(payload: PasswordResetIn, session: Session = Depends(get_session)) -> None:
    """„Passwort vergessen" (§17): Token erzeugen und den Reset-Link mailen.

    Antwortet IMMER 204, auch wenn es die Adresse nicht gibt. Eine ehrliche
    Fehlermeldung waere hier das Gegenteil von ehrlich: Sie machte das Formular
    zum Konto-Verzeichnis, mit dem sich Adresse fuer Adresse pruefen liesse,
    wer bei Saddlequest angemeldet ist. Die Adresse wird darum auch NICHT
    protokolliert (nur Mail-Fehler, ohne Adresse — siehe _send_password_reset_mail).

    Besteht für dieses Konto bereits ein noch gültiger Reset-Link, wird KEIN
    zweiter erzeugt/verschickt — sonst könnte ein Fremder ein Postfach per
    wiederholtem Aufruf mit Mails fluten (dieser Endpoint braucht keine
    Anmeldung)."""
    user = session.execute(select(User).where(User.email == payload.email)).scalars().first()
    if user is None or user.email is None:
        return
    now = _now_utc()
    bestehend = (
        session.execute(
            select(PasswordResetToken).where(
                PasswordResetToken.user_id == user.id, PasswordResetToken.expires_at > now
            )
        )
        .scalars()
        .first()
    )
    if bestehend is not None:
        return
    token = new_session_token()
    session.add(
        PasswordResetToken(
            token=hash_token(token), user_id=user.id, created_at=now, expires_at=now + _PASSWORD_RESET_TTL
        )
    )
    session.commit()
    _send_password_reset_mail(user, token)


@router.post("/auth/password-reset/confirm", response_model=UserOut)
def confirm_password_reset(
    payload: PasswordResetConfirmIn,
    response: Response,
    session: Session = Depends(get_session),
) -> User:
    """Zweiter Schritt von „Passwort vergessen" (§17): Token einlösen, neues
    Passwort setzen, direkt anmelden (wie nach der Registrierung — ein frisch
    selbst gesetztes Passwort ist derselbe Vertrauensgrad wie ein Login)."""
    row = session.get(PasswordResetToken, hash_token(payload.token))
    if row is None or row.expires_at < _now_utc():
        raise _api_error(400, "invalid_token", "Link ungültig oder abgelaufen.")
    user = session.get(User, row.user_id)
    session.delete(row)
    if user is None:
        session.commit()
        raise _api_error(400, "invalid_token", "Link ungültig oder abgelaufen.")
    user.password_hash = hash_password(payload.new_password)
    # Wer „Passwort vergessen" nutzt, hat womöglich ein kompromittiertes Konto:
    # Alle bestehenden Sitzungen beenden, danach nur die frische neue.
    _revoke_sessions(session, user, keep_token=None)
    session.commit()
    session.refresh(user)
    _issue_session(session, response, user, remember=False)
    return user


@router.post("/auth/verify-email", status_code=204)
def verify_email(payload: EmailVerifyIn, session: Session = Depends(get_session)) -> None:
    """Token aus der Bestätigungs-Mail einlösen (§17). Bewusst OHNE Login-
    Zwang: Der Link kommt oft in einem frischen Tab/Browser ohne Session-
    Cookie an — das Token selbst ist der Nachweis."""
    row = session.get(EmailVerificationToken, hash_token(payload.token))
    if row is None or row.expires_at < _now_utc():
        raise _api_error(400, "invalid_token", "Link ungültig oder abgelaufen.")
    user = session.get(User, row.user_id)
    session.delete(row)
    if user is None:
        session.commit()
        raise _api_error(400, "invalid_token", "Link ungültig oder abgelaufen.")
    user.email_verified_at = _now_utc()
    session.commit()


@router.post("/auth/resend-verification", status_code=204)
def resend_verification(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> None:
    """Bestätigungs-Mail erneut anfordern (§17) — für verpasste/verspam-
    gefilterte erste Mails. NUR eingeloggt: Hier kennen wir den Nutzer schon
    über die Session, anders als bei der nicht angemeldeten Reset-Anfrage."""
    if user.email is None or user.email_verified_at is not None:
        return
    # In der DB steht nur der Hash des Tokens (security.hash_token) — ein
    # vorhandener Link lässt sich also nicht erneut verschicken. Darum: alte
    # Links des Nutzers verwerfen, einen frischen erzeugen. Die Spam-Bremse ist
    # das nginx-Limit (sq_mail) plus die Anmeldepflicht dieses Endpunkts.
    session.execute(
        delete(EmailVerificationToken).where(EmailVerificationToken.user_id == user.id)
    )
    token = _create_email_verification_token(session, user, _now_utc())
    _send_verification_mail(user, token)


@router.post("/auth/username-recovery", status_code=204)
def request_username_recovery(
    payload: UsernameRecoveryIn, session: Session = Depends(get_session)
) -> None:
    """„Nutzername vergessen" (§17): schickt den Nutzernamen an die Adresse.

    Dieselbe Anti-Enumeration wie request_password_reset: IMMER 204, Adresse
    nicht protokolliert. Kein Token/Ablauf (nichts einzulösen) — die
    Abkühlzeit (`User.username_recovery_sent_at`) ist hier die Spam-Bremse."""
    user = session.execute(select(User).where(User.email == payload.email)).scalars().first()
    if user is None or user.email is None or user.username is None:
        return
    now = _now_utc()
    if (
        user.username_recovery_sent_at is not None
        and now - user.username_recovery_sent_at < _USERNAME_RECOVERY_COOLDOWN
    ):
        return
    user.username_recovery_sent_at = now
    session.commit()
    _send_username_recovery_mail(user)


@router.get("/auth/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> User:
    """Wer bin ich? Grundlage dafuer, dass das Frontend die Session statt einer
    localStorage-userId nutzt (loest „neuer Nutzer ueberschreibt den alten")."""
    return user


@router.delete("/auth/me", status_code=204)
def delete_account(
    request: Request,
    response: Response,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> None:
    """Konto unwiderruflich loeschen: Fahrten + alle Sitzungen + Nutzer + Fotos,
    dann Cookie raus.

    Nur der angemeldete Nutzer kann sein EIGENES Konto loeschen (get_current_user)."""
    photo_refs = purge_user(session, user)
    session.commit()
    delete_photo_files(request.app.state.photos_dir, photo_refs)
    _clear_session_cookie(response)
