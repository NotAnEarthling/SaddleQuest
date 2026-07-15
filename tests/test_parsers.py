"""Tests für den FIT-/GPX-Parser (Schritt 1 des Domänen-Kerns)."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from saddlequest.core.parsers import parse_gpx, parse_ride

SAMPLE_GPX = Path(__file__).parent / "data" / "sample.gpx"


@pytest.fixture()
def ride():
    return parse_gpx(SAMPLE_GPX)


def test_alle_punkte_eingelesen(ride):
    assert len(ride.points) == 5
    assert ride.name == "Testfahrt Grunewald"
    assert ride.source_format == "gpx"


def test_erster_punkt_vollstaendig(ride):
    p = ride.points[0]
    assert p.time == datetime(2026, 7, 1, 10, 0, 0, tzinfo=timezone.utc)
    assert p.latitude_deg == pytest.approx(52.52)
    assert p.longitude_deg == pytest.approx(13.405)
    assert p.elevation_m == pytest.approx(34.0)


def test_zeiten_utc_und_chronologisch(ride):
    for p in ride.points:
        assert p.time.tzinfo is not None
        assert p.time.utcoffset().total_seconds() == 0
    times = [p.time for p in ride.points]
    assert times == sorted(times)
    assert ride.duration == timedelta(seconds=40)


def test_herzfrequenz_nur_wo_vorhanden(ride):
    # Die ersten drei Punkte tragen eine gpxtpx:hr-Extension, die letzten zwei nicht.
    assert [p.heart_rate_bpm for p in ride.points] == [120, 128, 134, None, None]
    assert ride.has_heart_rate


def test_power_fehlt_in_beispieldatei(ride):
    assert all(p.power_w is None for p in ride.points)
    assert not ride.has_power


def test_gpx_kennt_keine_geschwindigkeit(ride):
    # Geschwindigkeit wird erst im Physik-Modul aus Positionsdeltas abgeleitet.
    assert all(p.speed_mps is None for p in ride.points)


def test_parse_ride_dispatch_gpx():
    ride = parse_ride(SAMPLE_GPX)
    assert ride.source_format == "gpx"


def test_parse_ride_unbekanntes_format(tmp_path):
    bogus = tmp_path / "fahrt.kml"  # .gpx/.fit/.tcx sind unterstützt, .kml nicht
    bogus.write_text("<xml/>")
    with pytest.raises(ValueError, match="Nicht unterstütztes Dateiformat"):
        parse_ride(bogus)
