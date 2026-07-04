"""Tests für den Overpass-Adapter — nur die reinen Teile (kein Netzwerk)."""

from datetime import datetime, timezone

import pytest

from saddlequest.adapters.overpass import track_bbox, ways_from_overpass_json
from saddlequest.core.constants import Surface
from saddlequest.core.models import TrackPoint

T0 = datetime(2026, 7, 1, 10, 0, 0, tzinfo=timezone.utc)

OVERPASS_FIXTURE = {
    "elements": [
        {
            "type": "way",
            "id": 1,
            "tags": {"highway": "residential", "surface": "asphalt"},
            "geometry": [{"lat": 52.0, "lon": 13.0}, {"lat": 52.001, "lon": 13.0}],
        },
        {
            "type": "way",
            "id": 2,
            "tags": {"highway": "track"},  # kein surface-Tag → Fallback compacted
            "geometry": [{"lat": 52.0, "lon": 13.001}, {"lat": 52.001, "lon": 13.001}],
        },
        {
            "type": "way",
            "id": 3,
            "tags": {"highway": "proposed"},  # nicht klassifizierbar → entfällt
            "geometry": [{"lat": 52.0, "lon": 13.002}, {"lat": 52.001, "lon": 13.002}],
        },
        {
            "type": "way",
            "id": 4,
            "tags": {"highway": "path"},  # nur 1 Geometrie-Punkt → entfällt
            "geometry": [{"lat": 52.0, "lon": 13.003}],
        },
        {"type": "node", "id": 5, "lat": 52.0, "lon": 13.0},
    ]
}


def test_parsen_des_overpass_json():
    ways = ways_from_overpass_json(OVERPASS_FIXTURE)
    assert len(ways) == 2
    assert ways[0].surface is Surface.ASPHALT
    assert ways[0].points == ((52.0, 13.0), (52.001, 13.0))
    assert ways[1].surface is Surface.GRAVEL_COMPACTED


def test_leere_antwort():
    assert ways_from_overpass_json({}) == []


def test_track_bbox_mit_puffer():
    pts = [
        TrackPoint(time=T0, latitude_deg=52.0, longitude_deg=13.0),
        TrackPoint(time=T0, latitude_deg=52.01, longitude_deg=13.02),
    ]
    south, west, north, east = track_bbox(pts, buffer_m=100.0)
    assert south < 52.0 and north > 52.01
    assert west < 13.0 and east > 13.02
    assert north - 52.01 == pytest.approx(100.0 / 111_320.0)


def test_track_bbox_ohne_punkte():
    with pytest.raises(ValueError):
        track_bbox([])
