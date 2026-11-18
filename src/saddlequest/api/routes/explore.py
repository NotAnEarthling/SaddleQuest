"""Karte und Erkundung: Kacheln, POIs, Erkundungs-Felder, Routen, Geocoding (§10.1)."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Request,
    Response,
    UploadFile,
)
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...adapters.brouter import BrouterError
from ...adapters.nominatim import NominatimError, geocode
from ...adapters.tiles import TileError, fetch_tile, valid_tile
from ...core.areas import tiles_covering_path, tiles_in_bbox
from ...core.constants import AREA_TILE_ZOOM
from ...db.models import (
    Poi,
    PoiDiscovery,
    User,
)
from ...db.session import get_session
from .. import services
from ..schemas import (
    AreasOut,
    DiscoveryResultOut,
    GeoResultOut,
    PoiCreateIn,
    PoiOut,
    RouteSuggestIn,
    RouteSuggestOut,
    RouteToIn,
    RouteToOut,
)

from .common import (
    _api_error,
    get_current_user,
)
from .rides import (
    _read_limited,
)

router = APIRouter()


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
        raise _api_error(422, "route_target_invalid", str(err)) from err
    except BrouterError as err:
        raise _api_error(
            502, "route_engine_error", f"Route konnte nicht berechnet werden: {err}"
        ) from err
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
        raise _api_error(502, "geocode_error", f"Ortssuche fehlgeschlagen: {err}") from err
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
        ) from err
    return RouteToOut(**result)


# --- In-App-Updater (Android-Stufe 3) ----------------------------------------
# Das Repo ist privat → die App darf die GitHub-API nicht selbst abfragen (kein
# Token in die APK). Also fragt die App hier den Pi; der Pi holt Release-Info und
# APK server-seitig mit SADDLEQUEST_GITHUB_TOKEN. Der Download läuft über einen
# kurzlebigen Token, weil ihn die App im SYSTEM-Browser öffnet (dort gibt es das
# Session-Cookie der App nicht) — Android lädt die APK und bietet die Installation
# an. Die Tokens liegen im Prozessspeicher (app.state.apk_tokens); ein Neustart
# verwirft sie, was folgenlos ist (der Link wird binnen Sekunden benutzt).
