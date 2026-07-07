"""Tests für die Sensor-Extraktion (PROJECT.md §15: nur lesen, was da ist)."""

from datetime import datetime, timedelta, timezone

import pytest

from saddlequest.core.constants import POWER_COVERAGE_MIN
from saddlequest.core.models import TrackPoint
from saddlequest.core.sensors import has_usable_power, power_coverage, recorded_power_w

T0 = datetime(2026, 7, 1, 10, 0, 0, tzinfo=timezone.utc)


def _points(powers: list[float | None]) -> list[TrackPoint]:
    return [
        TrackPoint(
            time=T0 + timedelta(seconds=i),
            latitude_deg=52.0,
            longitude_deg=13.0,
            power_w=p,
        )
        for i, p in enumerate(powers)
    ]


def test_abdeckung_und_schwelle():
    assert power_coverage(_points([200.0, None, 200.0, 200.0])) == pytest.approx(0.75)
    assert power_coverage([]) == 0.0
    # Genau an der Schwelle zählt die Aufzeichnung als nutzbar.
    n = 10
    usable = _points([200.0] * int(n * POWER_COVERAGE_MIN) + [None] * (n - int(n * POWER_COVERAGE_MIN)))
    assert has_usable_power(usable)


def test_vereinzelte_werte_verdraengen_die_physik_nicht():
    sparse = _points([200.0] + [None] * 9)
    assert not has_usable_power(sparse)


def test_aufgezeichnete_serie_fuellt_luecken_mit_null():
    watts = recorded_power_w(_points([250.0, None, 180.5]))
    assert watts == [250.0, 0.0, 180.5]
