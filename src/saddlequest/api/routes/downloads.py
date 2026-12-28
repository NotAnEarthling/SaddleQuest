"""Kurzlebige Download-Links: In-App-Updater (APK) und GPX-Export (§10.2)."""

from __future__ import annotations

import os
import re
import secrets
import time

from fastapi import (
    APIRouter,
    Depends,
    Request,
    Response,
)

from ...adapters.github_releases import (
    DEFAULT_REPO,
    GithubReleaseError,
    fetch_asset_bytes,
    fetch_latest_release,
    is_newer,
)
from ...db.models import (
    User,
)
from sqlalchemy.orm import Session

from ...db.session import get_session
from .. import services
from ..schemas import (
    AppUpdateOut,
    GpxStoreIn,
    GpxTokenOut,
    IntervalsConnectIn,
    IntervalsStatusOut,
    WorkoutExportIn,
    WorkoutPushIn,
    WorkoutTokenOut,
)
from ...adapters.intervals_icu import IntervalsError

from .common import (
    _api_error,
    get_current_user,
)

router = APIRouter()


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


# --- Workout-Export der Tagesquest (core/workout) ------------------------------
# Gleicher Weg wie beim GPX: Der Server baut die Datei, legt sie unter einem
# kurzlebigen Token ab, und die App öffnet die Download-URL — im Web direkt, in
# der nativen App (Android/iOS) im System-Browser, der „Öffnen mit …" bzw.
# „Teilen" anbietet (Garmin Connect, Wahoo, Karoo, Zwift, Dateien …).

#: Lebensdauer eines Workout-Download-Tokens [s].
_WORKOUT_TOKEN_TTL_S = 600

_WORKOUT_ERRORS = {
    "no_workout": (409, "Die heutige Quest hat keine feste Einheit zum Exportieren."),
    "unknown_format": (422, "Unbekanntes Dateiformat."),
    "unknown_target": (422, "Unbekannter Zielbereich."),
    "intervals_not_connected": (409, "intervals.icu ist nicht verbunden."),
    "target_unavailable": (
        409,
        "Für diesen Zielbereich fehlt die Grundlage (Schwellen-HF bzw. Powermeter-Fahrten).",
    ),
}


def _prune_workout_tokens(store: dict[str, tuple[float, bytes, str, str]], now: float) -> None:
    for tok in [t for t, entry in store.items() if entry[0] < now]:
        store.pop(tok, None)


@router.post("/me/quests/today/workout", response_model=WorkoutTokenOut)
def store_workout(
    payload: WorkoutExportIn,
    request: Request,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> WorkoutTokenOut:
    """Die heutige Tagesquest als FIT- oder ZWO-Workout bereitlegen.

    Gibt einen kurzlebigen Token zurück; die Datei holt ``GET /workout/download``."""
    try:
        file = services.export_daily_workout(
            session, user, payload.format, payload.target, payload.title, payload.lang
        )
    except services.WorkoutExportError as exc:
        status, message = _WORKOUT_ERRORS.get(exc.code, (422, "Export nicht möglich."))
        raise _api_error(status, f"workout_{exc.code}", message) from exc
    store: dict[str, tuple[float, bytes, str, str]] = request.app.state.workout_tokens
    now = time.monotonic()
    _prune_workout_tokens(store, now)
    token = secrets.token_urlsafe(24)
    store[token] = (now + _WORKOUT_TOKEN_TTL_S, file.content, file.filename, file.media_type)
    return WorkoutTokenOut(token=token, filename=file.filename)


@router.get("/workout/download")
def workout_download(request: Request, t: str) -> Response:
    """Liefert ein zuvor bereitgelegtes Workout. Token-authentifiziert (der
    System-Browser hat kein App-Cookie), kurzlebig, als Datei-Download."""
    store: dict[str, tuple[float, bytes, str, str]] = request.app.state.workout_tokens
    entry = store.get(t)
    if entry is None or entry[0] < time.monotonic():
        raise _api_error(
            404, "download_expired", "Download-Link abgelaufen. Bitte das Workout erneut exportieren."
        )
    _exp, content, filename, media_type = entry
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# --- intervals.icu: Quest in den Trainingskalender (Entscheidung 28.12.2026) ----

_INTERVALS_STATUS = {"auth": 400, "unreachable": 502, "rejected": 502}


@router.put("/me/intervals", response_model=IntervalsStatusOut)
def connect_intervals(
    payload: IntervalsConnectIn,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> IntervalsStatusOut:
    """intervals.icu per API-Schlüssel verbinden; der Schlüssel wird sofort
    geprüft, damit „verbunden" ehrlich ist. Er kommt nie zurück."""
    try:
        athlete = services.connect_intervals(session, user, payload.api_key)
    except IntervalsError as err:
        raise _api_error(_INTERVALS_STATUS.get(err.code, 502), f"intervals_{err.code}", str(err)) from err
    return IntervalsStatusOut(connected=True, athlete=athlete or None)


@router.delete("/me/intervals", response_model=IntervalsStatusOut)
def disconnect_intervals(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> IntervalsStatusOut:
    services.disconnect_intervals(session, user)
    return IntervalsStatusOut(connected=False)


@router.post("/me/quests/today/intervals", status_code=204)
def push_workout_to_intervals(
    payload: WorkoutPushIn,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> Response:
    """Die heutige Quest als geplantes Workout in den intervals.icu-Kalender;
    erneutes Senden ersetzt es."""
    try:
        services.push_daily_workout_to_intervals(
            session, user, payload.target, payload.title, payload.lang
        )
    except services.WorkoutExportError as exc:
        status, message = _WORKOUT_ERRORS.get(exc.code, (422, "Export nicht möglich."))
        raise _api_error(status, f"workout_{exc.code}", message) from exc
    except IntervalsError as err:
        raise _api_error(_INTERVALS_STATUS.get(err.code, 502), f"intervals_{err.code}", str(err)) from err
    return Response(status_code=204)


# Kein Live-„Feld aufdecken" (mehr): Felder verdient man ausschließlich durch
# echtes Fahren — beim Fahrt-Upload deckt process_upload alle vom Track
# berührten Felder auf. Das hält den Erkundungs-Fortschritt ehrlich (§3, kein
# Cheese), anders als die POIs, die man live vor Ort per Foto entdeckt.


# --- Community: Freunde (§20 Social-Layer) ----------------------------------
# Erster Community-Baustein. Privacy-first (§3): kein Nutzer-Verzeichnis — man
# findet einander NUR über den teilbaren Freundes-Code, und Freundschaft ist
# immer beidseitig gewollt (Anfrage → Bestätigung). Die Graph-Logik liegt in
# services; hier nur HTTP + das Übersetzen der Domänen-Fehler in Statuscodes.
