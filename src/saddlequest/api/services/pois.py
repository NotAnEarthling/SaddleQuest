"""POI-Erkundung (§10.1): POIs aus OSM säen, im Ausschnitt liefern, entdecken.

Teil der Service-Schicht (api/services/, s. dortiges __init__.py)."""

from __future__ import annotations

import logging
import math
import secrets
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select

from ...core.constants import (
    POI_DISCOVERY_RADIUS_M,
)
from ...core.pois import check_presence
from ...db.models import Poi as PoiRow
from ...db.models import PoiDiscovery as PoiDiscoveryRow
from ...db.models import User as UserRow
from . import extern

logger = logging.getLogger(__name__)


#: Kantenlänge einer Nachlade-Kachel [Grad] — ~11 km in der Breite. Grob genug,
#: dass ein Kartenausschnitt wenige Kacheln trifft, fein genug, dass eine Kachel
#: eine überschaubare Overpass-Antwort ergibt.
_POI_TILE_DEG = 0.1


#: Deckel gegen Overpass-Sturm: Ist der Ausschnitt so weit rausgezoomt, dass er
#: mehr Kacheln berührt, wird NICHT nachgeladen (nur DB gezeigt). Bei so kleinem
#: Maßstab will man ohnehin keine POI-Flut, und ein Deutschland-Blick löste sonst
#: Hunderte Abfragen aus.
_POI_MAX_TILES_PER_REQUEST = 16


def _poi_tiles(
    south: float, west: float, north: float, east: float
) -> list[tuple[float, float, float, float]]:
    """Alle Raster-Kacheln (Süd, West, Nord, Ost), die den Ausschnitt berühren."""
    lat0 = math.floor(south / _POI_TILE_DEG)
    lat1 = math.floor(north / _POI_TILE_DEG)
    lon0 = math.floor(west / _POI_TILE_DEG)
    lon1 = math.floor(east / _POI_TILE_DEG)
    tiles: list[tuple[float, float, float, float]] = []
    for lat_idx in range(lat0, lat1 + 1):
        for lon_idx in range(lon0, lon1 + 1):
            tiles.append(
                (
                    lat_idx * _POI_TILE_DEG,
                    lon_idx * _POI_TILE_DEG,
                    (lat_idx + 1) * _POI_TILE_DEG,
                    (lon_idx + 1) * _POI_TILE_DEG,
                )
            )
    return tiles


def _seed_pois_from_osm(
    session, tiles: Sequence[tuple[float, float, float, float]], osm_cache_dir: Path
) -> None:
    """Fehlende POIs der Kacheln aus Overpass holen und per osm_ref deduplizieren.

    Best-effort wie der Untergrund-Abgleich (process_upload): Overpass ist ein
    geteilter Gratis-Dienst, ein Timeout/429 darf die Karte nicht sprengen —
    dann zeigt der Ausschnitt eben nur, was schon in der DB liegt.
    """
    for tile in tiles:
        try:
            candidates = extern.fetch_pois(tile, osm_cache_dir)
        except (OSError, ValueError) as exc:
            logger.warning("POI-Overpass übersprungen (%s): %s", type(exc).__name__, exc)
            continue
        if not candidates:
            continue
        refs = [c.osm_ref for c in candidates]
        existing = set(session.scalars(select(PoiRow.osm_ref).where(PoiRow.osm_ref.in_(refs))))
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        for candidate in candidates:
            if candidate.osm_ref in existing:
                continue
            existing.add(candidate.osm_ref)  # gegen Dubletten INNERHALB des Batches
            session.add(
                PoiRow(
                    source="osm",
                    osm_ref=candidate.osm_ref,
                    category=candidate.category,
                    name=candidate.name,
                    latitude_deg=candidate.latitude_deg,
                    longitude_deg=candidate.longitude_deg,
                    created_at=now,
                )
            )
        session.flush()


