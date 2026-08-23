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


def tile_center(x: int, y: int, zoom: int = AREA_TILE_ZOOM) -> tuple[float, float]:
    """Mittelpunkt (lat, lon) einer Kachel — die Umkehrung von ``tile_of``. Rein.

    Nötig, um ein Feld wieder als anfahrbaren Punkt auszudrücken (z. B. der
    Neuland-Bias der Quest-Routen zielt auf Mittelpunkte unerkundeter Felder).
    """
    n = 2**zoom
    lon = (x + 0.5) / n * 360.0 - 180.0
    lat_rad = math.atan(math.sinh(math.pi * (1.0 - 2.0 * (y + 0.5) / n)))
    return (math.degrees(lat_rad), lon)


def _frac_tile(lat_deg: float, lon_deg: float, zoom: int) -> tuple[float, float]:
    """Kachel-Koordinate als GLEITKOMMA (x, y) — für die Segment-Interpolation."""
    n = 2**zoom
    x = (lon_deg + 180.0) / 360.0 * n
    lat_rad = math.radians(lat_deg)
    y = (1.0 - math.asinh(math.tan(lat_rad)) / math.pi) / 2.0 * n
    return x, y


def tiles_covering_path(
    coords: Sequence[tuple[float, float]], zoom: int = AREA_TILE_ZOOM
) -> frozenset[Tile]:
    """Alle Felder, die der Fahrweg BERÜHRT — inklusive der Felder ZWISCHEN zwei
    Stützpunkten (Segment-Interpolation). Nötig für verdichtete Tracks: auf langen
    Geraden liegen die Punkte weit auseinander, reines „Punkt-in-Feld" ließe sonst
    Lücken (Treppen-Effekt an Diagonalen). Wird je Segment mit ~4 Proben pro
    Feldbreite abgetastet — dicht genug, dass keine durchquerte Kachel fehlt."""
    pts = list(coords)
    if not pts:
        return frozenset()
    n = 2**zoom

    def clamp(v: int) -> int:
        return max(0, min(n - 1, v))

    tiles: set[Tile] = set()
    fx, fy = _frac_tile(pts[0][0], pts[0][1], zoom)
    tiles.add((clamp(int(fx)), clamp(int(fy))))
    for lat, lon in pts[1:]:
        x2, y2 = _frac_tile(lat, lon, zoom)
        steps = max(1, int(math.ceil(math.hypot(x2 - fx, y2 - fy) * 4)))
        for s in range(1, steps + 1):
            t = s / steps
            tiles.add((clamp(int(fx + (x2 - fx) * t)), clamp(int(fy + (y2 - fy) * t))))
        fx, fy = x2, y2
    return frozenset(tiles)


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
