"""Erkundungs-Felder: das graue-Karte-Aufdecken (PROJECT.md §10.1, Squadrats-artig).

Rein funktional wie der Rest von ``core/``: Koordinaten rein → Kachel(n) raus.
Ein „Feld" ist eine Kachel des Standard-Slippy-Map-Rasters bei fester Zoomstufe
(AREA_TILE_ZOOM). Das hat drei Gründe: das Raster ist global stabil (dieselbe
Stelle ergibt immer dieselbe Kachel), es deckt sich exakt mit der gerenderten
Basiskarte (die grauen Felder liegen sauber), und die Kachel-Koordinate (x, y)
ist ein kompaktes, ganzzahliges Paar.

Ein Feld gilt als erkundet, sobald IRGENDEINE GPS-Position darin liegt — live vor
Ort oder aus den Punkten einer importierten Fahrt. Es gibt bewusst keinen „Punkt
pro Feld": das ganze Quadrat ist das Ziel.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence

from .constants import AREA_TILE_ZOOM
from .models import TrackPoint

#: Ein Feld: (x, y) im Slippy-Map-Raster der gewählten Zoomstufe.
Tile = tuple[int, int]


def tile_of(lat_deg: float, lon_deg: float, zoom: int = AREA_TILE_ZOOM) -> Tile:
    """Slippy-Map-Kachel (x, y) einer Koordinate — die Standard-OSM-Formel.

    Reine, deterministische Abbildung (lat, lon) → Kachel. x läuft mit dem
    Längengrad, y mit der Web-Mercator-Projektion des Breitengrads. Werte werden
    auf den gültigen Bereich [0, 2^zoom − 1] geklemmt (Schutz nahe der Datumsgrenze
    und den Polen).
    """
    n = 2**zoom
    x = math.floor((lon_deg + 180.0) / 360.0 * n)
    lat_rad = math.radians(lat_deg)
    y = math.floor((1.0 - math.asinh(math.tan(lat_rad)) / math.pi) / 2.0 * n)
    return (max(0, min(n - 1, x)), max(0, min(n - 1, y)))


def tiles_from_coords(
    coords: Iterable[tuple[float, float]], zoom: int = AREA_TILE_ZOOM
) -> frozenset[Tile]:
    """Alle Felder, in denen mindestens eine der (lat, lon)-Koordinaten liegt."""
    return frozenset(tile_of(lat, lon, zoom) for lat, lon in coords)


def tiles_from_track(
    points: Sequence[TrackPoint], zoom: int = AREA_TILE_ZOOM
) -> frozenset[Tile]:
    """Alle Felder, die eine Fahrt berührt — ein Feld je Trackpunkt.

    Reicht bei der dichten 1-Hz-Aufzeichnung realer Fahrten: aufeinanderfolgende
    Punkte liegen weit unter einer Feldbreite auseinander, es entstehen keine
    Lücken. (Eine Segment-Interpolation wäre erst bei sehr grob abgetasteten
    Tracks nötig — §21, falls ein echtes Profil sie fordert.)
    """
    return frozenset(tile_of(p.latitude_deg, p.longitude_deg, zoom) for p in points)


def tiles_in_bbox(
    south: float, west: float, north: float, east: float, zoom: int = AREA_TILE_ZOOM
) -> tuple[int, int, int, int]:
    """Kachel-Indexbereich (x_min, y_min, x_max, y_max), der eine Bounding-Box abdeckt.

    y wächst nach SÜDEN (Web Mercator), darum stammt y_min aus dem NORDrand. Damit
    kann die API die gespeicherten Felder eines Nutzers auf den Kartenausschnitt
    eingrenzen, statt alle zu schicken.
    """
    x_min, y_min = tile_of(north, west, zoom)  # Nordwest-Ecke
    x_max, y_max = tile_of(south, east, zoom)  # Südost-Ecke
    return (x_min, y_min, x_max, y_max)
