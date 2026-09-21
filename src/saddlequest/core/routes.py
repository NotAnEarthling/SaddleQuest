"""Automatische Quest-Routen: die REINE Wegewahl (PROJECT.md §10.2).

Rein funktional wie der Rest von ``core/`` (das Moat): Standort + Ziel + Kandidaten
rein → geordnete Via-Punkte / GPX raus. KEIN Netz, KEINE DB, KEIN BRouter — das
wege-folgende Routing macht der Adapter (``adapters/brouter.py``) mit den hier
gewählten Via-Punkten. Diese Trennung hält den entscheidenden Teil (welche Punkte
eine sinnvolle Quest-Schleife ergeben) testbar und deterministisch.

Aufgabe: Aus einer Ziel-Distanz (aus Dauer × Tempo) und Kandidaten (nahe POIs und
Mittelpunkte unerkundeter Felder) eine Reihenfolge von Via-Punkten wählen, die
eine RUNDTOUR ungefähr der Ziellänge ergibt und dabei Attraktives (unentdeckte
POIs, dann Neuland) mitnimmt. Die exakte, wege-folgende Länge liefert erst
BRouter; die Feinschliff-Schleife (§10.2) justiert Radius/Via-Zahl nach.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from .areas import tile_center, tile_of
from .constants import AREA_TILE_ZOOM, DEFAULT_ROUTE_SPEED_KMH, ROUTE_DETOUR_FACTOR
from .physics import haversine_m

_EARTH_RADIUS_M = 6_371_000.0


def target_distance_km(minutes: float, avg_speed_kmh: float) -> float:
    """Ziel-Distanz einer Zeit-Quest = Dauer × Ø-Geschwindigkeit. Rein.

    ``avg_speed_kmh`` ist das gemessene Nutzer-Tempo (oder der Default aus
    DEFAULT_ROUTE_SPEED_KMH). Nicht-positive Eingaben → 0 km (die aufrufende
    Schicht behandelt „keine Route möglich").
    """
    if minutes <= 0 or avg_speed_kmh <= 0:
        return 0.0
    return avg_speed_kmh * (minutes / 60.0)


def route_speed_kmh(user_avg_kmh: float | None) -> float:
    """Ø-Tempo für die Routenlänge: gemessenes Nutzer-Tempo, sonst neutraler Default.

    BEWUSST intensitäts-UNABHÄNGIG (§10.2): Die Distanz einer Zeit-Quest hängt nur
    an Dauer × Tempo; ob „entspannt" oder „hart" gefahren wird, ändert nicht die
    Strecke, sondern die Spiel-Wertung (XP/Mana, §8). ``user_avg_kmh`` ist das aus
    den eigenen Fahrten gemessene Gesamt-Ø (None/≤0 → zu wenig Historie → Default).
    """
    if user_avg_kmh is not None and user_avg_kmh > 0:
        return user_avg_kmh
    return DEFAULT_ROUTE_SPEED_KMH


@dataclass(frozen=True, slots=True)
class Candidate:
    """Ein anfahrbarer Punkt für die Via-Wahl.

    ``priority`` ordnet die Attraktivität (höher = lieber mitnehmen): unentdeckte
    POIs am höchsten, dann unerkundetes Terrain (Neuland), dann bereits Entdecktes.
    Die konkreten Zahlen legt die aufrufende Schicht fest (§10.1-Zustand).
    """

    lat: float
    lon: float
    priority: int


def _destination(lat_deg: float, lon_deg: float, bearing_deg: float, dist_m: float) -> tuple[float, float]:
    """Zielpunkt (lat, lon) in ``bearing_deg`` Richtung und ``dist_m`` Entfernung.

    Vorwärts-Geodäte auf der Kugel — Gegenstück zu haversine_m. Genügt für die
    grobe Schleifen-Geometrie (BRouter rechnet die echten Wege).
    """
    ang = dist_m / _EARTH_RADIUS_M
    br = math.radians(bearing_deg)
    lat1 = math.radians(lat_deg)
    lon1 = math.radians(lon_deg)
    lat2 = math.asin(math.sin(lat1) * math.cos(ang) + math.cos(lat1) * math.sin(ang) * math.cos(br))
    lon2 = lon1 + math.atan2(
        math.sin(br) * math.sin(ang) * math.cos(lat1),
        math.cos(ang) - math.sin(lat1) * math.sin(lat2),
    )
    return (math.degrees(lat2), math.degrees(lon2))


def loop_radius_m(target_km: float, vias: int, detour: float = ROUTE_DETOUR_FACTOR) -> float:
    """Umkreis-Radius, sodass ein regelmäßiges ``vias``-Eck eine Schleife der
    Länge ``target_km × detour`` (gerade Verbindungen) ergibt.

    Umfang eines dem Kreis (Radius r) einbeschriebenen n-Ecks: ``n · 2r · sin(π/n)``.
    Nach r aufgelöst. ``detour`` < 1, weil echte Wege länger sind als die Luftlinie
    — die BRouter-Länge korrigiert das anschließend (§10.2).
    """
    n = max(3, vias)
    perimeter_m = max(0.0, target_km) * 1000.0 * detour
    return perimeter_m / (n * 2.0 * math.sin(math.pi / n))


def select_loop_waypoints(
    start_lat: float,
    start_lon: float,
    target_km: float,
    candidates: Sequence[Candidate] = (),
    *,
    vias: int = 4,
    start_bearing_deg: float = 0.0,
    detour: float = ROUTE_DETOUR_FACTOR,
) -> list[tuple[float, float]]:
    """Geordnete Via-Punkte für eine Rundtour ~``target_km`` ab dem Standort.

    Verfahren: Ein Kreis (Radius aus ``loop_radius_m``) wird in ``vias`` gleich
    verteilte Richtungen geteilt. Für jede Richtung ist der „Idealpunkt" der Punkt
    auf dem Kreis; liegt ein KANDIDAT nah genug an diesem Idealpunkt, wird der
    attraktivste genommen (Priorität, dann Nähe), sonst der Idealpunkt selbst. So
    entsteht immer eine geschlossene Schleife der richtigen Größenordnung, die
    Attraktives mitnimmt, wo es passt. Jeder Kandidat wird höchstens einmal genutzt.

    Rückgabe: die Via-Punkte in Reihenfolge (OHNE Start; die Schleife ist
    ``start → vias → start``). Leer bei nicht-positiver Ziellänge.
    """
    if target_km <= 0:
        return []
    n = max(3, vias)
    r_m = loop_radius_m(target_km, n, detour)
    # Fenster um den Idealpunkt, in dem ein Kandidat als „auf dem Weg" gilt.
    window_m = r_m * 0.6

    used: set[int] = set()
    waypoints: list[tuple[float, float]] = []
    for k in range(n):
        bearing = (start_bearing_deg + 360.0 * k / n) % 360.0
        ideal_lat, ideal_lon = _destination(start_lat, start_lon, bearing, r_m)

        best_idx: int | None = None
        best_key: tuple[int, float] | None = None  # (priority, -distance) maximiert
        for idx, c in enumerate(candidates):
            if idx in used:
                continue
            d = haversine_m(ideal_lat, ideal_lon, c.lat, c.lon)
            if d > window_m:
                continue
            key = (c.priority, -d)
            if best_key is None or key > best_key:
                best_key = key
                best_idx = idx

        if best_idx is not None:
            used.add(best_idx)
            c = candidates[best_idx]
            waypoints.append((c.lat, c.lon))
        else:
            waypoints.append((ideal_lat, ideal_lon))

    return waypoints


#: Priorität eines Neuland-Kandidaten — bewusst ÜBER allen POI-Kategorien
#: (§10.2, Entscheidung 2026-09): Wo unerkundetes Terrain nahe dem Ring liegt,
#: geht es IMMER vor, auch vor einem unentdeckten Marquee-POI (max. 4). Erkundung
#: der grauen Karte ist der Kern der Quest-Routen; POIs füllen nur die Richtungen,
#: in denen es kein Neuland gibt.
TERRAIN_PRIORITY = 5

#: „Marquee"-POI-Kategorien (§10.2 POI-Bias V2): echte Ausflugsziele, die eine
#: Route lieber mitnimmt als kleinere Punkte. Alle vom Projekt gemappten POIs sind
#: schon kuratierte Highlights; diese hier sind die Ziele, für die sich ein Umweg
#: besonders lohnt (Aussicht/Höhe/Bauwerk/Wasserfall).
MARQUEE_POI_CATEGORIES = frozenset({"viewpoint", "peak", "castle", "waterfall", "tower"})


def poi_candidate_priority(discovered: bool, category: str) -> int:
    """Priorität eines POI-Kandidaten für die Via-Wahl (§10.2 POI-Bias V2). Rein.

    Zwei Achsen kombiniert: unentdeckt schlägt entdeckt (Entdeckung lohnt doppelt),
    und ein Marquee-Ziel schlägt einen kleineren Punkt. Ergebnis:

        unentdeckt + marquee = 4   (z. B. neuer Aussichtspunkt)
        unentdeckt           = 3
        entdeckt   + marquee = 2
        entdeckt             = 1

    Über allem steht ``TERRAIN_PRIORITY`` (5): Neuland geht IMMER vor. So ordnet
    ``select_loop_waypoints`` je Ring-Richtung: Neuland > unentdecktes Marquee-Ziel
    > unentdeckter Punkt > entdecktes Marquee-Ziel > entdeckter Punkt.
    """
    base = 0 if discovered else 2
    kind = 2 if category in MARQUEE_POI_CATEGORIES else 1
    return base + kind


def unexplored_terrain_candidates(
    start_lat: float,
    start_lon: float,
    target_km: float,
    explored: Sequence[tuple[int, int]] = (),
    *,
    vias: int = 4,
    start_bearing_deg: float = 0.0,
    detour: float = ROUTE_DETOUR_FACTOR,
    tile_zoom: int = AREA_TILE_ZOOM,
    priority: int = TERRAIN_PRIORITY,
) -> list[Candidate]:
    """Neuland-Kandidaten: je Ring-Richtung die nächste UNERKUNDETE Kachel. Rein.

    Verwirklicht den Wunsch „am besten unbekanntes Terrain" (§10.2): Für jede der
    ``vias`` Schleifen-Richtungen wird um den Idealpunkt (auf dem Schleifen-Ring)
    herum die **nächstgelegene noch nicht erkundete** Kachel gesucht und ihr
    Mittelpunkt als Kandidat mit ``priority`` (Default 2) ausgegeben. So lenkt die
    Route bevorzugt durch neue Felder, ohne die Ziel-Distanz zu sprengen (die
    Kandidaten liegen im selben Fenster, in dem ``select_loop_waypoints`` sucht).

    ``explored`` ist die Menge bereits erkundeter Kacheln ``(x, y)`` bei
    ``tile_zoom``. Höchstens ``vias`` Kandidaten, jede Kachel höchstens einmal.
    Leer bei nicht-positiver Ziellänge.
    """
    if target_km <= 0:
        return []
    n = max(3, vias)
    r_m = loop_radius_m(target_km, n, detour)
    window_m = r_m * 0.6  # dasselbe Fenster wie in select_loop_waypoints
    explored_set = {(int(x), int(y)) for x, y in explored}
    # Suchradius in Kacheln: window_m / (grobe Kachelbreite). Bei z14 ~1,5–2,4 km
    # → wenige Kacheln; großzügig gedeckelt, damit der Scan klein bleibt.
    span = max(1, min(4, int(math.ceil(window_m / 1200.0))))

    out: list[Candidate] = []
    used_tiles: set[tuple[int, int]] = set()
    for k in range(n):
        bearing = (start_bearing_deg + 360.0 * k / n) % 360.0
        ideal_lat, ideal_lon = _destination(start_lat, start_lon, bearing, r_m)
        ix, iy = tile_of(ideal_lat, ideal_lon, tile_zoom)

        best: tuple[float, tuple[int, int], tuple[float, float]] | None = None
        for dx in range(-span, span + 1):
            for dy in range(-span, span + 1):
                tile = (ix + dx, iy + dy)
                if tile in explored_set or tile in used_tiles:
                    continue
                clat, clon = tile_center(tile[0], tile[1], tile_zoom)
                d = haversine_m(ideal_lat, ideal_lon, clat, clon)
                if d > window_m:
                    continue
                if best is None or d < best[0]:
                    best = (d, tile, (clat, clon))

        if best is not None:
            used_tiles.add(best[1])
            clat, clon = best[2]
            out.append(Candidate(clat, clon, priority))
    return out


def densify_path(
    coords: Sequence[tuple[float, float]], max_segment_km: float = 35.0
) -> list[tuple[float, float]]:
    """Lange Segmente mit Zwischenpunkten auffüllen (für langes Routing, §10.2).

    BRouters bidirektionale Suche findet sich über sehr weite Strecken (weit über
    100 km) am Stück nicht zusammen — auf dem Pi läuft sie in ein Zeitlimit oder
    meldet „target island". Gegenmittel (BRouters eigene Empfehlung): den Weg in
    kürzere Abschnitte teilen. Jedes Segment > ``max_segment_km`` wird linear mit
    so vielen Zwischenpunkten unterteilt, dass kein Teilstück länger bleibt —
    BRouter routet dann viele schnelle Kurzstrecken statt einer riesigen Suche.
    Bei diesen Distanzen genügt lineare (lat, lon)-Interpolation; BRouter fängt
    jeden Zwischenpunkt ohnehin auf die nächste Straße.
    """
    pts = list(coords)
    if len(pts) < 2:
        return pts
    out: list[tuple[float, float]] = [pts[0]]
    for (la1, lo1), (la2, lo2) in zip(pts, pts[1:]):
        d_km = haversine_m(la1, lo1, la2, lo2) / 1000.0
        if d_km > max_segment_km:
            n = int(math.ceil(d_km / max_segment_km))
            for i in range(1, n):
                t = i / n
                out.append((la1 + (la2 - la1) * t, lo1 + (lo2 - lo1) * t))
        out.append((la2, lo2))
    return out


def to_gpx(coords: Sequence[tuple[float, float]], name: str = "Saddlequest-Route") -> str:
    """(lat, lon)-Punkte → GPX-1.1-Track (String) für den Radcomputer.

    Rein: serialisiert genau die übergebene Geometrie (später die wege-folgende
    Linie von BRouter). Ein leeres Segment bleibt ein leerer, aber gültiger Track.
    ``name`` wird XML-escaped.
    """

    def esc(s: str) -> str:
        return (
            s.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
        )

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<gpx version="1.1" creator="Saddlequest" xmlns="http://www.topografix.com/GPX/1/1">',
        "  <trk>",
        f"    <name>{esc(name)}</name>",
        "    <trkseg>",
    ]
    for lat, lon in coords:
        lines.append(f'      <trkpt lat="{lat:.6f}" lon="{lon:.6f}"></trkpt>')
    lines += ["    </trkseg>", "  </trk>", "</gpx>", ""]
    return "\n".join(lines)
