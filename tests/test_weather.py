"""Tests für die reine Wetter-Klassifikation (core/weather.py, §11)."""

from datetime import datetime, timezone

import pytest

from saddlequest.core.models import TrackPoint
from saddlequest.core.weather import (
    HourWeather,
    bearing_deg,
    category_of,
    classify_weather,
    segment_headwind_mps,
)

H = datetime(2026, 6, 15, 14, 0, 0, tzinfo=timezone.utc)  # volle Stunde, UTC


def _pt(lat: float, lon: float, minute: int = 0) -> TrackPoint:
    return TrackPoint(
        time=datetime(2026, 6, 15, 14, minute, 0, tzinfo=timezone.utc),
        latitude_deg=lat,
        longitude_deg=lon,
    )


# --- category_of --------------------------------------------------------------


@pytest.mark.parametrize(
    "code,expected",
    [(0, "clear"), (1, "clear"), (3, "cloud"), (45, "cloud"), (63, "rain"), (80, "rain"), (75, "snow"), (86, "snow")],
)
def test_category_of(code, expected):
    assert category_of(code) == expected


# --- bearing_deg --------------------------------------------------------------


def test_bearing_nord_und_ost():
    assert bearing_deg(52.0, 13.0, 52.01, 13.0) == pytest.approx(0.0, abs=0.5)  # Nord
    assert bearing_deg(52.0, 13.0, 52.0, 13.01) == pytest.approx(90.0, abs=0.5)  # Ost


# --- classify_weather ---------------------------------------------------------


def _hourly(code=61, temp=8.0, windspeed=None, winddir=None, precip=1.0):
    return {H.replace(tzinfo=None): HourWeather(code, temp, windspeed, winddir, precip)}


def test_regen_faehrt_in_die_regen_meter():
    points = [_pt(52.0, 13.0), _pt(52.001, 13.0)]  # ~111 m nach Norden
    res = classify_weather(points, _hourly(code=63, precip=1.0))  # echter Regen
    assert res.rain_m == pytest.approx(111.0, abs=3.0)
    assert res.snow_m == 0.0
    assert res.clear_m == 0.0
    assert res.temperature_min_c == 8.0
    assert res.temperature_max_c == 8.0


def test_schnee_und_klar():
    points = [_pt(52.0, 13.0), _pt(52.001, 13.0)]
    assert classify_weather(points, _hourly(code=75, precip=1.0)).snow_m > 0
    assert classify_weather(points, _hourly(code=0, precip=0.0)).clear_m > 0


def test_regencode_ohne_niederschlag_ist_bewoelkt():
    # ERA5-Modellniesel: Regen-Code, aber (fast) kein Niederschlag → NICHT Regen,
    # sondern bewölkt-trocken. Genau der Fall, der 64 „Regen"-km erzeugt hatte.
    points = [_pt(52.0, 13.0), _pt(52.001, 13.0)]
    res = classify_weather(points, _hourly(code=61, precip=0.1))  # unter Schwelle 0,5
    assert res.rain_m == 0.0
    assert res.cloud_m > 0


def test_gegenwind_zaehlt_nur_gegen_die_fahrtrichtung():
    # Fahrt nach Norden (Peilung 0). Wind kommt aus Norden (winddir 0), 6 m/s →
    # voller Gegenwind → die Strecke zählt als Gegenwind.
    points = [_pt(52.0, 13.0), _pt(52.001, 13.0)]
    gegen = classify_weather(points, _hourly(windspeed=6.0, winddir=0.0))
    assert gegen.headwind_m > 0

    # Wind aus Süden (winddir 180) → Rückenwind → kein Gegenwind.
    ruecken = classify_weather(points, _hourly(windspeed=6.0, winddir=180.0))
    assert ruecken.headwind_m == 0.0


def test_schwacher_wind_zaehlt_nicht():
    points = [_pt(52.0, 13.0), _pt(52.001, 13.0)]
    res = classify_weather(points, _hourly(windspeed=1.0, winddir=0.0))  # < Schwelle
    assert res.headwind_m == 0.0


def test_ohne_wetterstunde_kein_bucket():
    points = [_pt(52.0, 13.0), _pt(52.001, 13.0)]
    res = classify_weather(points, {})  # keine Wetterstunde
    assert (res.rain_m, res.snow_m, res.clear_m, res.cloud_m) == (0.0, 0.0, 0.0, 0.0)
    assert res.temperature_min_c is None


# --- segment_headwind_mps (§20, Windkorrektur für die Physik) -----------------


