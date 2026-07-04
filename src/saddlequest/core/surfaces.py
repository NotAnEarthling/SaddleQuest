"""Untergrund-Zuordnung: Track gegen OSM-Wege legen (PROJECT.md §8).

Der Untergrund wird NICHT aus dem GPS-Signal geraten, sondern der Track wird
gegen OpenStreetMap-Wege mit `surface`-Tag gelegt. Das ist der Mechanismus,
der den Gravel-Vorteil einlöst: auf Schotter gilt der höhere Crr, die gleiche
Fahrt zählt ehrlich mehr.

Dieses Modul ist REIN: es bekommt fertige Wege (`SurfaceWay`) und rechnet nur
Geometrie. Woher die Wege kommen (Overpass, regionaler Extrakt, Test-Fixture),
entscheidet die Adapter-Schicht.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from .constants import MATCH_TOLERANCE_M, Surface
from .models import TrackPoint

#: Meter pro Grad Breitengrad (für die lokale Flach-Projektion).
_M_PER_DEG_LAT = 111_320.0


@dataclass(frozen=True, slots=True)
class SurfaceWay:
    """Ein OSM-Weg: Polylinie (lat, lon) + abgeleitete Untergrundklasse."""

    points: tuple[tuple[float, float], ...]
    surface: Surface


# --- OSM-Tag -> Untergrundklasse (fachliche Zuordnung, tunebar) -----------------
# Quelle: gängige surface-Werte laut OSM-Wiki; gemappt auf die vier Klassen
# der Crr-Tabelle aus PROJECT.md §8.

OSM_SURFACE_MAP: dict[str, Surface] = {
    "asphalt": Surface.ASPHALT,
    "paved": Surface.ASPHALT,
    "concrete": Surface.ASPHALT,
    "paving_stones": Surface.ASPHALT,
    "sett": Surface.ASPHALT,  # glattes Pflaster: näher an Asphalt als an Schotter
    "cobblestone": Surface.GRAVEL_COMPACTED,  # Kopfstein rollt wie fester Schotter
    "compacted": Surface.GRAVEL_COMPACTED,
    "fine_gravel": Surface.GRAVEL_COMPACTED,
    "gravel": Surface.GRAVEL_COMPACTED,
    "pebblestone": Surface.GRAVEL_COMPACTED,
    "unpaved": Surface.GRAVEL_COMPACTED,
    "wood": Surface.GRAVEL_COMPACTED,  # Holzstege/Brücken
    "ground": Surface.GRAVEL_ROUGH,
    "dirt": Surface.GRAVEL_ROUGH,
    "earth": Surface.GRAVEL_ROUGH,
    "grass": Surface.GRAVEL_ROUGH,
    "sand": Surface.GRAVEL_ROUGH,
    "mud": Surface.GRAVEL_ROUGH,
}

#: Fallback ohne surface-Tag (§8: OSM ist crowdsourced und lückig): der Wegtyp
#: verrät den Untergrund. track/path → wahrscheinlich unbefestigt;
#: klassifizierte Straßen sind in DE fast immer asphaltiert.
OSM_HIGHWAY_FALLBACK: dict[str, Surface] = {
    "track": Surface.GRAVEL_COMPACTED,
    "path": Surface.GRAVEL_ROUGH,
    "bridleway": Surface.GRAVEL_ROUGH,
    "motorway": Surface.ASPHALT,
    "trunk": Surface.ASPHALT,
    "primary": Surface.ASPHALT,
    "secondary": Surface.ASPHALT,
    "tertiary": Surface.ASPHALT,
    "unclassified": Surface.ASPHALT,
    "residential": Surface.ASPHALT,
    "living_street": Surface.ASPHALT,
    "service": Surface.ASPHALT,
    "cycleway": Surface.ASPHALT,
    "footway": Surface.ASPHALT,
    "pedestrian": Surface.ASPHALT,
    "motorway_link": Surface.ASPHALT,
    "trunk_link": Surface.ASPHALT,
    "primary_link": Surface.ASPHALT,
    "secondary_link": Surface.ASPHALT,
    "tertiary_link": Surface.ASPHALT,
}


def surface_from_tags(tags: Mapping[str, str]) -> Surface | None:
    """Untergrundklasse aus OSM-Tags; None wenn nicht ableitbar (Weg ignorieren)."""
    raw = tags.get("surface")
    if raw:
        # Mehrfachwerte ("asphalt;gravel") → erster Wert zählt.
        key = raw.split(";")[0].strip().lower()
        if key in OSM_SURFACE_MAP:
            return OSM_SURFACE_MAP[key]
    return OSM_HIGHWAY_FALLBACK.get(tags.get("highway", ""))


# --- Matching: Trackpunkte -> nächster Weg innerhalb der Toleranz ---------------


def match_surfaces(
    points: Sequence[TrackPoint],
    ways: Sequence[SurfaceWay],
    tolerance_m: float = MATCH_TOLERANCE_M,
) -> list[Surface | None]:
    """Ordnet jedem Trackpunkt den Untergrund des nächstgelegenen Wegs zu.

    None, wenn kein Weg innerhalb `tolerance_m` liegt (dort greift später der
    Standard-Crr des Profils). Geometrie in lokaler Flach-Projektion um den
    ersten Trackpunkt — für Fahrten-Ausdehnung völlig ausreichend genau.
    """
    if not points:
        return []
    if not ways:
        return [None] * len(points)

    lat0 = points[0].latitude_deg
    lon0 = points[0].longitude_deg
    m_per_deg_lon = _M_PER_DEG_LAT * math.cos(math.radians(lat0))

    def project(lat: float, lon: float) -> tuple[float, float]:
        return ((lon - lon0) * m_per_deg_lon, (lat - lat0) * _M_PER_DEG_LAT)

    grid = _SegmentGrid(cell_m=max(tolerance_m, 1.0) * 2.0)
    for way in ways:
        projected = [project(lat, lon) for lat, lon in way.points]
        for (x1, y1), (x2, y2) in zip(projected, projected[1:]):
            grid.add(x1, y1, x2, y2, way.surface)

    result: list[Surface | None] = []
    for p in points:
        px, py = project(p.latitude_deg, p.longitude_deg)
        best_dist = tolerance_m
        best: Surface | None = None
        for x1, y1, x2, y2, surface in grid.near(px, py):
            d = _point_segment_dist(px, py, x1, y1, x2, y2)
            if d <= best_dist:
                best_dist = d
                best = surface
        result.append(best)
    return result


def surface_shares(surfaces: Sequence[Surface | None]) -> dict[Surface | None, float]:
    """Anteile je Untergrundklasse (None = kein Weg zugeordnet). Summe = 1.

    Punktbasiert — bei annähernd gleichmäßigem Aufzeichnungsintervall eine
    gute Näherung des Streckenanteils.
    """
    if not surfaces:
        return {}
    counts: dict[Surface | None, int] = defaultdict(int)
    for s in surfaces:
        counts[s] += 1
    total = len(surfaces)
    return {s: n / total for s, n in counts.items()}


class _SegmentGrid:
    """Simples Raster über Weg-Segmente, damit das Matching nicht O(Punkte×Segmente) wird."""

    def __init__(self, cell_m: float) -> None:
        self._cell = cell_m
        self._cells: dict[tuple[int, int], list[tuple[float, float, float, float, Surface]]]
        self._cells = defaultdict(list)

    def add(self, x1: float, y1: float, x2: float, y2: float, surface: Surface) -> None:
        c = self._cell
        for cx in range(int(min(x1, x2) // c), int(max(x1, x2) // c) + 1):
            for cy in range(int(min(y1, y2) // c), int(max(y1, y2) // c) + 1):
                self._cells[(cx, cy)].append((x1, y1, x2, y2, surface))

    def near(self, x: float, y: float):
        """Alle Segmente der Punktzelle und ihrer 8 Nachbarn (Zelle >= Toleranz)."""
        cx = int(x // self._cell)
        cy = int(y // self._cell)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                yield from self._cells.get((cx + dx, cy + dy), ())


def _point_segment_dist(
    px: float, py: float, x1: float, y1: float, x2: float, y2: float
) -> float:
    """Abstand Punkt -> Strecke [m] in der Flach-Projektion."""
    dx = x2 - x1
    dy = y2 - y1
    length_sq = dx * dx + dy * dy
    if length_sq == 0.0:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / length_sq))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))
