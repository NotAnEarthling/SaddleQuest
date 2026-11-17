"""HTTP-Endpoints: Nutzer anlegen, Fahrten hochladen, Status (der Spiegel)."""

from __future__ import annotations

import logging
import os
import re
import secrets
import tempfile
import threading
import time
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path

from fastapi import (
    APIRouter,
    Cookie,
    Depends,
    File,
    Form,
    HTTPException,
    Request,
    Response,
    UploadFile,
)
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .. import character, cosmetics
from ..adapters.calendar import CalendarError
from ..adapters.brouter import BrouterError
from ..adapters.github_releases import (
    DEFAULT_REPO,
    GithubReleaseError,
    fetch_asset_bytes,
    fetch_latest_release,
    is_newer,
)
from ..adapters.mail import MailError, send_mail
from ..adapters.nominatim import NominatimError, geocode
from ..adapters.tiles import TileError, fetch_tile, valid_tile
from ..core.areas import tiles_covering_path, tiles_in_bbox
from ..core.checkin import weight_checkin_due
from ..core.constants import AREA_TILE_ZOOM, WEIGHT_CHECKIN_BONUS_GOLD
from ..core.history import HistorySpan
from ..db.models import (
    AuthSession,
    Bike,
    EmailVerificationToken,
    Friendship,
    PasswordResetToken,
    PlannedRide,
    Poi,
    PoiDiscovery,
    Ride,
    RideParticipant,
    User,
)
from ..db.purge import delete_photo_files, purge_user
from ..db.session import get_session
from ..legal import TERMS_VERSION
from . import services
from .export import write_export_zip
from .schemas import (
    AchievementOut,
    normalize_email,
    AdminUserOut,
    AppearanceIn,
    AppearanceOut,
    AppUpdateOut,
    AreasOut,
    AvailabilityIn,
    AvailabilityOut,
    BikeIn,
    BikeOut,
    BikeUpdateIn,
    BuyResultOut,
    CalendarIn,
    CalendarOut,
    ConsentIn,
    CharacterCategoryOut,
    CharacterIn,
    CharacterStateOut,
    CampaignsOverviewOut,
    CampaignStartIn,
    CampaignTitleOut,
    CosmeticItemOut,
    CosmeticsOut,
    DiscoveryResultOut,
    EmailChangeIn,
    EmailVerifyIn,
    FocusIn,
    ForecastDayOut,
    FriendCodeOut,
    GpxStoreIn,
    GpxTokenOut,
    FriendItemOut,
    FriendRequestIn,
    FriendRequestItemOut,
    FriendsOverviewOut,
    FriendStatsOut,
    GeoResultOut,
    MyPlannedRidesOut,
    PlannedRideCreateIn,
    PlannedRideOut,
    GoldGrantIn,
    HistoryOut,
    LoginIn,
    PasswordChangeIn,
    PasswordResetConfirmIn,
    PasswordResetIn,
    PoiCreateIn,
    PoiOut,
    ProfileIn,
    QuestsOut,
    RecapOut,
    RegisterIn,
    RideOut,
    RideRewardOut,
    RouteSuggestIn,
    RouteSuggestOut,
    RouteToIn,
    RouteToOut,
    RpeIn,
    SendFriendRequestOut,
    StatsVisibilityIn,
    StatsVisibilityOut,
    StatusOut,
    TempPasswordOut,
    TrackOut,
    UsernameRecoveryIn,
    UserOut,
    VersionOut,
    WeatherBackfillOut,
)
from .security import (
    generate_temp_password,
    hash_password,
    hash_token,
    new_session_token,
    verify_password,
)
from ..version import version_info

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


def _now_utc() -> datetime:
    """Naives UTC — dieselbe Konvention wie rides.start_time (models.py)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


@router.get("/version", response_model=VersionOut)
def get_version() -> dict[str, str]:
    """Welcher Commit + Build läuft hier? (§21) Öffentlich, ohne Anmeldung —
    reine Betriebs-Metadaten, genau das, was beim Deploy-Debugging fehlte."""
    return version_info()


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


#: Größte akzeptierte Upload-Datei [Bytes].
#:
#: Gemessen, nicht geraten: Eine echte 724-KB-Komoot-GPX (5445 Punkte) belegt
#: beim Parsen ~14 MB — Faktor ~20 zwischen Datei und Arbeitsspeicher. Der Pi 3
#: B+ hat 1 GB RAM für Backend und nginx zusammen; nginx' bisheriges
#: `client_max_body_size 32m` entspräche also ~630 MB Spitze und risse den
#: Stack mit — ganz ohne Angreifer, eine lange Tour würde reichen.
#:
#: 16 MB sind bei ~136 Byte je Trackpunkt rund 32 Stunden 1-Hz-Aufzeichnung,
#: also jede reale Einzelfahrt bis weit ins Ultra-Format hinein (die größte
#: echte Datei im Projekt: 724 KB). Spitze dabei ~320 MB: eng, aber überlebbar.
#: nginx deckelt denselben Wert an der Kante — dort kostet die Ablehnung nichts,
#: weil der Körper gar nicht erst bis Python durchkommt. Die Grenze hier gilt
#: für den Dev-Server und jeden Weg, der nginx nicht durchläuft.
MAX_UPLOAD_BYTES = 16 * 1024 * 1024

_UPLOAD_CHUNK_BYTES = 1024 * 1024


async def _read_limited(file: UploadFile) -> bytes:
    """Liest die hochgeladene Datei, bricht oberhalb von MAX_UPLOAD_BYTES ab.

    Stückweise statt `await file.read()` am Stück: Sonst läge die Datei
    vollständig im Speicher, bevor die Grenze überhaupt geprüft werden könnte.
    """
    chunks: list[bytes] = []
    total = 0
    while chunk := await file.read(_UPLOAD_CHUNK_BYTES):
        total += len(chunk)
        if total > MAX_UPLOAD_BYTES:
            raise _api_error(
                413,
                "file_too_large",
                (
                    f"Die Datei ist größer als {MAX_UPLOAD_BYTES // 1024 // 1024} MB. "
                    "Das reicht für jede reale Ausfahrt — sieht die Datei richtig "
                    "aus, exportiere sie bitte als einzelne Fahrt statt als "
                    "gesammelte Historie."
                ),
                mb=MAX_UPLOAD_BYTES // 1024 // 1024,
            )
        chunks.append(chunk)
    return b"".join(chunks)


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


@router.get("/me/export")
def export_my_data(
    request: Request,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> FileResponse:
    """Alle eigenen Daten als ZIP herunterladen (Art. 15/20 DSGVO): JSON mit
    Konto, Rädern, Fahrten samt Tracks, Freundschaften, Ausfahrten, Entdeckungen
    plus die eigenen Trophäen-Fotos. Über eine Temp-Datei statt im RAM — Tracks
    können groß werden, der Pi hat 1 GB."""
    tmp = tempfile.NamedTemporaryFile(prefix="sq-export-", suffix=".zip", delete=False)
    try:
        with tmp:
            write_export_zip(session, user, request.app.state.photos_dir, tmp)
    except Exception:
        Path(tmp.name).unlink(missing_ok=True)
        raise
    stamp = _now_utc().strftime("%Y-%m-%d")
    return FileResponse(
        tmp.name,
        media_type="application/zip",
        filename=f"saddlequest-export-{stamp}.zip",
        background=BackgroundTask(Path(tmp.name).unlink, missing_ok=True),
    )


def _apply_consent(
    user: User, accept_terms: bool, health_consent: bool, age_confirmed: bool, now: datetime
) -> bool:
    """Setzt die Zustimmungs-Felder, wenn ALLE drei Häkchen gesetzt sind
    (Nutzungsbedingungen + Datenschutz, Gesundheitsdaten nach Art. 9 DSGVO,
    Mindestalter 16 bzw. Zustimmung der Eltern). Sonst bleibt alles unverändert."""
    if not (accept_terms and health_consent and age_confirmed):
        return False
    user.terms_accepted_at = now
    user.terms_version = TERMS_VERSION
    user.health_consent_at = now
    return True


@router.post("/me/consent", response_model=UserOut)
def give_consent(
    payload: ConsentIn,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> User:
    """Zustimmung zur aktuellen Fassung der Rechtstexte nachholen (Bestandskonten
    oder nach einer neuen Fassung). Alle drei Häkchen sind Pflicht, sonst 422."""
    if not _apply_consent(
        user, payload.accept_terms, payload.health_consent, payload.age_confirmed, _now_utc()
    ):
        raise _api_error(
            422, "consent_incomplete", "Bitte alle drei Punkte bestätigen."
        )
    session.commit()
    session.refresh(user)
    return user


@router.post("/me/tutorial-seen", response_model=UserOut)
def mark_tutorial_seen(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> User:
    """Merkt, dass der Nutzer das Willkommens-Tutorial gesehen hat.

    Danach zeigt das Frontend es nicht mehr von selbst (nur noch auf Wunsch über
    die Einstellungen). Idempotent — erneutes Aufrufen schadet nicht."""
    if not user.tutorial_seen:
        user.tutorial_seen = True
        session.commit()
        session.refresh(user)
    return user


@router.patch("/me/focus", response_model=UserOut)
def set_focus(
    payload: FocusIn,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> User:
    """Fokus-Deklaration (§12): lenkt die Quest-Auswahl, nie das Auto-Skilling."""
    user.focus = payload.focus.value if payload.focus else None
    session.commit()
    session.refresh(user)
    return user


@router.put("/me/availability", response_model=AvailabilityOut)
def set_availability(
    payload: AvailabilityIn,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    """Wöchentliche Verfügbarkeit setzen (§9) — 7 Flags Mo…So. Lenkt die
    „bester Fahrtag"-Empfehlung, nicht die eigentliche Quest-Auswahl."""
    user.availability = [bool(x) for x in payload.days]
    session.commit()
    return {"days": user.availability}


