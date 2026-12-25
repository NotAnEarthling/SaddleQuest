"""Eigenes Konto: Profil, Räder (der Stall, §13), E-Mail, Passwort, Zustimmung,
Kalender, Datenexport."""

from __future__ import annotations

import tempfile
from datetime import date, datetime
from pathlib import Path

from fastapi import (
    APIRouter,
    Cookie,
    Depends,
    Request,
)
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...adapters.calendar import CalendarError
from ...core.checkin import weight_checkin_due
from ...core.constants import WEIGHT_CHECKIN_BONUS_GOLD
from ...core.season_goal import MAX_GOAL_HORIZON_DAYS
from ...db.models import (
    Bike,
    User,
)
from ...db.session import get_session
from ...legal import TERMS_VERSION
from .. import services
from ..export import write_export_zip
from ..schemas import (
    SeasonGoalIn,
    WeeklyHoursIn,
    AvailabilityIn,
    AvailabilityOut,
    BikeIn,
    BikeOut,
    BikeUpdateIn,
    CalendarIn,
    CalendarOut,
    ConsentIn,
    EmailChangeIn,
    FocusIn,
    PasswordChangeIn,
    ProfileIn,
    UserOut,
)
from ..security import (
    hash_password,
    verify_password,
)

from .common import (
    _api_error,
    _now_utc,
    _revoke_sessions,
    get_current_user,
)
from .mails import (
    _create_email_verification_token,
    _send_verification_mail,
)

router = APIRouter()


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


@router.put("/me/goal", status_code=204)
def set_goal(
    payload: SeasonGoalIn,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> None:
    """Saisonziel setzen (core/season_goal). Die Quests planen ab jetzt rückwärts
    auf dieses Datum hin: Erholungswochen, Tapering, Tag X."""
    days = (payload.date - date.today()).days
    if days < 0:
        raise _api_error(422, "goal_in_past", "Das Ziel liegt in der Vergangenheit.")
    if days > MAX_GOAL_HORIZON_DAYS:
        raise _api_error(422, "goal_too_far", "Das Ziel liegt mehr als ein Jahr entfernt.")
    user.goal_name = payload.name.strip()
    user.goal_date = payload.date
    user.goal_kind = payload.kind
    session.commit()


@router.delete("/me/goal", status_code=204)
def delete_goal(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> None:
    user.goal_name = None
    user.goal_date = None
    user.goal_kind = None
    session.commit()


@router.put("/me/weekly-hours", status_code=204)
def set_weekly_hours(
    payload: WeeklyHoursIn,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> None:
    """Zeitbudget pro Woche setzen (null löscht es). Kürzt lockere Einheiten auf
    Wochenstunden / Ausfahrten; harte Einheiten und Gates bleiben unberührt."""
    user.weekly_hours = payload.hours
    session.commit()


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
