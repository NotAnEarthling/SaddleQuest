"""Kalender-Anbindung und Wettervorhersage für die Planung.

Teil der Service-Schicht (api/services/, s. dortiges __init__.py)."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from datetime import date, timedelta
from pathlib import Path


from ...adapters.calendar import CalendarError, busy_days_from_ics
from ...core.weather import rideability
from ...db.models import Ride as RideRow
from ...db.models import User as UserRow
from . import extern

logger = logging.getLogger(__name__)


def _last_ride_location(rides: Sequence[RideRow]) -> tuple[float, float] | None:
    """Startpunkt der jüngsten Fahrt MIT Track — das „Fahrgebiet" fürs Radwetter."""
    for ride in sorted(rides, key=lambda r: (r.start_time, r.id), reverse=True):
        data = ride.track.data if ride.track is not None else None
        lats = (data or {}).get("lat") or []
        lons = (data or {}).get("lon") or []
        if lats and lons:
            return (lats[0], lons[0])
    return None


def calendar_busy_days(
    user: UserRow, cache_dir: Path, start: date, end: date
) -> set[date]:
    """Belegte Tage aus dem verbundenen Kalender (§9), best-effort.

    Kein Kalender hinterlegt oder Feed gerade nicht abrufbar → leere Menge: die
    Empfehlung fällt dann still auf reines Wetter + Wochentags-Verfügbarkeit
    zurück, statt zu scheitern.
    """
    url = user.calendar_ics_url
    if not url:
        return set()
    try:
        ics = extern.fetch_ics(url, cache_dir)
        return busy_days_from_ics(ics, start, end)
    except (CalendarError, OSError, ValueError) as exc:
        logger.warning("Kalender übersprungen (%s): %s", type(exc).__name__, exc)
        return set()


def connect_calendar(session, user: UserRow, url: str, cache_dir: Path) -> None:
    """ICS-Adresse prüfen und verbinden (§9).

    Wird die Adresse angenommen, muss sie *jetzt* abrufbar und lesbar sein — so
    bekommt der Nutzer sofort „verbunden" oder einen klaren Fehler, statt später
    still zu scheitern. Wirft CalendarError bei unsicherer/unerreichbarer URL.
    """
    ics = extern.fetch_ics(url, cache_dir)  # wirft CalendarError; prüft auch die URL (SSRF)
    today = date.today()
    busy_days_from_ics(ics, today, today + timedelta(days=14))  # muss parsebar sein
    user.calendar_ics_url = url
    session.commit()


def disconnect_calendar(session, user: UserRow) -> None:
    """Kalender trennen (§9): Adresse löschen, Empfehlung ignoriert Termine wieder."""
    user.calendar_ics_url = None
    session.commit()


def weather_forecast(
    session,
    user: UserRow,
    cache_dir: Path,
    days: int = 7,
    location: tuple[float, float] | None = None,
) -> list[dict]:
    """Radwetter der nächsten Tage am Fahrgebiet (§9/§11) — gute/schlechte Tage.

    `location` (§9): expliziter Ort (GPS-Knopf „ich fahre HIER") — so folgt die
    Vorhersage demselben Ort wie die Quests. Ohne ihn der Start der jüngsten
    Fahrt mit Track (kein Standort-Dialog nötig). Ohne beides gibt es (noch) kein
    Fahrgebiet → leere Liste. Best-effort: ein Netzfehler liefert leer, statt die
    Seite zu sprengen. Ist ein Kalender verbunden, markiert `calendar_busy` die
    durch Termine belegten Tage.
    """
    location = location or _last_ride_location(list(user.rides))
    if location is None:
        return []
    try:
        forecasts = extern.fetch_forecast(location[0], location[1], days, cache_dir)
    except (OSError, ValueError) as exc:
        logger.warning("Vorhersage übersprungen (%s): %s", type(exc).__name__, exc)
        return []
    if forecasts:
        busy = calendar_busy_days(user, cache_dir, forecasts[0].day, forecasts[-1].day)
    else:
        busy = set()
    result: list[dict] = []
    for fc in forecasts:
        r = rideability(fc)
        result.append(
            {
                "date": fc.day.isoformat(),
                "weather_code": fc.weather_code,
                "temp_max_c": fc.temperature_max_c,
                "temp_min_c": fc.temperature_min_c,
                "precip_mm": fc.precipitation_mm,
                "wind_max_ms": fc.windspeed_max_ms,
                "score": r.score,
                "rating": r.rating,
                "calendar_busy": fc.day in busy,
            }
        )
    return result


# --- Automatische Quest-Routen (§10.2) ----------------------------------------
