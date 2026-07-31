"""Höhen-Adapter: das Gelände-Relief um einen Ort holen (Open-Meteo, §9).

Wie der Wetter-Adapter: nur diese Datei spricht Netz/Platte, das Rechnen bleibt
rein (ohne Netz testbar). Quelle ist die kostenlose Open-Meteo **Elevation-API**
(kein Key): sie liefert die Höhe für bis zu 100 Koordinaten je Abruf.

Zweck: Für die standortbasierte Revier-Erkennung (Quest „am Anstieg" nur, wo es
Anstiege gibt) tasten wir ein kleines Raster um die Position ab und rechnen die
Höhenspanne. Höhen ändern sich nicht — der Platten-Cache trägt kein Datum, ein
Ort wird genau einmal geholt.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from math import cos, radians
from pathlib import Path

from ..core.constants import ELEVATION_GRID_HALF_STEPS, ELEVATION_GRID_STEP_DEG

DEFAULT_ELEVATION_URL = "https://api.open-meteo.com/v1/elevation"

_RETRY_STATUS = (429, 500, 502, 503, 504)
_RETRY_WAIT_S = 3.0
_MAX_ATTEMPTS = 2


def grid_points(
    latitude_deg: float,
    longitude_deg: float,
    step_deg: float = ELEVATION_GRID_STEP_DEG,
    half_steps: int = ELEVATION_GRID_HALF_STEPS,
) -> list[tuple[float, float]]:
    """Quadratisches Raster um den Ort. Der Längen-Schritt wird mit cos(Breite)
    gestreckt, damit die Maschen in km ungefähr quadratisch bleiben (nach Norden
    rücken die Längengrade zusammen)."""
    lon_step = step_deg / max(0.1, cos(radians(latitude_deg)))
    points: list[tuple[float, float]] = []
    for iy in range(-half_steps, half_steps + 1):
        for ix in range(-half_steps, half_steps + 1):
            points.append((latitude_deg + iy * step_deg, longitude_deg + ix * lon_step))
    return points


def relief_from_elevations(elevations: list[float]) -> float:
    """Reine Rechnung: Höhenspanne (max − min) über das Raster [m].

    Robust genug für die Zwei-Zustands-Frage flach/hügelig; eine einzelne
    Ausreißer-Höhe würde nur die hügelige Seite verstärken (die konservativ zu
    behandeln wir ohnehin in Kauf nehmen). Leere Liste → 0 (unbekannt → flach)."""
    vals = [e for e in elevations if e is not None]
    if not vals:
        return 0.0
    return max(vals) - min(vals)


def elevation_from_open_meteo_json(data: dict) -> list[float]:
    """Reines Parsen: Open-Meteo-Elevation-JSON → Liste der Höhen [m]."""
    elev = data.get("elevation")
    if not isinstance(elev, list):
        return []
    return [float(e) for e in elev if e is not None]


def fetch_relief(
    latitude_deg: float,
    longitude_deg: float,
    cache_dir: str | Path,
    elevation_url: str = DEFAULT_ELEVATION_URL,
    timeout_s: float = 20.0,
) -> float:
    """Gelände-Relief [m] am (gerundeten) Ort, mit Platten-Cache.

    Best-effort gedacht: Der Aufrufer (services) fängt Netzfehler ab und fällt
    dann auf die fahrtenbasierte Revier-Ableitung zurück. Position auf 0,05°
    (~5 km) gerundet — nahe Orte teilen sich denselben Cache, und das Raster ist
    ohnehin grob.
    """
    lat = round(latitude_deg, 2)
    lon = round(longitude_deg, 2)
    cache_dir = Path(cache_dir)
    cache_file = cache_dir / f"elevation_{lat:.2f}_{lon:.2f}.json"

    if cache_file.exists():
        data = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        points = grid_points(lat, lon)
        query = urllib.parse.urlencode(
            {
                "latitude": ",".join(f"{p[0]:.4f}" for p in points),
                "longitude": ",".join(f"{p[1]:.4f}" for p in points),
            }
        )
        request = urllib.request.Request(
            f"{elevation_url}?{query}",
            headers={"User-Agent": "saddlequest-dev/0.1 (Gelaende-Relief)"},
        )
        raw = _fetch_with_retry(request, timeout_s)
        data = json.loads(raw)
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(raw, encoding="utf-8")

    return relief_from_elevations(elevation_from_open_meteo_json(data))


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