def pois_in_bbox(
    session,
    user: UserRow,
    south: float,
    west: float,
    north: float,
    east: float,
    osm_cache_dir: Path,
    *,
    seed: bool = True,
) -> tuple[list[PoiRow], set[int]]:
    """POIs im Kartenausschnitt + die Menge der davon schon entdeckten IDs.

    Lädt fehlende Kacheln vorher aus OSM nach (sofern der Ausschnitt nicht zu weit
    rausgezoomt ist). `seed=False` überspringt das — nützlich für Tests und für
    reine DB-Abfragen.
    """
    if seed:
        tiles = _poi_tiles(south, west, north, east)
        if len(tiles) <= _POI_MAX_TILES_PER_REQUEST:
            _seed_pois_from_osm(session, tiles, osm_cache_dir)

    pois = list(
        session.scalars(
            select(PoiRow).where(
                PoiRow.latitude_deg >= south,
                PoiRow.latitude_deg <= north,
                PoiRow.longitude_deg >= west,
                PoiRow.longitude_deg <= east,
            )
        )
    )
    if not pois:
        return [], set()
    discovered = set(
        session.scalars(
            select(PoiDiscoveryRow.poi_id).where(
                PoiDiscoveryRow.user_id == user.id,
                PoiDiscoveryRow.poi_id.in_([p.id for p in pois]),
            )
        )
    )
    return pois, discovered


@dataclass(frozen=True, slots=True)
class DiscoveryOutcome:
    """Ausgang eines Live-Check-ins (§10.1) — vom Service an die Route gereicht."""

    reason: str  # "ok" | "already" | "too_far" | "accuracy_too_poor"
    distance_m: float
    poi: PoiRow
    discovery: PoiDiscoveryRow | None


def discover_poi(
    session,
    user: UserRow,
    poi_id: int,
    player_lat_deg: float,
    player_lon_deg: float,
    accuracy_m: float | None,
    photo_bytes: bytes | None,
    photo_ext: str,
    photos_dir: Path,
) -> DiscoveryOutcome | None:
    """Live-Check-in verbuchen — oder ablehnen, wenn zu weit/zu ungenau.

    Gibt None zurück, wenn es den POI nicht gibt (die Route macht 404 daraus).
    Der Server rechnet den Abstand IMMER selbst (check_presence), nie dem Client
    vertrauend. Ein schon entdeckter POI liefert "already" mit der alten
    Entdeckung — idempotent, kein Fehler (der zweite Besuch bringt bloß nichts).
    """
    poi = session.get(PoiRow, poi_id)
    if poi is None:
        return None

    existing = session.scalar(
        select(PoiDiscoveryRow).where(
            PoiDiscoveryRow.user_id == user.id,
            PoiDiscoveryRow.poi_id == poi_id,
        )
    )

    radius_m = poi.discovery_radius_m if poi.discovery_radius_m is not None else POI_DISCOVERY_RADIUS_M
    check = check_presence(
        player_lat_deg,
        player_lon_deg,
        accuracy_m,
        poi.latitude_deg,
        poi.longitude_deg,
        radius_m=radius_m,
    )

    if existing is not None:
        return DiscoveryOutcome("already", check.distance_m, poi, existing)
    if not check.within:
        return DiscoveryOutcome(check.reason, check.distance_m, poi, None)

    photo_ref: str | None = None
    if photo_bytes:
        photos_dir = Path(photos_dir)
        photos_dir.mkdir(parents=True, exist_ok=True)
        photo_ref = f"{secrets.token_hex(16)}{photo_ext}"
        (photos_dir / photo_ref).write_bytes(photo_bytes)

    discovery = PoiDiscoveryRow(
        user_id=user.id,
        poi_id=poi_id,
        method="live_gps",
        photo_ref=photo_ref,
        captured_latitude_deg=player_lat_deg,
        captured_longitude_deg=player_lon_deg,
        captured_accuracy_m=accuracy_m,
        distance_m=check.distance_m,
        discovered_at=datetime.now(timezone.utc).replace(tzinfo=None),
    )
    session.add(discovery)
    session.flush()
    return DiscoveryOutcome("ok", check.distance_m, poi, discovery)


# --- Achievements (§11) ------------------------------------------------------