def test_headwind_erster_eintrag_ist_platzhalter():
    points = [_pt(52.0, 13.0), _pt(52.001, 13.0)]
    result = segment_headwind_mps(points, _hourly(windspeed=6.0, winddir=0.0))
    assert len(result) == len(points)
    assert result[0] is None


def test_headwind_voller_gegenwind_positiv():
    # Fahrt nach Norden, Wind aus Norden (kommt einem entgegen) -> Gegenwind.
    points = [_pt(52.0, 13.0), _pt(52.001, 13.0)]
    result = segment_headwind_mps(points, _hourly(windspeed=6.0, winddir=0.0))
    assert result[1] == pytest.approx(6.0, abs=0.1)


def test_headwind_voller_rueckenwind_negativ():
    # Wind aus Süden -> schiebt von hinten -> negative Komponente.
    points = [_pt(52.0, 13.0), _pt(52.001, 13.0)]
    result = segment_headwind_mps(points, _hourly(windspeed=6.0, winddir=180.0))
    assert result[1] == pytest.approx(-6.0, abs=0.1)


def test_headwind_ohne_wetterstunde_none():
    points = [_pt(52.0, 13.0), _pt(52.001, 13.0)]
    assert segment_headwind_mps(points, {}) == [None, None]


def test_headwind_ohne_windangabe_none():
    points = [_pt(52.0, 13.0), _pt(52.001, 13.0)]
    hourly = _hourly(windspeed=None, winddir=None)
    assert segment_headwind_mps(points, hourly) == [None, None]


# --- Adapter: reines Parsen des Open-Meteo-JSON (kein Netz) ------------------

from saddlequest.adapters.weather import hourly_from_open_meteo_json  # noqa: E402

_OPEN_METEO_FIXTURE = {
    "hourly": {
        "time": ["2026-06-15T13:00", "2026-06-15T14:00", "2026-06-15T15:00"],
        "weathercode": [3, 63, None],  # bewölkt, Regen, fehlend → entfällt
        "temperature_2m": [17.2, 15.8, 16.0],
        "windspeed_10m": [4.1, 5.5, 6.0],
        "winddirection_10m": [270, 200, 210],
        "precipitation": [0.0, 1.2, 0.3],
    }
}


def test_open_meteo_parsen():
    hourly = hourly_from_open_meteo_json(_OPEN_METEO_FIXTURE)
    assert len(hourly) == 2  # die None-Code-Stunde entfällt
    h14 = hourly[datetime(2026, 6, 15, 14, 0)]
    assert h14.weather_code == 63
    assert h14.temperature_c == 15.8
    assert h14.windspeed_ms == 5.5
    assert h14.winddirection_deg == 200
    assert h14.precipitation_mm == 1.2


def test_open_meteo_leer():
    assert hourly_from_open_meteo_json({}) == {}


# --- Radwetter-Vorhersage (§9/§11) ------------------------------------------

from datetime import date as _date  # noqa: E402

from saddlequest.adapters.weather import forecast_from_open_meteo_json  # noqa: E402
from saddlequest.core.weather import DailyForecast, rideability  # noqa: E402


def test_rideability_guter_tag():
    r = rideability(DailyForecast(_date(2026, 7, 1), 1, 22.0, 12.0, 0.0, 3.0))
    assert r.score >= 90
    assert r.rating == "good"


def test_rideability_regentag_ist_schlecht():
    r = rideability(DailyForecast(_date(2026, 7, 1), 63, 15.0, 10.0, 12.0, 5.0))  # 12 mm
    assert r.rating == "bad"


def test_rideability_wind_senkt_score():
    calm = rideability(DailyForecast(_date(2026, 7, 1), 1, 20.0, 10.0, 0.0, 3.0)).score
    windy = rideability(DailyForecast(_date(2026, 7, 1), 1, 20.0, 10.0, 0.0, 13.0)).score
    assert windy < calm


_FORECAST_FIXTURE = {
    "daily": {
        "time": ["2026-07-01", "2026-07-02"],
        "weathercode": [1, 63],
        "temperature_2m_max": [22.0, 16.0],
        "temperature_2m_min": [12.0, 10.0],
        "precipitation_sum": [0.0, 8.0],
        "windspeed_10m_max": [3.0, 7.0],
    }
}


def test_forecast_parsen():
    fcs = forecast_from_open_meteo_json(_FORECAST_FIXTURE)
    assert len(fcs) == 2
    assert fcs[0].day == _date(2026, 7, 1)
    assert fcs[1].precipitation_mm == 8.0
    assert fcs[1].weather_code == 63
