"""Alle Netz-Zugriffe der Service-Schicht an EINER Stelle.

Die Service-Module rufen Adapter nicht direkt auf, sondern als
`extern.fetch_weather(...)`. So ersetzt ein Test (oder die hermetische
Test-Fixture in tests/test_api.py) einen Netz-Zugriff mit einem einzigen
`monkeypatch.setattr(services.extern, "fetch_weather", ...)` — egal, wie viele
Module ihn benutzen. Ein direkter Import in einem Modul würde daran vorbei
weiter ins echte Netz gehen.
"""

from ...adapters.brouter import fetch_route
from ...adapters.calendar import fetch_ics
from ...adapters.elevation import fetch_relief
from ...adapters.intervals_icu import check_api_key as intervals_check_key
from ...adapters.intervals_icu import push_planned_workout as intervals_push_workout
from ...adapters.overpass import fetch_pois, fetch_ways
from ...adapters.weather import fetch_forecast, fetch_weather

__all__ = [
    "fetch_forecast",
    "fetch_ics",
    "intervals_check_key",
    "intervals_push_workout",
    "fetch_pois",
    "fetch_relief",
    "fetch_route",
    "fetch_ways",
    "fetch_weather",
]