@router.put("/me/calendar", response_model=CalendarOut)
def connect_calendar(
    payload: CalendarIn,
    request: Request,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    """Kalender per ICS-Adresse verbinden (§9). Die Adresse wird sofort geprüft
    (abrufbar + lesbar), damit „verbunden" ehrlich ist; ein Fehler kommt als 400
    mit Klartext zurück. Die geheime URL selbst gibt der Server nie wieder her."""
    try:
        services.connect_calendar(
            session, user, payload.ics_url, request.app.state.osm_cache_dir
        )
    except CalendarError as err:
        raise _api_error(400, "detail", str(err)) from err
    return {"connected": True}


@router.delete("/me/calendar", response_model=CalendarOut)
def disconnect_calendar(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    """Kalender trennen (§9) — die Empfehlung ignoriert Termine wieder."""
    services.disconnect_calendar(session, user)
    return {"connected": False}


@router.patch("/me/profile", response_model=UserOut)
def update_profile(
    payload: ProfileIn,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> User:
    """Fahrer-Angaben ändern (§16). Radtyp/Gewicht/E-Bike liegen seit dem Stall
    (§13) je Rad — die ändert man über /me/bikes.

    Kein Neuberechnen alter Fahrten: deren Watt sind beim Upload eingefroren
    (§8). Fahrergewicht wirkt ab der nächsten Fahrt; Geschlecht/Geburtsjahr
    stufen sofort neu ein (Age-Grading, §6). Siehe ProfileIn.

    Gewichts-Check-in (§16, core/checkin.py): JEDES Speichern hier gilt als
    Bestätigung ("ja, stimmt noch" zählt genauso wie eine geänderte Zahl) —
    der Zeitstempel wird darum immer aktualisiert. War die Bestätigung fällig,
    gibt es einmalig den Gold-Bonus; die Fälligkeit wird VOR dem Überschreiben
    geprüft, damit der nächste Bonus frühestens nach einem vollen Intervall
    wieder möglich ist (kein Spam durch wiederholtes Speichern)."""
    if weight_checkin_due(user.rider_weight_updated_at, _now_utc()):
        user.gold = (user.gold or 0) + WEIGHT_CHECKIN_BONUS_GOLD
    user.rider_weight_kg = payload.rider_weight_kg
    user.rider_weight_updated_at = _now_utc()
    user.sex = payload.sex.value
    user.birth_year = payload.birth_year
    session.commit()
    session.refresh(user)
    return user


# --- Der Stall (§13): mehrere Räder je Nutzer, je Fahrt wählbar ----------------


@router.get("/me/bikes", response_model=list[BikeOut])
def list_bikes(user: User = Depends(get_current_user)) -> list:
    """Alle Räder im Stall (§13), Standard-Rad zuerst, archivierte zuletzt."""
    return sorted(
        user.bikes, key=lambda b: (b.archived, not b.is_default, b.id)
    )


@router.post("/me/bikes", response_model=BikeOut, status_code=201)
def create_bike(
    payload: BikeIn,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> Bike:
    """Ein Rad in den Stall stellen (§13). Das erste Rad wird automatisch Standard."""
    bike = services.add_bike(
        session,
        user,
        name=payload.name,
        bike_type=payload.bike_type.value,
        bike_weight_kg=payload.bike_weight_kg,
        is_ebike=payload.is_ebike,
        now=_now_utc(),
    )
    session.commit()
    session.refresh(bike)
    return bike


@router.patch("/me/bikes/{bike_id}", response_model=BikeOut)
def update_bike(
    bike_id: int,
    payload: BikeUpdateIn,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> Bike:
    """Ein Rad ändern (§13). Wirkt nur nach vorne (§8); `is_default` macht es zum
    Standard-Rad (die anderen verlieren es)."""
    try:
        bike = services.update_bike(
            session,
            user,
            bike_id,
            name=payload.name,
            bike_type=payload.bike_type.value,
            bike_weight_kg=payload.bike_weight_kg,
            is_ebike=payload.is_ebike,
            is_default=payload.is_default,
        )
    except services.BikeNotFoundError as err:
        raise _api_error(404, "bike_not_found", str(err), id=bike_id) from err
    return bike


@router.delete("/me/bikes/{bike_id}", status_code=204)
def delete_bike(
    bike_id: int,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> None:
    """Ein Rad aus dem Stall nehmen (§13) — sanft archiviert, alte Fahrten behalten
    ihre Zuordnung. Das letzte aktive Rad bleibt (409)."""
    try:
        services.archive_bike(session, user, bike_id)
    except services.BikeNotFoundError as err:
        raise _api_error(404, "bike_not_found", str(err), id=bike_id) from err
    except services.LastBikeError as err:
        raise _api_error(409, "last_bike", str(err)) from err


@router.patch("/me/email", response_model=UserOut)
def update_email(
    payload: EmailChangeIn,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> User:
    """E-Mail ändern. Eindeutig wie bei der Registrierung — die eigene Adresse
    erneut zu setzen ist erlaubt (idempotent). Kollision -> 409.

    Eine ECHTE Änderung setzt die Bestätigung zurück und verschickt einen
    neuen Verifizierungs-Link an die neue Adresse (§17) — die alte Bestätigung
    bewies nur den Besitz der alten Adresse, nicht der neuen.

    Verlangt das aktuelle Passwort (403 sonst, wie /me/password): Die Adresse
    ist der Schlüssel zu „Passwort vergessen" — wer sie ändern kann, kann das
    Konto übernehmen."""
    if user.password_hash is None or not verify_password(
        payload.current_password, user.password_hash
    ):
        raise _api_error(403, "wrong_password", "Das aktuelle Passwort stimmt nicht.")
    taken = (
        session.execute(
            select(User).where(User.email == payload.email, User.id != user.id)
        )
        .scalars()
        .first()
    )
    if taken is not None:
        raise _api_error(409, "email_taken", "Diese E-Mail-Adresse ist bereits vergeben.")
    changed = payload.email != user.email
    user.email = payload.email
    if changed:
        user.email_verified_at = None
    session.commit()
    session.refresh(user)
    if changed:
        token = _create_email_verification_token(session, user, _now_utc())
        _send_verification_mail(user, token)
    return user


@router.patch("/me/password", status_code=204)
def update_password(
    payload: PasswordChangeIn,
    user: User = Depends(get_current_user),
    sq_session: str | None = Cookie(default=None),
    session: Session = Depends(get_session),
) -> None:
    """Passwort ändern — nur mit korrektem alten Passwort (403 sonst).

    Die laufende Sitzung bleibt gültig; das ist die, von der aus geändert wird.
    ALLE ANDEREN Sitzungen fliegen raus (_revoke_sessions): Wer sein Passwort
    ändert, tut das oft, weil jemand anderes es kennt — dessen Sitzung darf
    dann nicht bis zu 30 Tage weiterlaufen. Offene Reset-Links verfallen aus
    demselben Grund."""
    if user.password_hash is None or not verify_password(
        payload.current_password, user.password_hash
    ):
        # 403, nicht 401: die Sitzung IST authentifiziert — es fehlt die
        # Bestätigung fürs Passwort-Ändern, nicht die Anmeldung.
        raise _api_error(403, "wrong_password", "Das aktuelle Passwort stimmt nicht.")
    user.password_hash = hash_password(payload.new_password)
    _revoke_sessions(session, user, keep_token=sq_session)
    session.commit()


#: Höchstens EINE Fahrt wird gleichzeitig verarbeitet. Eine 16-MB-GPX belegt
#: beim Parsen bis zu ~320 MB (MAX_UPLOAD_BYTES) — zwei parallel rissen den
#: 1-GB-Pi. Solange der Upload den Event-Loop blockierte, war das ungewollt
#: garantiert; seit er im Threadpool läuft, sorgt dieses Semaphor dafür.
#: Ein threading-Semaphor (kein anyio-Limiter): unabhängig vom Event-Loop, und
#: ein wartender Upload belegt nur einen Threadpool-Platz, nicht den Loop.
_UPLOAD_PROCESSING = threading.BoundedSemaphore(1)


@router.post("/me/rides", response_model=RideOut, status_code=201)
async def upload_ride(
    file: UploadFile,
    request: Request,
    use_osm: bool = True,
    use_weather: bool = False,
    bike_id: int | None = None,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> Ride:
    """Fahrt hochladen. Nur das Einlesen der Datei ist async; Parsen, Physik und
    die Netz-Abfragen (Overpass, Höhe, Wetter — je bis zu 20 s) laufen im
    Threadpool. Direkt im async-Handler blockierten sie den einzigen Event-Loop:
    Während eines Uploads hätte die App für ALLE Nutzer nicht geantwortet."""
    data = await _read_limited(file)
    return await run_in_threadpool(
        _process_and_store_upload,
        session,
        user,
        filename=file.filename or "",
        data=data,
        use_osm=use_osm,
        use_weather=use_weather,
        bike_id=bike_id,
        osm_cache_dir=request.app.state.osm_cache_dir,
    )


def _process_and_store_upload(
    session: Session,
    user: User,
    *,
    filename: str,
    data: bytes,
    use_osm: bool,
    use_weather: bool,
    bike_id: int | None,
    osm_cache_dir: Path,
) -> Ride:
    """Synchroner Teil von upload_ride — läuft im Threadpool (s. dort)."""
    # Welches Rad (§13)? Die gewählte ID, sonst das Standard-Rad. Es entscheidet
    # Physik (Crr/CdA, Masse) und ob Watt unterdrückt werden (E-Bike).
    bike = services.resolve_upload_bike(user, bike_id)
    try:
        with _UPLOAD_PROCESSING:
            ride = services.process_upload(
                user,
                filename=filename,
                data=data,
                use_osm=use_osm,
                osm_cache_dir=osm_cache_dir,
                use_weather=use_weather,
                bike=bike,
            )
    except services.DuplicateRideError as err:
        # 409, nicht 422: die Datei ist nicht kaputt, sie ist nur nicht neu (§15.1).
        raise _api_error(409, "detail", str(err)) from err
    except services.NonCyclingActivityError as err:
        # 422, nicht 409: die Datei ist neu und wohlgeformt — sie ist bloß keine
        # Radfahrt (§3). Kein Zustandskonflikt, sondern falscher Inhalt.
        raise _api_error(422, "detail", str(err)) from err
    except services.ImplausibleRideError as err:
        # 422: unmöglich schneller Brutto-Schnitt — kaputte/fehlskalierte Datei
        # oder ein Fahrzeug-Track. Übersetzbar über den Code + km/h-Zahlen.
        raise _api_error(
            422,
            "implausible_speed",
            str(err),
            avg=round(err.avg_kmh),
            max=round(err.max_kmh),
        ) from err
    except ValueError as err:
        raise _api_error(422, "detail", str(err)) from err
    session.add(ride)
    session.commit()
    session.refresh(ride)
    return ride


@router.patch("/me/rides/{ride_id}/rpe", response_model=RideOut)
def set_ride_rpe(
    ride_id: int,
    payload: RpeIn,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> Ride:
    """„Wie hart war das?" (§8) — nachträglich änderbar, falls man sich vertippt."""
    ride = session.get(Ride, ride_id)
    if ride is None or ride.user_id != user.id:
        raise _api_error(404, "ride_not_found", f"Fahrt {ride_id} nicht gefunden", id=ride_id)
    ride.rpe = payload.rpe
    session.commit()
    session.refresh(ride)
    return ride


@router.get("/me/rides", response_model=list[RideOut])
def list_rides(user: User = Depends(get_current_user)) -> list[Ride]:
    return sorted(user.rides, key=lambda r: r.start_time)


@router.get("/me/rides/{ride_id}/reward", response_model=RideRewardOut)
def get_ride_reward(
    ride_id: int,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    """Belohnungs-Karte einer Fahrt (§8/§9): XP verdient + Mana verbraucht.

    Macht den ehrlichen Tradeoff nach der Fahrt sichtbar (intensiver = mehr XP,
    aber mehr Mana weg), ohne das Scoring zu ändern. Das Frontend ruft das direkt
    nach dem Upload/der Aufzeichnung mit der frischen Fahrt-ID auf."""
    ride = session.get(Ride, ride_id)
    if ride is None or ride.user_id != user.id:
        raise _api_error(404, "ride_not_found", f"Fahrt {ride_id} nicht gefunden", id=ride_id)
    return services.ride_reward(user, ride)


@router.get("/me/rides/{ride_id}/track", response_model=TrackOut)
def get_ride_track(
    ride_id: int,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    """Verdichtete Zeitreihe einer Fahrt (Karte + Kurven, §3).

    Eigener Endpoint statt Teil von RideOut: Der Track ist das größte Feld einer
    Fahrt, und `list_rides` soll ihn nicht mitschleppen — die Detailansicht holt
    ihn gezielt je Fahrt. 404 bei fremder/unbekannter id (verrät nicht, welche
    ids existieren, §15). Bestandsfahrten ohne gespeicherten Track antworten
    freundlich mit available=false statt 404 — sie existieren ja, nur ihre
    Punkte nicht mehr."""
    ride = session.get(Ride, ride_id)
    if ride is None or ride.user_id != user.id:
        raise _api_error(404, "ride_not_found", f"Fahrt {ride_id} nicht gefunden", id=ride_id)
    if ride.track is None or not ride.track.data:
        return {"available": False, "point_count": 0}
    data = ride.track.data
    return {"available": True, "point_count": len(data.get("t", [])), **data}


#: Wie lange der BROWSER eine Kachel behalten darf [s] — eine Woche. Reduziert
#: die Anfragen an den Pi (und damit an OSM) auf ein Minimum: Beim erneuten
#: Ansehen derselben Fahrt kommt gar kein Request mehr.
_TILE_BROWSER_MAX_AGE_S = 7 * 24 * 3600


@router.get("/tiles/{z}/{x}/{y}.png")
def get_tile(
    z: int,
    x: int,
    y: int,
    request: Request,
    user: User = Depends(get_current_user),
) -> Response:
    """OSM-Kachel über den eigenen Server (§15) — statt direkt aus dem Browser.

    So sieht kein Dritter am Kachel-Ausschnitt, wo der Nutzer fährt; die Route
    selbst verlässt die Website ohnehin nie. Der Pi cacht jede Kachel auf Platte
    (adapters/tiles), der Browser zusätzlich per Cache-Control.

    Anmeldung erforderlich (get_current_user): Die Karte gibt es nur für die
    eigene Fahrt, und ein offener Kachel-Proxy wäre eine Einladung, ihn als
    fremde Weiterleitung zu missbrauchen. Leaflet lädt die Kacheln als
    <img> derselben Origin — das Session-Cookie geht automatisch mit.
    """
    if not valid_tile(z, x, y):
        raise _api_error(400, "invalid_tile_coords", "Ungültige Kachel-Koordinaten.")
    try:
        data = fetch_tile(z, x, y, request.app.state.tile_cache_dir)
    except TileError as err:
        # 502: OSM war nicht erreichbar. Leaflet zeigt an der Stelle eine leere
        # Kachel, statt die ganze Karte abbrechen zu lassen.
        raise _api_error(502, "tile_unavailable", "Kachel nicht verfügbar.") from err
    return Response(
        content=data,
        media_type="image/png",
        headers={"Cache-Control": f"public, max-age={_TILE_BROWSER_MAX_AGE_S}"},
    )


@router.get("/me/status", response_model=StatusOut)
def get_status(user: User = Depends(get_current_user)) -> dict:
    return services.user_status(user)


@router.get("/me/history", response_model=HistoryOut)
def get_history(
    span: HistorySpan = HistorySpan.MONTHS,
    user: User = Depends(get_current_user),
) -> dict:
    """„Wie habe ich mich entwickelt?" — der Spiegel als Zeitreihe (§3/§5)."""
    return services.user_history(user, span)


@router.get("/me/quests/today", response_model=QuestsOut)
def get_quests_today(
    request: Request,
    lat: float | None = None,
    lon: float | None = None,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    """„Was soll ich heute tun?" — die tägliche Coaching-Entscheidung (§9).

    Optionale `lat`/`lon`: der aktuelle Standort (GPS-Knopf „ich fahre HIER"),
    für den Gelände + Wetter gelten. Ohne sie nimmt der Server den letzten
    Fahrort. Der Trainingsstand (Form/Mana) bleibt davon unberührt. Die Session
    erlaubt der Kampagne (§10 Typ 3), ihren Fortschritt hier fortzuschreiben."""
    location = (lat, lon) if lat is not None and lon is not None else None
    quests = services.user_quests(
        user, location=location, cache_dir=request.app.state.osm_cache_dir, session=session
    )
    # Inklusive der i18n-Schlüssel + params (Block B): Ohne sie fiele das Frontend
    # für Tages- und Erkundungs-Quest auf die deutsche Prosa zurück — sie wären in
    # anderen Sprachen unübersetzt (die *_key-Felder fehlten hier früher).
    quest_fields = (
        "title", "narrative", "workout", "duration_min", "intervals", "reason",
        "title_key", "narrative_key", "workout_key", "reason_key", "params",
    )

    def _flatten(quest) -> dict:
        return {**{f: getattr(quest, f) for f in quest_fields}, "quest_type": quest.quest_type.value}

    quests["daily"] = _flatten(quests["daily"])
    if quests.get("exploration") is not None:
        quests["exploration"]["quest"] = _flatten(quests["exploration"]["quest"])
    return quests


# --- Kampagnen / Story-Bögen (§10 Typ 3) ------------------------------------


@router.get("/me/campaigns", response_model=CampaignsOverviewOut)
def get_campaigns(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    """Kampagnen-Übersicht: aktiver Stand (wird hier fortgeschrieben), Katalog,
    Vorschlag und Chronik (§10 Typ 3)."""
    return services.campaigns_overview(session, user)


@router.get("/me/recap", response_model=RecapOut)
def get_recap(
    year: int | None = None,
    month: int | None = None,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    """Monats-Rückblick (§11, „Wrapped"): der Monat in ehrlichen Zahlen. Ohne
    year/month der jüngste Monat mit Fahrten; jede Antwort trägt die wählbaren
    Monate mit."""
    return services.user_recap(session, user, year, month)


@router.put("/me/campaigns/active", response_model=CampaignsOverviewOut)
def start_campaign(
    payload: CampaignStartIn,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    """Kampagne starten oder wechseln. Ein Wechsel VERWIRFT den Fortschritt der
    laufenden Kampagne — das Frontend warnt davor (§10 Typ 3)."""
    try:
        services.start_campaign(session, user, payload.campaign_id)
    except ValueError as err:
        raise _api_error(422, "detail", str(err)) from err
    return services.campaigns_overview(session, user)


@router.delete("/me/campaigns/active", response_model=CampaignsOverviewOut)
def abandon_campaign(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    """Laufende Kampagne abbrechen — Fortschritt verfällt, kein Chronik-Eintrag."""
    services.abandon_campaign(session, user)
    return services.campaigns_overview(session, user)


# --- POI-Erkundung / Entdecker-Karte (§10.1) --------------------------------

_PHOTO_EXTS = frozenset({".jpg", ".jpeg", ".png", ".webp"})


def _poi_out(poi: Poi, discovered: bool, has_photo: bool) -> PoiOut:
    """DB-POI -> API-Sicht des Nutzers. Fog of War: Name nur, wenn entdeckt (oder
    selbst angelegt — den eigenen Punkt kennt man ohnehin)."""
    reveal = discovered or poi.source == "custom"
    return PoiOut(
        id=poi.id,
        source=poi.source,
        category=poi.category,
        latitude_deg=poi.latitude_deg,
        longitude_deg=poi.longitude_deg,
        discovered=discovered,
        name=poi.name if reveal else None,
        has_photo=has_photo,
    )


def _photo_ext(photo: UploadFile) -> str:
    """Sichere Dateiendung aus Content-Type/Name — Default .jpg (Handy-Standard)."""
    content_type = (photo.content_type or "").lower()
    if "png" in content_type:
        return ".png"
    if "webp" in content_type:
        return ".webp"
    if "jpeg" in content_type or "jpg" in content_type:
        return ".jpg"
    suffix = Path(photo.filename or "").suffix.lower()
    return suffix if suffix in _PHOTO_EXTS else ".jpg"


@router.get("/me/pois", response_model=list[PoiOut])
def list_pois(
    request: Request,
    south: float,
    west: float,
    north: float,
    east: float,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> list[PoiOut]:
    """POIs im Kartenausschnitt (§10.1) — lädt fehlende Kacheln aus OSM nach.

    Fog of War: unentdeckte OSM-Punkte kommen ohne Namen (nur Ort + Kategorie);
    der Name wird erst mit der Entdeckung enthüllt.
    """
    if north < south or east < west:
        raise _api_error(
            422, "invalid_bbox", "Ungültiger Kartenausschnitt (Nord<Süd oder Ost<West)."
        )
    pois, discovered = services.pois_in_bbox(
        session, user, south, west, north, east, request.app.state.osm_cache_dir
    )
    session.commit()  # aus OSM nachgeladene POIs festschreiben
    return [_poi_out(p, p.id in discovered, has_photo=False) for p in pois]


@router.post("/me/pois", response_model=PoiOut, status_code=201)
def create_poi(
    payload: PoiCreateIn,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> PoiOut:
    """Einen eigenen POI ergänzen (§10.1, hybride Quelle)."""
    poi = Poi(
        source="custom",
        category=payload.category,
        name=payload.name,
        latitude_deg=payload.latitude_deg,
        longitude_deg=payload.longitude_deg,
        created_by_user_id=user.id,
        created_at=datetime.now(timezone.utc).replace(tzinfo=None),
    )
    session.add(poi)
    session.commit()
    session.refresh(poi)
    return _poi_out(poi, discovered=False, has_photo=False)


@router.post("/me/pois/{poi_id}/discover", response_model=DiscoveryResultOut)
async def discover_poi(
    poi_id: int,
    request: Request,
    lat: float = Form(...),
    lon: float = Form(...),
    accuracy: float | None = Form(default=None),
    photo: UploadFile | None = File(default=None),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> DiscoveryResultOut:
    """Live-Check-in (§10.1): Der Server prüft die Nähe selbst und speichert bei
    Erfolg Entdeckung + Trophäen-Foto. Zu weit weg / zu ungenau → within=false."""
    photo_bytes: bytes | None = None
    photo_ext = ""
    if photo is not None:
        photo_bytes = await _read_limited(photo)
        photo_ext = _photo_ext(photo)
    # DB-Zugriffe und das Schreiben des Fotos sind synchron — im Threadpool,
    # damit sie den Event-Loop (und damit alle anderen Anfragen) nicht anhalten.
    return await run_in_threadpool(
        _discover_poi_sync,
        session,
        user,
        poi_id,
        lat,
        lon,
        accuracy,
        photo_bytes,
        photo_ext,
        request.app.state.photos_dir,
    )


def _discover_poi_sync(
    session: Session,
    user: User,
    poi_id: int,
    lat: float,
    lon: float,
    accuracy: float | None,
    photo_bytes: bytes | None,
    photo_ext: str,
    photos_dir: Path,
) -> DiscoveryResultOut:
    """Synchroner Teil von discover_poi — läuft im Threadpool (s. dort)."""
    outcome = services.discover_poi(
        session,
        user,
        poi_id,
        lat,
        lon,
        accuracy,
        photo_bytes,
        photo_ext,
        photos_dir,
    )
    if outcome is None:
        raise _api_error(404, "poi_not_found", f"POI {poi_id} nicht gefunden.", id=poi_id)
    session.commit()
    within = outcome.reason in ("ok", "already")
    has_photo = bool(outcome.discovery is not None and outcome.discovery.photo_ref)
    return DiscoveryResultOut(
        within=within,
        reason=outcome.reason,
        distance_m=round(outcome.distance_m, 1),
        poi=_poi_out(outcome.poi, discovered=within, has_photo=has_photo),
    )


@router.get("/me/pois/{poi_id}/photo")
def get_poi_photo(
    poi_id: int,
    request: Request,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> FileResponse:
    """Das eigene Trophäen-Foto zu einem entdeckten POI (§10.1)."""
    discovery = session.scalar(
        select(PoiDiscovery).where(
            PoiDiscovery.user_id == user.id, PoiDiscovery.poi_id == poi_id
        )
    )
    if discovery is None or not discovery.photo_ref:
        raise _api_error(404, "no_photo", "Kein Foto zu dieser Entdeckung.")
    path = Path(request.app.state.photos_dir) / discovery.photo_ref
    if not path.exists():
        raise _api_error(404, "photo_missing", "Foto-Datei fehlt.")
    return FileResponse(path)


# --- Erkundungs-Felder / graue Karte (§10.1) --------------------------------


@router.get("/me/areas", response_model=AreasOut)
def list_areas(
    south: float,
    west: float,
    north: float,
    east: float,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> AreasOut:
    """Aufgedeckte Felder im Kartenausschnitt (§10.1) — auf die Box eingegrenzt,
    damit nicht die ganze Historie mitkommt. Das Frontend legt Grau über den
    Rest."""
    if north < south or east < west:
        raise _api_error(
            422, "invalid_bbox", "Ungültiger Kartenausschnitt (Nord<Süd oder Ost<West)."
        )
    # Selbstheilende Nach-Befüllung aus den gespeicherten Tracks. Zwei Gründe:
    #   * Fahrten von VOR §10.1 füllten explored_areas nie (der Upload-Pfad kannte
    #     das Feld noch nicht).
    #   * Ältere Befüllungen nutzten reines „Punkt-in-Feld" auf den VERDICHTETEN
    #     Tracks (wenige Hundert Punkte) — das ließ auf langen Geraden Lücken
    #     zwischen zwei aufgedeckten Feldern (Treppen-Effekt).
    # tiles_covering_path interpoliert die Segmente und deckt jede DURCHQUERTE
    # Kachel auf. Wir vereinigen mit dem Bestand und schreiben nur, wenn dabei
    # neue Felder hinzukommen — konvergiert (danach reiner Read, kein Commit).
    healed: set[tuple[int, int]] = set()
    for ride in user.rides:
        data = ride.track.data if ride.track else None
        if not data:
            continue
        coords = list(zip(data.get("lat") or [], data.get("lon") or []))
        if coords:
            healed |= tiles_covering_path(coords)
    if healed:
        bekannt = {tuple(t) for t in (user.explored_areas or [])}
        vereint = bekannt | healed
        if vereint != bekannt:
            user.explored_areas = sorted(list(t) for t in vereint)
            session.commit()
    x_min, y_min, x_max, y_max = tiles_in_bbox(south, west, north, east)
    tiles = [
        (x, y)
        for x, y in (tuple(t) for t in (user.explored_areas or []))
        if x_min <= x <= x_max and y_min <= y <= y_max
    ]
    return AreasOut(
        zoom=AREA_TILE_ZOOM, tiles=tiles, total=len(user.explored_areas or [])
    )


@router.post("/me/routes/suggest", response_model=RouteSuggestOut)
def suggest_route(
    payload: RouteSuggestIn,
    request: Request,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> RouteSuggestOut:
    """Automatische Quest-Route ab dem Standort vorschlagen (§10.2).

    Feature ist aus, solange SADDLEQUEST_BROUTER_URL leer ist → 503 (das Frontend
    blendet den Vorschlag dann aus). Sonst: Ziel-Distanz aus dem Ø-Tempo, POIs als
    Zwischenziele, BRouter macht die wege-folgende Rundtour + GPX.
    """
    brouter_url = os.environ.get("SADDLEQUEST_BROUTER_URL", "").strip()
    if not brouter_url:
        raise _api_error(
            503,
            "route_engine_off",
            "Routen-Vorschläge sind derzeit nicht verfügbar (Routing-Engine nicht konfiguriert).",
        )
    try:
        result = services.suggest_quest_route(
            session,
            user,
            start_lat=payload.start_lat,
            start_lon=payload.start_lon,
            minutes=payload.minutes,
            target_km=payload.target_km,
            intensity=payload.intensity,
            osm_cache_dir=request.app.state.osm_cache_dir,
            brouter_url=brouter_url,
        )
    except ValueError as err:
        raise _api_error(422, "route_target_invalid", str(err))
    except BrouterError as err:
        raise _api_error(
            502, "route_engine_error", f"Route konnte nicht berechnet werden: {err}"
        )
    return RouteSuggestOut(**result)


@router.get("/me/geocode", response_model=list[GeoResultOut])
def geocode_search(
    request: Request,
    q: str,
    lat: float | None = None,
    lon: float | None = None,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> list[GeoResultOut]:
    """Ortssuche für die Navigation (§10.2): Text → Kandidaten mit Koordinaten.

    ``lat``/``lon`` (grob) biasen die Treffer in die Nähe. Leerer Text → leere
    Liste. Anmeldepflichtig, damit die Suche nicht offen als Geocoding-Proxy dient.
    """
    near = (lat, lon) if lat is not None and lon is not None else None
    try:
        results = geocode(q, request.app.state.osm_cache_dir, near=near)
    except NominatimError as err:
        raise _api_error(502, "geocode_error", f"Ortssuche fehlgeschlagen: {err}")
    return [GeoResultOut(name=r.name, label=r.label, lat=r.lat, lon=r.lon) for r in results]


@router.post("/me/routes/to", response_model=RouteToOut)
def route_to(
    payload: RouteToIn,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> RouteToOut:
    """Navigations-Route von Start zum gewählten Ziel (§10.2). BRouter macht A→B.

    Feature aus (leere SADDLEQUEST_BROUTER_URL) → 503.
    """
    brouter_url = os.environ.get("SADDLEQUEST_BROUTER_URL", "").strip()
    if not brouter_url:
        raise _api_error(
            503,
            "route_engine_off",
            "Routen sind derzeit nicht verfügbar (Routing-Engine nicht konfiguriert).",
        )
    try:
        result = services.route_between(
            start_lat=payload.start_lat,
            start_lon=payload.start_lon,
            dest_lat=payload.dest_lat,
            dest_lon=payload.dest_lon,
            brouter_url=brouter_url,
            dest_name=payload.dest_name,
        )
    except BrouterError as err:
        raise _api_error(
            502, "route_engine_error", f"Route konnte nicht berechnet werden: {err}"
        )
    return RouteToOut(**result)


# --- In-App-Updater (Android-Stufe 3) ----------------------------------------
# Das Repo ist privat → die App darf die GitHub-API nicht selbst abfragen (kein
# Token in die APK). Also fragt die App hier den Pi; der Pi holt Release-Info und
# APK server-seitig mit SADDLEQUEST_GITHUB_TOKEN. Der Download läuft über einen
# kurzlebigen Token, weil ihn die App im SYSTEM-Browser öffnet (dort gibt es das
# Session-Cookie der App nicht) — Android lädt die APK und bietet die Installation
# an. Die Tokens liegen im Prozessspeicher (app.state.apk_tokens); ein Neustart
# verwirft sie, was folgenlos ist (der Link wird binnen Sekunden benutzt).

#: Lebensdauer eines Download-Tokens [s].
_APK_TOKEN_TTL_S = 600


def _prune_apk_tokens(store: dict[str, tuple[float, str]], now: float) -> None:
    for tok in [t for t, (exp, _url) in store.items() if exp < now]:
        store.pop(tok, None)


@router.get("/me/app/update", response_model=AppUpdateOut)
def app_update(
    request: Request,
    current: str = "0.0.0",
    user: User = Depends(get_current_user),
) -> AppUpdateOut:
    """Gibt es eine neuere App-Version? (Android-Stufe 3)

    ``current`` = die im APK gebündelte Version. Feature aus (kein
    SADDLEQUEST_GITHUB_TOKEN) oder kein Release → ``available=false`` (die App
    bietet nichts an). Sonst wird die neueste Release-Version verglichen; ist sie
    höher UND hängt eine APK dran, kommt ein kurzlebiger Download-Token mit.
    """
    token = os.environ.get("SADDLEQUEST_GITHUB_TOKEN", "").strip()
    if not token:
        return AppUpdateOut(available=False)
    repo = os.environ.get("SADDLEQUEST_GITHUB_REPO", DEFAULT_REPO)
    try:
        release = fetch_latest_release(repo, token)
    except GithubReleaseError:
        # Kein Release, Netzfehler o. Ä. — still nichts anbieten, nicht scheitern.
        return AppUpdateOut(available=False)
    if release.apk is None or not is_newer(release.version, current):
        return AppUpdateOut(available=False, latest=release.version)

    store: dict[str, tuple[float, str]] = request.app.state.apk_tokens
    now = time.monotonic()
    _prune_apk_tokens(store, now)
    dl_token = secrets.token_urlsafe(24)
    store[dl_token] = (now + _APK_TOKEN_TTL_S, release.apk.api_url)
    return AppUpdateOut(
        available=True,
        latest=release.version,
        notes=release.notes,
        token=dl_token,
        apk_name=release.apk.name,
    )


@router.get("/app/download")
def app_download(request: Request, t: str) -> Response:
    """Streamt die APK der neuesten Version über den Pi (Android-Stufe 3).

    Token-authentifiziert (der System-Browser hat kein App-Cookie), nicht über das
    Session-Cookie. Der Token stammt aus ``/me/app/update`` und ist kurzlebig.
    """
    token = os.environ.get("SADDLEQUEST_GITHUB_TOKEN", "").strip()
    if not token:
        raise _api_error(404, "not_found", "Nicht gefunden.")
    store: dict[str, tuple[float, str]] = request.app.state.apk_tokens
    now = time.monotonic()
    entry = store.get(t)
    if entry is None or entry[0] < now:
        raise _api_error(
            404, "download_expired", "Download-Link abgelaufen. Bitte erneut nach Updates suchen."
        )
    _asset_exp, asset_url = entry
    try:
        data = fetch_asset_bytes(asset_url, token)
    except GithubReleaseError as err:
        raise _api_error(502, "download_failed", f"APK-Download fehlgeschlagen: {err}") from err
    return Response(
        content=data,
        media_type="application/vnd.android.package-archive",
        headers={"Content-Disposition": 'attachment; filename="saddlequest.apk"'},
    )


# --- GPX-Export über kurzlebigen Download-Link (§10.2) ------------------------
# Der GPX einer vorgeschlagenen Tour/Route wird im Client erzeugt. Im Web lädt
# ihn ein Blob-Link direkt herunter; in der nativen App klappt das nicht (der
# WebView speichert keine Blob-Downloads). Darum hinterlegt die App den GPX hier
# und öffnet die Datei über eine token-authentifizierte URL im SYSTEM-Browser
# (dort gibt es kein App-Cookie) — genau wie beim APK-Download des Updaters.

#: Lebensdauer eines GPX-Download-Tokens [s].
_GPX_TOKEN_TTL_S = 600

#: Zeichen, die im Dateinamen erlaubt sind (Rest wird zu "-").
_GPX_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def _prune_gpx_tokens(store: dict[str, tuple[float, str, str]], now: float) -> None:
    for tok in [t for t, (exp, _g, _n) in store.items() if exp < now]:
        store.pop(tok, None)


@router.post("/me/gpx", response_model=GpxTokenOut)
def store_gpx(
    payload: GpxStoreIn,
    request: Request,
    user: User = Depends(get_current_user),
) -> GpxTokenOut:
    """Einen im Client erzeugten GPX zum Abholen hinterlegen (§10.2 Export).

    Gibt einen kurzlebigen Token zurück; der System-Browser lädt die Datei dann
    über ``GET /gpx/download?t=…`` (ohne App-Cookie). Anmeldepflichtig, damit der
    Speicher nicht offen als Datei-Ablage dient."""
    store: dict[str, tuple[float, str, str]] = request.app.state.gpx_tokens
    now = time.monotonic()
    _prune_gpx_tokens(store, now)
    safe = _GPX_NAME_RE.sub("-", payload.name.strip()) or "route"
    if not safe.lower().endswith(".gpx"):
        safe += ".gpx"
    token = secrets.token_urlsafe(24)
    store[token] = (now + _GPX_TOKEN_TTL_S, payload.gpx, safe)
    return GpxTokenOut(token=token)


@router.get("/gpx/download")
def gpx_download(request: Request, t: str) -> Response:
    """Liefert einen zuvor hinterlegten GPX (§10.2). Token-authentifiziert (der
    System-Browser hat kein App-Cookie), kurzlebig. Als Datei-Download (attachment),
    damit Android „Öffnen mit …" anbietet (Komoot, Dateien, Radcomputer-App …)."""
    store: dict[str, tuple[float, str, str]] = request.app.state.gpx_tokens
    now = time.monotonic()
    entry = store.get(t)
    if entry is None or entry[0] < now:
        raise _api_error(
            404, "download_expired", "Download-Link abgelaufen. Bitte die Tour erneut exportieren."
        )
    _exp, gpx, filename = entry
    return Response(
        content=gpx,
        media_type="application/gpx+xml",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# Kein Live-„Feld aufdecken" (mehr): Felder verdient man ausschließlich durch
# echtes Fahren — beim Fahrt-Upload deckt process_upload alle vom Track
# berührten Felder auf. Das hält den Erkundungs-Fortschritt ehrlich (§3, kein
# Cheese), anders als die POIs, die man live vor Ort per Foto entdeckt.


# --- Community: Freunde (§20 Social-Layer) ----------------------------------
# Erster Community-Baustein. Privacy-first (§3): kein Nutzer-Verzeichnis — man
# findet einander NUR über den teilbaren Freundes-Code, und Freundschaft ist
# immer beidseitig gewollt (Anfrage → Bestätigung). Die Graph-Logik liegt in
# services; hier nur HTTP + das Übersetzen der Domänen-Fehler in Statuscodes.


def _friends_overview(session: Session, user: User) -> FriendsOverviewOut:
    """Bestätigte Freunde + offene Anfragen (beide Richtungen) in einer Sicht."""
    friends = [
        FriendItemOut(friendship_id=fr.id, id=other.id, name=other.name)
        for fr, other in services.list_friends(session, user)
    ]
    incoming_pairs, outgoing_pairs = services.pending_requests(session, user)
    incoming = [
        FriendRequestItemOut(
            friendship_id=fr.id, id=other.id, name=other.name, created_at=fr.created_at
        )
        for fr, other in incoming_pairs
    ]
    outgoing = [
        FriendRequestItemOut(
            friendship_id=fr.id, id=other.id, name=other.name, created_at=fr.created_at
        )
        for fr, other in outgoing_pairs
    ]
    return FriendsOverviewOut(friends=friends, incoming=incoming, outgoing=outgoing)


@router.get("/me/friend-code", response_model=FriendCodeOut)
def get_friend_code(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> FriendCodeOut:
    """Der eigene teilbare Freundes-Code (§20) — beim ersten Abruf lazy erzeugt."""
    return FriendCodeOut(code=services.ensure_friend_code(session, user))


@router.get("/me/friends", response_model=FriendsOverviewOut)
def get_friends(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> FriendsOverviewOut:
    """Die Freundes-Seite in einem Abruf (§20): Freunde + offene Anfragen."""
    return _friends_overview(session, user)


@router.post("/me/friends/requests", response_model=SendFriendRequestOut)
def send_friend_request(
    payload: FriendRequestIn,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> SendFriendRequestOut:
    """Eine Freundschaftsanfrage per Code stellen (§20).

    Freundliche Fehler statt Verräter: ungültiger Code → 422, unbekannter Code →
    404, eigener Code → 400, schon befreundet / Anfrage läuft → 409. Hatte der
    andere MIR schon geschrieben, wird sofort bestätigt (status="accepted")."""
    try:
        status, friendship = services.send_friend_request(session, user, payload.code)
    except services.FriendCodeInvalidError as err:
        raise _api_error(422, "friend_code_invalid", str(err)) from err
    except services.FriendCodeUnknownError as err:
        raise _api_error(404, "friend_code_unknown", str(err)) from err
    except services.FriendSelfError as err:
        raise _api_error(400, "friend_self", str(err)) from err
    except services.AlreadyFriendsError as err:
        raise _api_error(409, "already_friends", str(err)) from err
    except services.FriendRequestExistsError as err:
        raise _api_error(409, "friend_request_exists", str(err)) from err
    # Der Name des anderen Fahrers für die Rückmeldung — je nach Richtung.
    other = friendship.requester if friendship.requester_id != user.id else friendship.addressee
    return SendFriendRequestOut(status=status, name=other.name)


@router.post("/me/friends/requests/{friendship_id}/accept", response_model=FriendsOverviewOut)
def accept_friend_request(
    friendship_id: int,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> FriendsOverviewOut:
    """Eine eingehende Anfrage bestätigen (§20). Gibt die Seite frisch zurück."""
    try:
        services.accept_friend_request(session, user, friendship_id)
    except services.FriendRequestNotFoundError as err:
        raise _api_error(404, "friend_request_not_found", str(err), id=friendship_id) from err
    return _friends_overview(session, user)


@router.delete("/me/friends/{friendship_id}", response_model=FriendsOverviewOut)
def remove_friendship(
    friendship_id: int,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> FriendsOverviewOut:
    """Eine Beziehung entfernen (§20): Anfrage ablehnen, eigene zurückziehen oder
    Freundschaft beenden — je nachdem, in welchem Zustand die Zeile ist. Gibt die
    Seite frisch zurück."""
    try:
        services.remove_friendship(session, user, friendship_id)
    except services.FriendRequestNotFoundError as err:
        raise _api_error(404, "friend_request_not_found", str(err), id=friendship_id) from err
    return _friends_overview(session, user)


# --- Community Schritt 2: Statistik-Sichtbarkeit + Freund-Statistiken (§20) ---
# Jeder steuert selbst, was bestätigte Freunde von ihm sehen (pro Kategorie).
# Sichtbar wird immer nur, was der ANDERE freigegeben hat — nie, was der
# Betrachter sehen will.


@router.get("/me/stats-visibility", response_model=StatsVisibilityOut)
def get_stats_visibility(
    user: User = Depends(get_current_user),
) -> StatsVisibilityOut:
    """Was sehen meine Freunde? — die eigene Sichtbarkeit, vollständig aufgelöst (§20)."""
    return StatsVisibilityOut(visibility=services.get_stats_visibility(user))


@router.put("/me/stats-visibility", response_model=StatsVisibilityOut)
def set_stats_visibility(
    payload: StatsVisibilityIn,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> StatsVisibilityOut:
    """Sichtbarkeit (teil-)ändern (§20). Nur bekannte Kategorien wirken."""
    return StatsVisibilityOut(
        visibility=services.set_stats_visibility(session, user, payload.visibility)
    )


@router.get("/me/friends/{user_id}/stats", response_model=FriendStatsOut)
def get_friend_stats(
    user_id: int,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> FriendStatsOut:
    """Die Statistik eines Freundes (§20) — nur die Kategorien, die ER freigegeben
    hat. Kein Freund / unbekannt → 404 (verrät nichts, §15)."""
    try:
        data = services.friend_stats(session, user, user_id)
    except services.FriendStatsForbiddenError as err:
        raise _api_error(404, "friend_stats_forbidden", str(err), id=user_id) from err
    return FriendStatsOut(**data)


# --- Community Schritt 3: geplante gemeinsame Ausfahrten (§20) ----------------
# Treffpunkt + Termin + Zusagen. Öffentlich = über die grobe Region auffindbar,
# privat = nur eingeladene Freunde. Die Sichtbarkeits-/Zustandslogik liegt in
# services; hier nur HTTP + das Übersetzen der Domänen-Fehler in Statuscodes.


@router.post("/me/planned-rides", response_model=PlannedRideOut, status_code=201)
def create_planned_ride(
    payload: PlannedRideCreateIn,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    """Eine geplante Ausfahrt anlegen (§20). Eingeladen werden nur bestätigte
    Freunde (Fremde werden verworfen)."""
    try:
        ride = services.create_planned_ride(
            session,
            user,
            title=payload.title,
            note=payload.note,
            meetup_lat=payload.meetup_lat,
            meetup_lon=payload.meetup_lon,
            meetup_name=payload.meetup_name,
            start_time=payload.start_time,
            visibility=payload.visibility,
            distance_km=payload.distance_km,
            invite_user_ids=payload.invite_user_ids,
        )
    except services.RideValidationError as err:
        raise _api_error(422, "detail", str(err)) from err
    return services.ride_view(session, user, ride)


@router.get("/me/planned-rides", response_model=MyPlannedRidesOut)
def list_my_planned_rides(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    """Meine Ausfahrten (§20): organisiert, zugesagt, eingeladen — nur kommende."""
    return services.my_planned_rides(session, user)


@router.get("/me/planned-rides/discover", response_model=list[PlannedRideOut])
def discover_planned_rides(
    lat: float,
    lon: float,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> list[dict]:
    """Öffentliche Ausfahrten in der Region um (lat, lon) (§20) — grob, nie über
    die exakte Position. Ausfahrten, an denen ich schon beteiligt bin, fallen raus."""
    return services.discover_planned_rides(session, user, lat, lon)


@router.get("/me/planned-rides/{ride_id}", response_model=PlannedRideOut)
def get_planned_ride(
    ride_id: int,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    """Eine Ausfahrt im Detail (§20) — 404, wenn nicht sichtbar (verrät nichts)."""
    try:
        ride = services.get_viewable_ride(session, user, ride_id)
    except services.PlannedRideNotFoundError as err:
        raise _api_error(404, "planned_ride_not_found", str(err), id=ride_id) from err
    return services.ride_view(session, user, ride)


@router.post("/me/planned-rides/{ride_id}/join", response_model=PlannedRideOut)
def join_planned_ride(
    ride_id: int,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    """Einer Ausfahrt zusagen (§20). Privat nur, wenn eingeladen (sonst 404)."""
    try:
        ride = services.join_planned_ride(session, user, ride_id)
    except services.PlannedRideNotFoundError as err:
        raise _api_error(404, "planned_ride_not_found", str(err), id=ride_id) from err
    except services.PlannedRideForbiddenError as err:
        raise _api_error(409, "detail", str(err)) from err
    return services.ride_view(session, user, ride)


@router.post("/me/planned-rides/{ride_id}/leave", status_code=204)
def leave_planned_ride(
    ride_id: int,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> None:
    """Aus einer Ausfahrt austreten / Einladung ablehnen (§20). Der Organisator
    kann nicht austreten (409) — er löscht die Ausfahrt."""
    try:
        services.leave_planned_ride(session, user, ride_id)
    except services.PlannedRideNotFoundError as err:
        raise _api_error(404, "planned_ride_not_found", str(err), id=ride_id) from err
    except services.PlannedRideForbiddenError as err:
        raise _api_error(409, "detail", str(err)) from err


@router.delete("/me/planned-rides/{ride_id}", status_code=204)
def delete_planned_ride(
    ride_id: int,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> None:
    """Eine Ausfahrt absagen/löschen (§20) — nur der Organisator (sonst 404)."""
    try:
        services.delete_planned_ride(session, user, ride_id)
    except services.PlannedRideNotFoundError as err:
        raise _api_error(404, "planned_ride_not_found", str(err), id=ride_id) from err


# --- Achievements / Abzeichen (§11) -----------------------------------------


@router.get("/me/achievements", response_model=list[AchievementOut])
def list_achievements(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> list[dict]:
    """Alle Abzeichen des Nutzers mit erreichter Stufe und Fortschritt (§11)."""
    return services.user_achievements(session, user)


@router.get("/me/campaign-titles", response_model=list[CampaignTitleOut])
def list_campaign_titles(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> list[dict]:
    """Verdiente Kampagnen-Titel (§10 Typ 3) — zusammen mit den Abzeichen gezeigt,
    aber stapelbar statt gestuft: `count` je Titel, wie oft geschafft."""
    return services.campaign_titles(session, user)


@router.get("/me/weather/forecast", response_model=list[ForecastDayOut])
def get_weather_forecast(
    request: Request,
    days: int = 7,
    lat: float | None = None,
    lon: float | None = None,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> list[dict]:
    """Radwetter der nächsten Tage am Fahrgebiet (§9/§11) — leere Liste, solange
    es keine Fahrt mit Track gibt (dann kennt der Server das Fahrgebiet nicht).

    Optionale `lat`/`lon`: der aktuelle Standort (GPS-Knopf), damit die
    Vorhersage demselben Ort folgt wie die Quests."""
    location = (lat, lon) if lat is not None and lon is not None else None
    return services.weather_forecast(
        session, user, request.app.state.osm_cache_dir, max(1, min(14, days)), location=location
    )


@router.post("/me/achievements/backfill-weather", response_model=WeatherBackfillOut)
def backfill_weather(
    request: Request,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    """Wetter für bestehende Fahrten mit Track nachladen (§11) — für die Wetter-
    Achievements rückwirkend. Fahrten ohne Track können nicht nachgebessert werden."""
    return services.backfill_weather(session, user, request.app.state.osm_cache_dir)


# --- Aussehen der Spiegel-Figur (§ docs/charakter.md) -------------------------
# Reine Ausdrucks-Ökonomie (§11): gewählte Kosmetik, nie ein Vorteil. Das
# Aussehen liegt als JSON am Nutzer (`appearance`); die Grafik pro Slot kommt
# später (Designer) — das Datenmodell bleibt.


def _resolve_figure_base(user: User) -> str:
    """Basis-Silhouette: gesetzter figure_base-Slot, sonst Default aus `sex`."""
    stored = (user.appearance or {}).get("figure_base") or {}
    item = stored.get("item_id") if isinstance(stored, dict) else None
    if item in ("male", "female"):
        return item
    return "female" if user.sex == "female" else "male"


@router.get("/me/appearance", response_model=AppearanceOut)
def get_appearance(user: User = Depends(get_current_user)) -> AppearanceOut:
    """Das gewählte Aussehen + der aufgelöste figure_base (aus `sex`, falls nicht gesetzt)."""
    return AppearanceOut(
        slots=user.appearance or {}, resolved_figure_base=_resolve_figure_base(user)
    )


@router.put("/me/appearance", response_model=AppearanceOut)
def set_appearance(
    payload: AppearanceIn,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> AppearanceOut:
    """Ersetzt das gewählte Aussehen.

    AppearanceIn prüft schon Format + bekannte Slots + Hex-Tint. Hier kommt die
    inhaltliche Prüfung dazu: „keiner" nur für nullbare Slots, jedes gewählte Teil
    muss es im Katalog geben UND dem Nutzer gehören (§ Ausdrucks-Ökonomie: man kann
    nur anlegen, was man frei/erspielt/gekauft hat)."""
    level = services.user_level(user)
    unlocked = set(user.unlocked_cosmetics or [])
    for slot, value in payload.slots.items():
        if value.item_id is None:
            if slot not in cosmetics.NULLABLE_SLOTS:
                raise _api_error(422, "slot_required", f"Der Slot {slot} braucht ein Teil.")
            continue
        item = cosmetics.get_item(slot, value.item_id)
        if item is None:
            raise _api_error(
                422, "unknown_cosmetic", f"Unbekanntes Teil {value.item_id} für Slot {slot}."
            )
        if not cosmetics.is_owned(item, unlocked, level):
            raise _api_error(403, "cosmetic_locked", f"{item.name} ist noch nicht freigeschaltet.")

    user.appearance = {slot: value.model_dump() for slot, value in payload.slots.items()}
    session.commit()
    session.refresh(user)
    return AppearanceOut(
        slots=user.appearance or {}, resolved_figure_base=_resolve_figure_base(user)
    )


@router.get("/me/cosmetics", response_model=CosmeticsOut)
def list_cosmetics(user: User = Depends(get_current_user)) -> CosmeticsOut:
    """Der Kosmetik-Katalog aus Nutzersicht: Kontostand, Level und jedes Teil mit
    Besitz-/Sperr-Status. Grundlage für Umkleide + Shop (frei/erspielbar/kaufbar)."""
    level = services.user_level(user)
    unlocked = set(user.unlocked_cosmetics or [])
    items = []
    for item in cosmetics.CATALOG:
        owned = cosmetics.is_owned(item, unlocked, level)
        items.append(
            CosmeticItemOut(
                id=item.id,
                slot=item.slot,
                name=item.name,
                rarity=item.rarity,
                source=item.source,
                price=item.price,
                unlock_level=item.unlock_level,
                owned=owned,
                locked_reason=None if owned else ("gold" if item.source == "gold" else "level"),
            )
        )
    return CosmeticsOut(gold=user.gold or 0, level=level, items=items)


@router.post("/me/cosmetics/{item_id}/buy", response_model=BuyResultOut)
def buy_cosmetic(
    item_id: str,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> BuyResultOut:
    """Kauft ein Gold-Teil frei. Nur `source="gold"`, nur wenn genug Gold da ist —
    erspielbare (earned) Teile sind bewusst NICHT käuflich (Stolz, nicht Geld, §11)."""
    item = cosmetics.get_item_by_id(item_id)
    if item is None:
        raise _api_error(404, "unknown_cosmetic", "Dieses Teil gibt es nicht.")
    if item.source != "gold":
        raise _api_error(400, "not_for_sale", "Dieses Teil lässt sich nicht kaufen.")
    unlocked = list(user.unlocked_cosmetics or [])
    if item.id in unlocked:
        raise _api_error(409, "already_owned", "Das hast du schon freigeschaltet.")
    if (user.gold or 0) < item.price:
        raise _api_error(
            400, "not_enough_gold", f"Zu wenig Gold — {item.name} kostet {item.price}.",
            price=item.price,
        )
    user.gold = (user.gold or 0) - item.price
    unlocked.append(item.id)
    user.unlocked_cosmetics = unlocked
    session.commit()
    session.refresh(user)
    return BuyResultOut(gold=user.gold or 0, unlocked=list(user.unlocked_cosmetics or []))


# --- Charakter-Identität (§ character.py) -------------------------------------
# Die KOSTENLOSE Identitäts-Schicht (Creator 2D v1.0): frozen-IDs, feste Paletten.
# Validierung gegen die eine autoritative Registry in `character.py` — die UI wird
# aus `registry_payload()` erzeugt, IDs werden nirgends doppelt gepflegt.


def _character_state(user: User) -> CharacterStateOut:
    """Den gespeicherten Identitäts-Stand robust laden (Müll/NULL → Default) und
    mit abgeleiteten Farben + Default für „Reset" ausliefern."""
    cfg = character.sanitize(user.character)
    return CharacterStateOut(
        config=character.serialize(cfg),
        derived={
            "eyebrow_color": character.derive_eyebrow_color(cfg),
            "facial_hair_color": character.derive_facial_hair_color(cfg),
        },
        default=character.serialize(character.default_config()),
        created=user.character is not None,
    )


@router.get("/me/character/registry", response_model=list[CharacterCategoryOut])
def character_registry(user: User = Depends(get_current_user)) -> list[CharacterCategoryOut]:
    """Die autoritative Registry (Kategorien → Parameter → Optionen). Statisch —
    das Frontend erzeugt daraus die Auswahl-UI."""
    return character.registry_payload()


@router.get("/me/character", response_model=CharacterStateOut)
def get_character(user: User = Depends(get_current_user)) -> CharacterStateOut:
    """Die gespeicherte Identität (oder die neutrale Referenz, falls nie gesetzt)."""
    return _character_state(user)


@router.put("/me/character", response_model=CharacterStateOut)
def set_character(
    payload: CharacterIn,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> CharacterStateOut:
    """Ersetzt die Identität. Jeder Parameter muss eine bekannte frozen-ID tragen
    (Prüfung gegen die Registry); Ungültiges kommt nie in den Zustand (§3)."""
    try:
        cfg = character.deserialize(payload.config, strict=True)
    except ValueError as exc:
        raise _api_error(422, "invalid_character", str(exc))
    user.character = character.serialize(cfg)
    session.commit()
    session.refresh(user)
    return _character_state(user)


# --- Interne Verwaltung (`/door`) ---------------------------------------------
# Bewusst NICHT unter `/admin`: weder Frontend-Adresse noch API-Pfad. Alles hier
# hängt an `require_admin` (Allowlist aus der Server-Umgebung) — die Berechtigung
# entscheidet der Server bei jedem Aufruf, der Pfadname ist nur eine zusätzliche
# Hürde, keine Sicherheit für sich. Passwörter kann diese Verwaltung NICHT
# anzeigen (sie liegen nur als scrypt-Hash vor), nur zurücksetzen.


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
