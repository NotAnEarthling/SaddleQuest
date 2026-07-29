"""Tests für die POI-Erkundungs-Logik (core/pois.py, PROJECT.md §10.1).

Die Distanzen sind bewusst als reine Nord-Süd-Versätze konstruiert: ein Grad
Breite ≈ 111 320 m, ein Meter-Versatz nach Norden ergibt (fast) exakt diesen
Abstand — so lassen sich die Schwellen um den Radius herum präzise treffen,
ohne die Längengrad-Stauchung mitrechnen zu müssen.
"""

from datetime import datetime, timezone

import pytest

from saddlequest.core.constants import POI_DISCOVERY_RADIUS_M, POI_MAX_ACCURACY_M
from saddlequest.core.models import TrackPoint
from saddlequest.core.pois import (
    PoiPoint,
    check_presence,
    poi_category_from_tags,
    pois_near_track,
)

_M_PER_DEG_LAT = 111_320.0
_LAT0 = 52.5
_LON0 = 13.4


def _north(meters: float) -> tuple[float, float]:
    """Ein Punkt `meters` nördlich der POI-Basis (Abstand ≈ `meters`)."""
    return (_LAT0 + meters / _M_PER_DEG_LAT, _LON0)


def _pt(lat: float, lon: float) -> TrackPoint:
    return TrackPoint(time=datetime(2026, 7, 29, tzinfo=timezone.utc), latitude_deg=lat, longitude_deg=lon)


# --- check_presence (Live-Check-in) -----------------------------------------


def test_directly_on_poi_is_within():
    lat, lon = _LAT0, _LON0
    res = check_presence(lat, lon, None, _LAT0, _LON0)
    assert res.within is True
    assert res.reason == "ok"
    assert res.distance_m == pytest.approx(0.0, abs=1e-6)


def test_inside_radius_without_accuracy():
    lat, lon = _north(40.0)
    res = check_presence(lat, lon, None, _LAT0, _LON0, radius_m=50.0)
    assert res.distance_m == pytest.approx(40.0, abs=1.0)
    assert res.within is True


def test_outside_radius_is_too_far():
    lat, lon = _north(80.0)
    res = check_presence(lat, lon, None, _LAT0, _LON0, radius_m=50.0)
    assert res.within is False
    assert res.reason == "too_far"


def test_accuracy_slack_pulls_a_far_point_in():
    # 80 m weg, aber ±40 m Genauigkeit: 80 − 40 = 40 ≤ 50 → entdeckt.
    lat, lon = _north(80.0)
    res = check_presence(lat, lon, 40.0, _LAT0, _LON0, radius_m=50.0)
    assert res.within is True
    assert res.reason == "ok"


def test_accuracy_worse_than_cap_is_rejected():
    # Direkt auf dem POI, aber miserable Genauigkeit → kein Freifahrtschein.
    res = check_presence(_LAT0, _LON0, POI_MAX_ACCURACY_M + 1.0, _LAT0, _LON0)
    assert res.within is False
    assert res.reason == "accuracy_too_poor"


def test_per_call_radius_override():
    lat, lon = _north(80.0)
    res = check_presence(lat, lon, None, _LAT0, _LON0, radius_m=100.0)
    assert res.within is True


def test_nonpositive_accuracy_counts_as_no_tolerance():
    lat, lon = _north(80.0)
    res = check_presence(lat, lon, 0.0, _LAT0, _LON0, radius_m=50.0)
    assert res.within is False


def test_default_radius_is_the_constant():
    # Knapp innerhalb bzw. außerhalb des globalen Default-Radius.
    inside = check_presence(*_north(POI_DISCOVERY_RADIUS_M - 5.0), None, _LAT0, _LON0)
    outside = check_presence(*_north(POI_DISCOVERY_RADIUS_M + 5.0), None, _LAT0, _LON0)
    assert inside.within is True
    assert outside.within is False


# --- pois_near_track (Fahrt-Weg) --------------------------------------------


def test_track_passes_one_poi_not_the_other():
    near = PoiPoint(poi_id=1, latitude_deg=_LAT0, longitude_deg=_LON0)
    far = PoiPoint(poi_id=2, latitude_deg=_LAT0 + 1.0, longitude_deg=_LON0)  # ~111 km weg
    points = [
        _pt(*_north(500.0)),
        _pt(*_north(30.0)),  # innerhalb 50 m
        _pt(*_north(500.0)),
    ]
    reached = pois_near_track(points, [near, far], radius_m=50.0)
    assert reached == frozenset({1})


def test_poi_specific_radius_overrides_default():
    # Punkt 30 m entfernt: globaler Radius 50 träfe, POI-Radius 10 nicht.
    tight = PoiPoint(poi_id=7, latitude_deg=_LAT0, longitude_deg=_LON0, radius_m=10.0)
    points = [_pt(*_north(30.0))]
    assert pois_near_track(points, [tight], radius_m=50.0) == frozenset()


def test_empty_inputs_yield_empty_set():
    assert pois_near_track([], [], radius_m=50.0) == frozenset()
    assert pois_near_track([_pt(_LAT0, _LON0)], [], radius_m=50.0) == frozenset()


# --- poi_category_from_tags (OSM-Tags → Kategorie) --------------------------


@pytest.mark.parametrize(
    "tags,expected",
    [
        ({"tourism": "viewpoint"}, "viewpoint"),
        ({"natural": "peak"}, "peak"),
        ({"man_made": "tower", "tower:type": "observation"}, "tower"),
        ({"man_made": "observation_tower"}, "tower"),
        ({"historic": "castle"}, "castle"),
        ({"historic": "fort"}, "castle"),
        ({"historic": "ruins"}, "ruins"),
        ({"historic": "monument"}, "monument"),
        ({"historic": "memorial"}, "monument"),
        ({"natural": "waterfall"}, "waterfall"),
        ({"waterway": "waterfall"}, "waterfall"),
        ({"tourism": "artwork"}, "artwork"),
        ({"tourism": "attraction"}, "attraction"),
    ],
)
def test_category_mapping(tags, expected):
    assert poi_category_from_tags(tags) == expected


def test_plain_tower_without_observation_is_not_a_poi():
    # man_made=tower ohne observation (Strommast/Wasserturm) zählt NICHT.
    assert poi_category_from_tags({"man_made": "tower"}) is None
    assert poi_category_from_tags({"man_made": "tower", "tower:type": "cooling"}) is None


def test_castle_wins_over_attraction():
    # Reihenfolge: die spezifische Kategorie schlägt das breite "attraction".
    assert poi_category_from_tags({"historic": "castle", "tourism": "attraction"}) == "castle"


def test_uninteresting_or_empty_tags_yield_none():
    assert poi_category_from_tags({}) is None
    assert poi_category_from_tags({"amenity": "bench"}) is None
