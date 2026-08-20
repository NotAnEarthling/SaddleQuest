"""OSM-Kachel-Proxy mit Platten-Cache (§15: Standortdaten nur Nutzer + Website).

Warum überhaupt proxen? Die Fahrt-Detailkarte (Leaflet) braucht
Hintergrund-Kacheln. Zöge der Browser sie direkt von tile.openstreetmap.org,
sähe ein Dritter am angefragten Ausschnitt grob, wo der Nutzer fährt —
Standortdaten gehören aber nur Nutzer + Website (§15, Entscheidung 2026-07-15).
Also holt der Pi die Kacheln und liefert sie unter der EIGENEN Origin aus:
OSM sieht nur eine Adresse und keine Zuordnung zu einem Nutzer, und die
eigentliche Route (der gespeicherte Track) verlässt die Website ohnehin nie.

Platten-Cache wie beim Overpass-Adapter (overpass.py): Kacheln ändern sich
langsam, und OSMs Tile-Usage-Policy verlangt schonenden, gecachten Zugriff mit
gültigem User-Agent — genau das tut dieser Proxy. Nur diese Datei spricht
Netz/Platte; die Koordinaten-Prüfung ist rein und ohne Netz testbar.
"""

from __future__ import annotations

import hashlib
import urllib.error
import urllib.request
from pathlib import Path

#: Dunkle, LABEL-FREIE Rasterkacheln von CARTO (gratis, kein API-Key). Bewusst
#: ohne Beschriftung — die Home-Karte soll „nur Wege", die Namen stören den
#: Spiel-Look. Same-origin über unseren Proxy (der Browser sieht nur den Pi).
#: Attribution © OpenStreetMap © CARTO. Ein fester Subdomain-Host reicht ({s}
#: wäre im Template nicht auflösbar). Umstellbar über url_template.
DEFAULT_TILE_URL_TEMPLATE = "https://a.basemaps.cartocdn.com/dark_nolabels/{z}/{x}/{y}.png"

#: OSM liefert Rasterkacheln bis Zoomstufe 19.
MAX_TILE_ZOOM = 19

#: Identifiziert die App gegenüber OSM (Policy-Pflicht). Kontakt über das Repo.
_USER_AGENT = (
    "Saddlequest/0.1 (self-hosted Fahrrad-RPG; "
    "https://git.freebananas.org/nils/Saddlequest)"
)


class TileError(Exception):
    """Kachel nicht ladbar — Netzfehler oder (abgefangen) ungültige Koordinaten."""


def valid_tile(z: int, x: int, y: int) -> bool:
    """Liegt (z, x, y) im gültigen Slippy-Map-Raster? 2^z Kacheln je Achse.

    Wichtig, bevor irgendetwas ans Netz geht: verhindert sinnlose Fremd-Requests
    (und damit, dass der Proxy als Weiterleitung für Unfug missbraucht wird).
    """
    if not 0 <= z <= MAX_TILE_ZOOM:
        return False
    n = 1 << z
    return 0 <= x < n and 0 <= y < n


def fetch_tile(
    z: int,
    x: int,
    y: int,
    cache_dir: str | Path,
    *,
    url_template: str = DEFAULT_TILE_URL_TEMPLATE,
    timeout_s: float = 10.0,
) -> bytes:
    """PNG-Bytes einer OSM-Kachel — aus dem Platten-Cache, sonst einmal geholt.

    Wirft TileError bei ungültigen Koordinaten oder Netzfehler; der Endpoint
    macht daraus 400 bzw. 502, und Leaflet zeigt an der Stelle eine leere
    Kachel statt die Karte abbrechen zu lassen.
    """
    if not valid_tile(z, x, y):
        raise TileError(f"Ungültige Kachel-Koordinaten z={z} x={x} y={y}")

    cache_dir = Path(cache_dir)
    # Cache pro Quelle/Stil getrennt: ein Wechsel des url_template (z. B. von
    # beschriftet auf label-frei) vermischt so nicht alte mit neuen Kacheln.
    tag = hashlib.sha1(url_template.encode("utf-8")).hexdigest()[:12]
    cache_file = cache_dir / tag / str(z) / str(x) / f"{y}.png"
    if cache_file.exists():
        return cache_file.read_bytes()

    request = urllib.request.Request(
        url_template.format(z=z, x=x, y=y),
        headers={"User-Agent": _USER_AGENT},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response:
            data = response.read()
    except urllib.error.URLError as err:
        raise TileError(str(err)) from err

    cache_file.parent.mkdir(parents=True, exist_ok=True)
    cache_file.write_bytes(data)
    return data
