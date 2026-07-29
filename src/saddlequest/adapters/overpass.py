"""Overpass-Adapter: OSM-Wege für die Bounding-Box eines Tracks holen.

MLP-pragmatische Wahl aus PROJECT.md §19/§21: Overpass-Live-Abfrage mit
Platten-Cache (statt regionalem Extrakt). OSM-Daten ändern sich langsam und
Overpass ist ein geteilter, limitierter Gratis-Dienst — jede Bounding-Box
wird deshalb nur einmal geholt.

Nur diese Datei spricht Netzwerk/Platte; das Parsen des Overpass-JSON ist als
reine Funktion abgetrennt und damit ohne Netz testbar.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from collections.abc import Sequence
from pathlib import Path

from ..core.models import TrackPoint
from ..core.pois import PoiCandidate, poi_category_from_tags
from ..core.surfaces import SurfaceWay, surface_from_tags

DEFAULT_OVERPASS_URL = "https://overpass-api.de/api/interpreter"

#: Puffer um die Track-Bounding-Box [m], damit Wege am Rand nicht abgeschnitten werden.
DEFAULT_BBOX_BUFFER_M = 100.0


def track_bbox(
    points: Sequence[TrackPoint], buffer_m: float = DEFAULT_BBOX_BUFFER_M
) -> tuple[float, float, float, float]:
    """(Süd, West, Nord, Ost) um den Track, mit Puffer in Metern."""
    if not points:
        raise ValueError("Track ohne Punkte hat keine Bounding-Box")
    lat_buffer = buffer_m / 111_320.0
    lon_buffer = buffer_m / 75_000.0  # grob für Mitteleuropa; Puffer muss nicht exakt sein
    return (
        min(p.latitude_deg for p in points) - lat_buffer,
        min(p.longitude_deg for p in points) - lon_buffer,
        max(p.latitude_deg for p in points) + lat_buffer,
        max(p.longitude_deg for p in points) + lon_buffer,
    )


def ways_from_overpass_json(data: dict) -> list[SurfaceWay]:
    """Reines Parsen: Overpass-JSON -> SurfaceWay-Liste (unklassifizierbare Wege entfallen)."""
    ways: list[SurfaceWay] = []
    for element in data.get("elements", []):
        if element.get("type") != "way":
            continue
        geometry = element.get("geometry") or []
        if len(geometry) < 2:
            continue
        surface = surface_from_tags(element.get("tags", {}))
        if surface is None:
            continue
        ways.append(
            SurfaceWay(
                points=tuple((node["lat"], node["lon"]) for node in geometry),
                surface=surface,
            )
        )
    return ways


def fetch_ways(
    points: Sequence[TrackPoint],
    cache_dir: str | Path,
    buffer_m: float = DEFAULT_BBOX_BUFFER_M,
    overpass_url: str = DEFAULT_OVERPASS_URL,
    timeout_s: float = 25.0,
) -> list[SurfaceWay]:
    """Alle highway-Wege in der Track-Bounding-Box, mit Platten-Cache je Box.

    Läuft im INTERAKTIVEN Upload-Pfad (der Nutzer wartet), darum ein knappes
    Zeitbudget statt der früheren 120 s: Kommt Overpass nicht zügig, verbucht der
    Aufrufer die Fahrt best-effort ohne Belag (services.process_upload) — besser
    eine schnelle Fahrt ohne Untergrund als ein hängender oder abreißender Upload.
    """
    south, west, north, east = track_bbox(points, buffer_m)
    cache_dir = Path(cache_dir)
    cache_file = cache_dir / f"ways_{south:.4f}_{west:.4f}_{north:.4f}_{east:.4f}.json"

    if cache_file.exists():
        data = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        query = (
            f"[out:json][timeout:{int(timeout_s)}];"
            f'way["highway"]({south:.6f},{west:.6f},{north:.6f},{east:.6f});'
            "out tags geom;"
        )
        request = urllib.request.Request(
            overpass_url,
            data=query.encode("utf-8"),
            headers={"User-Agent": "saddlequest-dev/0.1 (Untergrund-Abgleich)"},
        )
        raw = _fetch_with_retry(request, timeout_s)
        data = json.loads(raw)
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(raw, encoding="utf-8")

    return ways_from_overpass_json(data)


#: Overpass-Selektoren der POI-Kategorien (§10.1). Was hier gefragt wird, muss
#: core.pois.poi_category_from_tags klassifizieren können — der Fixture-Test über
#: alle Kategorien hält beide Seiten synchron. `man_made=tower` bewusst nur mit
#: tower:type=observation (sonst kämen Strommasten und Wassertürme mit).
_POI_SELECTORS: tuple[str, ...] = (
    '["tourism"="viewpoint"]',
    '["natural"="peak"]',
    '["man_made"="tower"]["tower:type"="observation"]',
    '["man_made"="observation_tower"]',
    '["historic"="castle"]',
    '["historic"="fort"]',
    '["historic"="ruins"]',
    '["historic"="monument"]',
    '["historic"="memorial"]',
    '["natural"="waterfall"]',
    '["waterway"="waterfall"]',
    '["tourism"="artwork"]',
    '["tourism"="attraction"]',
)


def pois_from_overpass_json(data: dict) -> list[PoiCandidate]:
    """Reines Parsen: Overpass-JSON → PoiCandidate-Liste.

    Verarbeitet Nodes (lat/lon direkt) wie Ways/Relations (Schwerpunkt aus
    ``out center``). Elemente ohne interessante Kategorie oder ohne Koordinate
    entfallen still — der Aufrufer bekommt nur brauchbare POIs.
    """
    candidates: list[PoiCandidate] = []
    for element in data.get("elements", []):
        etype = element.get("type")
        if etype not in ("node", "way", "relation"):
            continue
        tags = element.get("tags", {})
        category = poi_category_from_tags(tags)
        if category is None:
            continue
        if etype == "node":
            lat, lon = element.get("lat"), element.get("lon")
        else:
            center = element.get("center") or {}
            lat, lon = center.get("lat"), center.get("lon")
        if lat is None or lon is None:
            continue
        candidates.append(
            PoiCandidate(
                osm_ref=f"{etype}/{element.get('id')}",
                category=category,
                name=tags.get("name"),
                latitude_deg=float(lat),
                longitude_deg=float(lon),
            )
        )
    return candidates


def fetch_pois(
    bbox: tuple[float, float, float, float],
    cache_dir: str | Path,
    overpass_url: str = DEFAULT_OVERPASS_URL,
    timeout_s: float = 25.0,
) -> list[PoiCandidate]:
    """Alle POI-Kategorien in der Bounding-Box (Süd, West, Nord, Ost), mit Cache.

    Kachel-basiertes Nachladen (§10.1): Der Aufrufer fragt je Kartenausschnitt an,
    das Ergebnis wird — wie bei ``fetch_ways`` — je Box genau einmal geholt und
    auf Platte gelegt. `out center` liefert für Flächen (Schloss als Way/Relation)
    einen Punkt, sodass jeder POI eine Koordinate hat.
    """
    south, west, north, east = bbox
    cache_dir = Path(cache_dir)
    cache_file = cache_dir / f"pois_{south:.4f}_{west:.4f}_{north:.4f}_{east:.4f}.json"

    if cache_file.exists():
        data = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        selectors = "".join(
            f"nwr{sel}({south:.6f},{west:.6f},{north:.6f},{east:.6f});"
            for sel in _POI_SELECTORS
        )
        query = f"[out:json][timeout:{int(timeout_s)}];({selectors});out center tags;"
        request = urllib.request.Request(
            overpass_url,
            data=query.encode("utf-8"),
            headers={"User-Agent": "saddlequest-dev/0.1 (POI-Erkundung)"},
        )
        raw = _fetch_with_retry(request, timeout_s)
        data = json.loads(raw)
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(raw, encoding="utf-8")

    return pois_from_overpass_json(data)


#: Overpass ist ein geteilter Gratis-Dienst: 429 (Rate-Limit) und 504
#: (überlastet) sind Normalbetrieb. EIN kurzer Nachschlag reicht im interaktiven
#: Upload-Pfad — die früheren 4 Versuche mit 30/60/90 s Wartezeit hätten den
#: Nutzer bis zu drei Minuten warten lassen. Bringt der Nachschlag nichts,
#: verbucht der Aufrufer die Fahrt best-effort ohne Belag, statt weiter zu warten.
_RETRY_STATUS = (429, 504)
_RETRY_WAIT_S = 3.0
_MAX_ATTEMPTS = 2


def _fetch_with_retry(request: urllib.request.Request, timeout_s: float) -> str:
    for attempt in range(1, _MAX_ATTEMPTS + 1):
        try:
            with urllib.request.urlopen(request, timeout=timeout_s) as response:
                return response.read().decode("utf-8")
        except urllib.error.HTTPError as err:
            if err.code not in _RETRY_STATUS or attempt == _MAX_ATTEMPTS:
                raise
            time.sleep(_RETRY_WAIT_S * attempt)
    raise AssertionError("unreachable")
