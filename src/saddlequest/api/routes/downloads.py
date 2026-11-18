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
from ..schemas import (
    AppUpdateOut,
    GpxStoreIn,
    GpxTokenOut,
)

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


# Kein Live-„Feld aufdecken" (mehr): Felder verdient man ausschließlich durch
# echtes Fahren — beim Fahrt-Upload deckt process_upload alle vom Track
# berührten Felder auf. Das hält den Erkundungs-Fortschritt ehrlich (§3, kein
# Cheese), anders als die POIs, die man live vor Ort per Foto entdeckt.


# --- Community: Freunde (§20 Social-Layer) ----------------------------------
# Erster Community-Baustein. Privacy-first (§3): kein Nutzer-Verzeichnis — man
# findet einander NUR über den teilbaren Freundes-Code, und Freundschaft ist
# immer beidseitig gewollt (Anfrage → Bestätigung). Die Graph-Logik liegt in
# services; hier nur HTTP + das Übersetzen der Domänen-Fehler in Statuscodes.
