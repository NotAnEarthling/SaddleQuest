"""Tests für die reine Strava-Streams -> Ride-Abbildung (core/strava.py).

Kein Netz, kein OAuth — nur die Index-synchrone Abbildung der Strava-Streams auf
die interne Ride-Struktur. Streams werden im Code als schlichte Dicts gestellt.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from saddlequest.core.strava import ride_from_streams

_START = datetime(2026, 7, 11, 11, 40, 36, tzinfo=timezone.utc)


def _streams(n: int = 4):
    return {
        "time": [i * 2 for i in range(n)],                 # Sekunden ab Start
        "latlng": [[48.0 + i * 0.001, 8.0 + i * 0.001] for i in range(n)],
        "altitude": [44.8 + i for i in range(n)],
        "heartrate": [130 + i for i in range(n)],
        "watts": [200 + i for i in range(n)],
        "velocity_smooth": [3.3 + i * 0.1 for i in range(n)],
    }


def test_grundabbildung_alle_felder():
    ride = ride_from_streams(_streams(4), _START)
    assert ride.source_format == "strava"
    assert len(ride.points) == 4
    p0 = ride.points[0]
    assert p0.time == _START
    assert p0.latitude_deg == pytest.approx(48.0)
    assert p0.longitude_deg == pytest.approx(8.0)
    assert p0.elevation_m == pytest.approx(44.8)
    assert p0.speed_mps == pytest.approx(3.3)
    assert p0.heart_rate_bpm == 130
    assert p0.power_w == pytest.approx(200.0)


def test_zeiten_relativ_zu_start_utc_und_dauer():
    ride = ride_from_streams(_streams(4), _START)
    assert [p.time for p in ride.points] == [
        _START + timedelta(seconds=off) for off in (0, 2, 4, 6)
    ]
    assert ride.duration == timedelta(seconds=6)
    for p in ride.points:
        assert p.time.utcoffset().total_seconds() == 0


def test_naive_startzeit_gilt_als_utc():
    naive = datetime(2026, 7, 11, 11, 40, 36)
    ride = ride_from_streams(_streams(2), naive)
    assert ride.start_time == _START


def test_geschaetzte_watt_werden_verworfen():
    # device_watts == False -> power_is_measured=False: keine Schätzwatt als Messung.
    ride = ride_from_streams(_streams(3), _START, power_is_measured=False)
    assert all(p.power_w is None for p in ride.points)
    assert not ride.has_power
    # HF bleibt unberührt
    assert ride.has_heart_rate


def test_fehlende_sensoren_bleiben_none():
    streams = {
        "time": [0, 1, 2],
        "latlng": [[48.0, 8.0], [48.001, 8.001], [48.002, 8.002]],
        # keine altitude/heartrate/watts/velocity
    }
    ride = ride_from_streams(streams, _START)
    assert len(ride.points) == 3
    assert all(p.elevation_m is None for p in ride.points)
    assert all(p.speed_mps is None for p in ride.points)
    assert not ride.has_heart_rate
    assert not ride.has_power


def test_punkte_ohne_position_werden_uebersprungen():
    streams = {
        "time": [0, 1, 2],
        "latlng": [[48.0, 8.0], None, [48.002, 8.002]],  # Lücke ohne GPS-Fix
        "heartrate": [130, 131, 132],
    }
    ride = ride_from_streams(streams, _START)
    assert len(ride.points) == 2
    assert [p.heart_rate_bpm for p in ride.points] == [130, 132]


def test_indoor_ohne_positionen_wirft():
    # Rolle/Indoor: time vorhanden, aber latlng leer -> keine verwertbaren Punkte.
    streams = {"time": [0, 1, 2], "latlng": [], "watts": [200, 210, 220]}
    with pytest.raises(ValueError, match="keine verwertbaren Punkte"):
        ride_from_streams(streams, _START)
