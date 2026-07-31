"""Wetter-Adapter: historisches Stundenwetter zu einer Fahrt holen (Open-Meteo).

Wie der Overpass-Adapter: nur diese Datei spricht Netz/Platte, das Parsen des
JSON ist als reine Funktion abgetrennt (ohne Netz testbar). Quelle ist die
kostenlose Open-Meteo **Archiv-API** (kein API-Key). Jede (gerundete) Position +
Datum wird nur einmal geholt und auf Platte gelegt — Wetter der Vergangenheit
ändert sich nicht.
"""

from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime
from pathlib import Path

from ..core.weather import DailyForecast, HourWeather

DEFAULT_ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
DEFAULT_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

_HOURLY_VARS = "weathercode,temperature_2m,windspeed_10m,winddirection_10m,precipitation"
_DAILY_VARS = "weathercode,temperature_2m_max,temperature_2m_min,precipitation_sum,windspeed_10m_max"

#: Kurzmarke der abgefragten Variablen im Cache-Dateinamen. Ändert sich die
#: Variablenliste, ändert sich die Marke — alte Cache-Dateien werden dadurch
#: NICHT mehr getroffen und frisch nachgeholt.
_VARS_TAG = hashlib.sha1(_HOURLY_VARS.encode("utf-8")).hexdigest()[:8]
_FORECAST_TAG = hashlib.sha1(_DAILY_VARS.encode("utf-8")).hexdigest()[:8]

_RETRY_STATUS = (429, 500, 502, 503, 504)
_RETRY_WAIT_S = 3.0
_MAX_ATTEMPTS = 2


def hourly_from_open_meteo_json(data: dict) -> dict[datetime, HourWeather]:
    """Reines Parsen: Open-Meteo-JSON → {volle Stunde (naiv UTC) → HourWeather}.

    Fehlende Einzelwerte (null in einem Kanal) bleiben None — nichts erfinden (§3).
    Ohne Wettercode ist die Stunde nicht einordenbar und entfällt.
    """
    hourly = data.get("hourly") or {}
    times = hourly.get("time") or []
    codes = hourly.get("weathercode") or []
    temps = hourly.get("temperature_2m") or []
    winds = hourly.get("windspeed_10m") or []
    dirs = hourly.get("winddirection_10m") or []
    precip = hourly.get("precipitation") or []

    result: dict[datetime, HourWeather] = {}
    for i, stamp in enumerate(times):
        code = codes[i] if i < len(codes) else None
        if code is None:
            continue
        # timezone=UTC → naive ISO-Strings wie "2026-06-15T14:00".
        moment = datetime.fromisoformat(stamp).replace(minute=0, second=0, microsecond=0)
        result[moment] = HourWeather(
            weather_code=int(code),
            temperature_c=(temps[i] if i < len(temps) else None),
            windspeed_ms=(winds[i] if i < len(winds) else None),
            winddirection_deg=(dirs[i] if i < len(dirs) else None),
            precipitation_mm=(precip[i] if i < len(precip) else None),
        )
    return result


def fetch_weather(
    latitude_deg: float,
    longitude_deg: float,
    start: date,
    end: date,
    cache_dir: str | Path,
    archive_url: str = DEFAULT_ARCHIVE_URL,
    timeout_s: float = 20.0,
) -> dict[datetime, HourWeather]:
    """Stundenwetter am (gerundeten) Ort für den Datumsbereich, mit Platten-Cache.

    Die Position wird auf 0,1° gerundet (~11 km) — das Wettergitter ist ohnehin
    grob, und so teilen sich nahe Fahrten denselben Cache. Best-effort gedacht:
    Der Aufrufer (services.process_upload) fängt Netzfehler ab und verbucht die
    Fahrt dann eben ohne Wetter.
    """
    lat = round(latitude_deg, 1)
    lon = round(longitude_deg, 1)
    cache_dir = Path(cache_dir)
    cache_file = (
        cache_dir
        / f"weather_{_VARS_TAG}_{lat:.1f}_{lon:.1f}_{start.isoformat()}_{end.isoformat()}.json"
    )

    if cache_file.exists():
        data = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        query = urllib.parse.urlencode(
            {
                "latitude": lat,
                "longitude": lon,
                "start_date": start.isoformat(),
                "end_date": end.isoformat(),
                "hourly": _HOURLY_VARS,
                "windspeed_unit": "ms",
                "timezone": "UTC",
            }
        )
        request = urllib.request.Request(
            f"{archive_url}?{query}",
            headers={"User-Agent": "saddlequest-dev/0.1 (Wetter-Achievements)"},
        )
        raw = _fetch_with_retry(request, timeout_s)
        data = json.loads(raw)
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(raw, encoding="utf-8")

    return hourly_from_open_meteo_json(data)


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


def forecast_from_open_meteo_json(data: dict) -> list[DailyForecast]:
    """Reines Parsen: Open-Meteo-Forecast-JSON → Tages-Vorhersagen."""
    daily = data.get("daily") or {}
    days = daily.get("time") or []
    codes = daily.get("weathercode") or []
    tmax = daily.get("temperature_2m_max") or []
    tmin = daily.get("temperature_2m_min") or []
    psum = daily.get("precipitation_sum") or []
    wmax = daily.get("windspeed_10m_max") or []

    out: list[DailyForecast] = []
    for i, stamp in enumerate(days):
        code = codes[i] if i < len(codes) else None
        if code is None:
            continue
        out.append(
            DailyForecast(
                day=date.fromisoformat(stamp),
                weather_code=int(code),
                temperature_max_c=(tmax[i] if i < len(tmax) else None),
                temperature_min_c=(tmin[i] if i < len(tmin) else None),
                precipitation_mm=(psum[i] if i < len(psum) else None),
                windspeed_max_ms=(wmax[i] if i < len(wmax) else None),
            )
        )
    return out


def fetch_forecast(
    latitude_deg: float,
    longitude_deg: float,
    days: int,
    cache_dir: str | Path,
    forecast_url: str = DEFAULT_FORECAST_URL,
    timeout_s: float = 20.0,
) -> list[DailyForecast]:
    """Tages-Vorhersage am (gerundeten) Ort, mit Platten-Cache je Tag.

    Der Cache-Dateiname trägt das heutige Datum → die Vorhersage wird einmal am
    Tag frisch geholt (für eine „gute/schlechte Tage"-Leiste genau genug), ohne
    Open-Meteo bei jedem Aufruf zu belästigen. Best-effort wie der Archiv-Abruf.
    """
    lat = round(latitude_deg, 1)
    lon = round(longitude_deg, 1)
    cache_dir = Path(cache_dir)
    cache_file = (
        cache_dir / f"forecast_{_FORECAST_TAG}_{lat:.1f}_{lon:.1f}_{date.today().isoformat()}_{days}.json"
    )

    if cache_file.exists():
        data = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        query = urllib.parse.urlencode(
            {
                "latitude": lat,
                "longitude": lon,
                "daily": _DAILY_VARS,
                "windspeed_unit": "ms",
                "timezone": "UTC",
                "forecast_days": max(1, min(16, days)),
            }
        )
        request = urllib.request.Request(
            f"{forecast_url}?{query}",
            headers={"User-Agent": "saddlequest-dev/0.1 (Radwetter)"},
        )
        raw = _fetch_with_retry(request, timeout_s)
        data = json.loads(raw)
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(raw, encoding="utf-8")

    return forecast_from_open_meteo_json(data)
