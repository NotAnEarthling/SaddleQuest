"""Wetter-Klassifikation einer Fahrt für die Achievements (PROJECT.md §11).

Rein funktional wie der Rest von ``core/``: Trackpunkte + Stundenwetter rein →
Meter je Bedingung, Gegenwind-Meter und Temperaturspanne raus. Das Netz (Abruf
der Wetterdaten) macht ``adapters/weather.py``; hier steckt nur die Deutung, und
die ist damit ohne Netz testbar (der Moat).

Die Einordnung folgt dem Track: für jeden Abschnitt zählt das Wetter der Stunde,
in der er gefahren wurde (Zeitstempel der Trackpunkte), am Ort der Fahrt. Das ist
eine bewusste Vereinfachung — Wetter je Einzelpunkt abzufragen wären hunderte
Anfragen; über die Fläche einer Tour variiert es kaum (§21).
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timezone

from .constants import WEATHER_HEADWIND_MIN_MS, WEATHER_RAIN_MIN_MM
from .models import TrackPoint
from .physics import haversine_m

#: WMO-Wettercodes (Open-Meteo). Nur die Grobklassen, die uns interessieren.
_SNOW_CODES = frozenset({71, 73, 75, 77, 85, 86})
_RAIN_CODES = frozenset({51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82, 95, 96, 99})
_CLEAR_CODES = frozenset({0, 1})  # wolkenlos / überwiegend klar


@dataclass(frozen=True, slots=True)
class HourWeather:
    """Wetter einer Stunde am Fahrt-Ort (vom Adapter aus Open-Meteo gebaut)."""

    weather_code: int
    temperature_c: float | None
    windspeed_ms: float | None
    winddirection_deg: float | None  # Richtung, aus der der Wind kommt (meteorologisch)
    precipitation_mm: float | None = None  # Niederschlag der Stunde [mm]


@dataclass(frozen=True, slots=True)
class RideWeather:
    """Wetter-Zusammenfassung einer Fahrt — Grundlage der Wetter-Achievements."""

    clear_m: float
    rain_m: float
    snow_m: float
    cloud_m: float  # bewölkt/neblig — weder klar noch Niederschlag
    headwind_m: float
    temperature_min_c: float | None
    temperature_max_c: float | None


def category_of(weather_code: int) -> str:
    """Grobklasse eines WMO-Codes: "snow" | "rain" | "clear" | "cloud"."""
    if weather_code in _SNOW_CODES:
        return "snow"
    if weather_code in _RAIN_CODES:
        return "rain"
    if weather_code in _CLEAR_CODES:
        return "clear"
    return "cloud"


def bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Anfangspeilung von Punkt 1 nach Punkt 2 in Grad (0 = Nord, 90 = Ost)."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dlambda = math.radians(lon2 - lon1)
    y = math.sin(dlambda) * math.cos(phi2)
    x = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(dlambda)
    return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0


def _hour_key(moment: datetime) -> datetime:
    """Zeitstempel auf die volle Stunde in naivem UTC — der Schlüssel des Stundenwetters."""
    if moment.tzinfo is not None:
        moment = moment.astimezone(timezone.utc).replace(tzinfo=None)
    return moment.replace(minute=0, second=0, microsecond=0)


def classify_weather(
    points: Sequence[TrackPoint],
    hourly: Mapping[datetime, HourWeather],
    *,
    headwind_min_ms: float = WEATHER_HEADWIND_MIN_MS,
    rain_min_mm: float = WEATHER_RAIN_MIN_MM,
) -> RideWeather:
    """Track + Stundenwetter → Meter je Bedingung, Gegenwind-Meter, Temperaturspanne.

    `hourly` bildet die volle Stunde (naives UTC) auf das Wetter ab. Abschnitte,
    für die keine Wetterstunde vorliegt, zählen nur zur Strecke, nicht zu einer
    Bedingung — nichts wird erfunden (§3).

    Regen/Schnee zählen nur bei SPÜRBAREM Niederschlag (≥ `rain_min_mm`), nicht
    schon beim bloßen Regen-Code: Das ERA5-Archiv vergibt Regen-Codes bereits bei
    feinstem Modell-Niesel, der real nicht fiel. Ohne echten Niederschlag gilt die
    Stunde als klar (Code 0/1) oder sonst als bewölkt-trocken.
    """
    clear_m = rain_m = snow_m = cloud_m = headwind_m = 0.0
    temps: list[float] = []

    for start, end in zip(points, points[1:]):
        hour = hourly.get(_hour_key(start.time))
        if hour is None:
            continue
        seg_m = haversine_m(
            start.latitude_deg, start.longitude_deg, end.latitude_deg, end.longitude_deg
        )
        if seg_m <= 0.0:
            continue

        precip = hour.precipitation_mm or 0.0
        code = hour.weather_code
        if precip >= rain_min_mm:
            # Spürbarer Niederschlag → Regen oder Schnee (Unterscheidung per Code).
            if code in _SNOW_CODES:
                snow_m += seg_m
            else:
                rain_m += seg_m
        elif code in _CLEAR_CODES:
            clear_m += seg_m
        else:
            # Auch ein Regen-/Niesel-Code OHNE echten Niederschlag zählt hier als
            # bewölkt-trocken — sonst würde ERA5-Modellniesel als Regen erscheinen.
            cloud_m += seg_m

        if hour.temperature_c is not None:
            temps.append(hour.temperature_c)

        # Gegenwind: Komponente des Windes ENTGEGEN der Fahrtrichtung. Der Wind
        # kommt aus `winddirection_deg`; fährt man ihm entgegen (Peilung ≈
        # Windherkunft), ist cos(Δ) positiv → Gegenwind.
        if hour.windspeed_ms is not None and hour.winddirection_deg is not None:
            travel = bearing_deg(
                start.latitude_deg, start.longitude_deg, end.latitude_deg, end.longitude_deg
            )
            delta = math.radians(travel - hour.winddirection_deg)
            component = hour.windspeed_ms * math.cos(delta)
            if component >= headwind_min_ms:
                headwind_m += seg_m

    return RideWeather(
        clear_m=clear_m,
        rain_m=rain_m,
        snow_m=snow_m,
        cloud_m=cloud_m,
        headwind_m=headwind_m,
        temperature_min_c=min(temps) if temps else None,
        temperature_max_c=max(temps) if temps else None,
    )


def segment_headwind_mps(
    points: Sequence[TrackPoint], hourly: Mapping[datetime, HourWeather]
) -> list[float | None]:
    """Gegenwind-Komponente je Segment [m/s] für `physics.estimate_ride_power`
    (§20 „Wind-Korrektur"): positiv = Gegenwind, negativ = Rückenwind.

    Index i beschreibt das Segment i-1 → i (dieselbe Konvention wie
    `estimate_ride_power`/`surfaces`; Index 0 ist ein nie gelesener
    Platzhalter). Dieselbe Peilung+cos(Δ)-Rechnung wie `classify_weather`,
    hier als Rohwert statt als Schwellenwert-Meter — die Physik braucht die
    Stärke, nicht nur ein Ja/Nein. None, wo keine Wetterstunde oder keine
    Windangabe vorliegt: `estimate_power_w` fällt dann auf windstill zurück,
    nichts wird erfunden (§3).
    """
    result: list[float | None] = [None]
    for start, end in zip(points, points[1:]):
        hour = hourly.get(_hour_key(start.time))
        if hour is None or hour.windspeed_ms is None or hour.winddirection_deg is None:
            result.append(None)
            continue
        travel = bearing_deg(
            start.latitude_deg, start.longitude_deg, end.latitude_deg, end.longitude_deg
        )
        delta = math.radians(travel - hour.winddirection_deg)
        result.append(hour.windspeed_ms * math.cos(delta))
    return result


# --- Radwetter-Vorhersage (§9/§11): wie gut ist ein Tag zum Fahren? ----------


@dataclass(frozen=True, slots=True)
class DailyForecast:
    """Tages-Vorhersage am Fahr-Ort (vom Adapter aus Open-Meteo gebaut)."""

    day: date
    weather_code: int
    temperature_max_c: float | None
    temperature_min_c: float | None
    precipitation_mm: float | None  # Tagessumme
    windspeed_max_ms: float | None


@dataclass(frozen=True, slots=True)
class Rideability:
    """Fahrbarkeit eines Tages: Punktzahl 0..100 und grobe Ampel."""

    score: int
    rating: str  # "good" | "ok" | "bad"


def rideability(fc: DailyForecast) -> Rideability:
    """Wie gut eignet sich ein Tag zum Radfahren? 100 = ideal, 0 = mies.

    Rein aus Regen, Wind und Temperatur — bewusst simpel und nachvollziehbar
    (Startwerte, §21). Regen wiegt am schwersten, dann Wind, dann Kälte/Hitze.
    """
    score = 100.0
    if fc.precipitation_mm is not None:
        # Regen dominiert: schon moderater Tagesregen (~8 mm) drückt in „bad".
        score -= min(75.0, fc.precipitation_mm * 9.0)
    if fc.windspeed_max_ms is not None and fc.windspeed_max_ms > 6.0:
        score -= min(35.0, (fc.windspeed_max_ms - 6.0) * 4.0)
    if fc.temperature_max_c is not None:
        if fc.temperature_max_c < 5.0:
            score -= min(30.0, (5.0 - fc.temperature_max_c) * 3.0)
        elif fc.temperature_max_c > 28.0:
            score -= min(30.0, (fc.temperature_max_c - 28.0) * 3.0)
    score = max(0.0, min(100.0, score))
    rating = "good" if score >= 75.0 else "ok" if score >= 45.0 else "bad"
    return Rideability(score=round(score), rating=rating)
