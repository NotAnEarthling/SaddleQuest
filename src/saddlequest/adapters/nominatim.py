"""Geocoding-Adapter: Ortsname → Koordinaten (PROJECT.md §10.2, Navigation).

Für „fahr mich zum Hauptbahnhof": aus einem Suchtext werden Kandidaten mit
Koordinaten. Das wege-folgende Routing dorthin macht BRouter (adapters/brouter);
dieser Adapter liefert nur den Zielpunkt.

Warum extern: Ein Geocoder (Nominatim/Photon) braucht den ganzen OSM-Datensatz +
viel RAM/Platte — auf dem Pi 3 B+ nicht hostbar. Darum ein kleiner Aufruf an das
öffentliche Nominatim, mit gültigem User-Agent (Policy-Pflicht) und Platten-Cache
wie beim Kachel-/Overpass-Proxy. Der Standort geht nur GROB gerundet als Bias-Box
mit (nicht die genaue Position, §15). Nur diese Datei spricht Netz/Platte; Parsen
und URL-Bau sind rein und ohne Netz testbar.
"""

from __future__ import annotations

import hashlib
import json
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

DEFAULT_NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"

#: Policy-Pflicht: identifizierbarer User-Agent mit Kontakt.
_USER_AGENT = (
    "Saddlequest/0.1 (self-hosted Fahrrad-RPG; "
    "https://git.freebananas.org/nils/Saddlequest)"
)


class NominatimError(Exception):
    """Geocoding fehlgeschlagen — Netzfehler oder unverständliche Antwort."""


@dataclass(frozen=True, slots=True)
class GeoResult:
    """Ein Suchtreffer: kurzer Name, volle Bezeichnung, Koordinate."""

    name: str
    label: str
    lat: float
    lon: float


def build_search_url(
    query: str,
    *,
    base_url: str = DEFAULT_NOMINATIM_URL,
    near: tuple[float, float] | None = None,
    limit: int = 5,
) -> str:
    """Nominatim-Such-URL. Rein.

    ``near`` (lat, lon) wird — GROB auf ~1 km gerundet — als Bias-Box angehängt
    (``viewbox`` + ``bounded=0``: bevorzugt Nahes, schließt Fernes aber nicht aus),
    damit „Hauptbahnhof" den in der Nähe findet, nicht irgendeinen weltweit.
    """
    params: dict[str, object] = {"q": query, "format": "jsonv2", "limit": max(1, limit)}
    if near is not None:
        lat = round(near[0], 2)
        lon = round(near[1], 2)
        d = 0.5  # ~50 km Bias-Box um die grob gerundete Position
        params["viewbox"] = f"{lon - d},{lat + d},{lon + d},{lat - d}"
        params["bounded"] = 0
    return f"{base_url}?{urllib.parse.urlencode(params)}"


def parse_results(data: object) -> list[GeoResult]:
    """Nominatim-jsonv2-Liste → GeoResult[]. Rein.

    Erwartet eine Liste von Objekten mit ``lat``/``lon`` und Name-Feldern. Einträge
    ohne brauchbare Koordinate werden übersprungen; falscher Typ → NominatimError.
    """
    if not isinstance(data, list):
        raise NominatimError(f"Unerwartete Nominatim-Antwort: {data!r:.200}")
    out: list[GeoResult] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        try:
            lat = float(item["lat"])
            lon = float(item["lon"])
        except (KeyError, TypeError, ValueError):
            continue
        label = str(item.get("display_name") or item.get("name") or "")
        name = str(item.get("name") or label.split(",", 1)[0])
        out.append(GeoResult(name=name, label=label, lat=lat, lon=lon))
    return out


def _http_get(url: str, timeout_s: float) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response:
            return response.read()
    except urllib.error.URLError as err:
        raise NominatimError(str(err)) from err


def geocode(
    query: str,
    cache_dir: str | Path,
    *,
    near: tuple[float, float] | None = None,
    limit: int = 5,
    base_url: str = DEFAULT_NOMINATIM_URL,
    timeout_s: float = 10.0,
    http_get: Callable[[str, float], bytes] = _http_get,
) -> list[GeoResult]:
    """Suchtext → Treffer, aus dem Platten-Cache, sonst einmal geholt.

    Leerer Suchtext → leere Liste (kein Aufruf). ``http_get`` ist injizierbar
    (Tests ohne Netz). Wirft NominatimError bei Netzfehler.
    """
    query = query.strip()
    if not query:
        return []
    url = build_search_url(query, base_url=base_url, near=near, limit=limit)

    cache_dir = Path(cache_dir)
    tag = hashlib.sha1(url.encode("utf-8")).hexdigest()[:16]
    cache_file = cache_dir / "geocode" / f"{tag}.json"
    if cache_file.exists():
        raw = cache_file.read_bytes()
    else:
        raw = http_get(url, timeout_s)
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        cache_file.write_bytes(raw)

    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, ValueError) as err:
        raise NominatimError("Nominatim-Antwort kein JSON") from err
    return parse_results(data)
