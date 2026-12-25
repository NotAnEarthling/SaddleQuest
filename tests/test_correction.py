"""Kern der nachträglichen Fahrt-Korrektur: Höhe glätten, Track → 1-Hz-Punkte."""

from datetime import datetime, timezone

import pytest

from saddlequest.core.correction import (
    cumulative_distance_m,
    points_from_track,
    smooth_elevations,
)
from saddlequest.core.models import TrackPoint
from saddlequest.core.skills import total_ascent_m

T0 = datetime(2026, 12, 19, 10, 0, tzinfo=timezone.utc)


def _line(n: int, step_deg: float = 0.0001) -> tuple[list[float], list[float]]:
    """n Punkte nach Norden, ~11 m Abstand."""
    return [52.0 + i * step_deg for i in range(n)], [13.0] * n


def _ascent(ele):
    return total_ascent_m(
        [TrackPoint(time=T0, latitude_deg=0, longitude_deg=0, elevation_m=e) for e in ele]
    )


def test_strecke_laeuft_monoton_hoch():
    lat, lon = _line(3)
    dist = cumulative_distance_m(lat, lon)
    assert dist[0] == 0
    assert 10 < dist[1] < 12
    assert dist[2] == pytest.approx(2 * dist[1], rel=1e-3)


def test_hoehensprunge_auf_flacher_strecke_verschwinden():
    # Flach auf 30 m, aber jeder 7. Punkt springt 25 m nach oben (GPS-Sprung).
    lat, lon = _line(500)
    roh = [55.0 if i % 7 == 3 else 30.0 for i in range(500)]
    assert _ascent(roh) > 1000  # das Phantom vorher
    glatt = smooth_elevations(lat, lon, roh)
    assert _ascent(glatt) < 5


def test_rauschen_im_stand_klettert_nicht():
    # 300 Punkte auf demselben Fleck, Höhe zittert um ±8 m.
    lat, lon = [52.0] * 300, [13.0] * 300
    roh = [30.0 + (8 if i % 2 else -8) * ((i % 5) / 4) for i in range(300)]
    glatt = smooth_elevations(lat, lon, roh)
    assert _ascent(glatt) == 0


def test_echter_anstieg_bleibt_erhalten():
    # 5,5 km mit stetig 4 % Steigung + leichtem Zittern: ~220 Hm bleiben.
    lat, lon = _line(500)
    dist = cumulative_distance_m(lat, lon)
    roh = [100.0 + 0.04 * d + (1.5 if i % 2 else -1.5) for i, d in enumerate(dist)]
    glatt = smooth_elevations(lat, lon, roh)
    assert _ascent(glatt) == pytest.approx(0.04 * dist[-1], rel=0.1)


def test_punkte_ohne_hoehe_bleiben_leer():
    lat, lon = _line(5)
    glatt = smooth_elevations(lat, lon, [10.0, None, 10.0, None, 10.0])
    assert glatt[1] is None and glatt[3] is None
    assert glatt[0] == 10.0


def test_ganz_ohne_hoehe_unveraendert():
    lat, lon = _line(3)
    assert smooth_elevations(lat, lon, [None, None, None]) == [None, None, None]


def test_ungleiche_laengen_sind_ein_fehler():
    with pytest.raises(ValueError):
        smooth_elevations([1.0], [1.0, 2.0], [None])


def test_track_wird_auf_1hz_interpoliert():
    data = {
        "t": [0, 4, 8],
        "lat": [52.0, 52.0004, 52.0008],
        "lon": [13.0, 13.0, 13.0],
        "speed": [10.0, 10.0, 10.0],
        "ele": [30.0, 34.0, 30.0],
    }
    points, anchor = points_from_track(data, T0)
    assert len(points) == 9
    assert anchor == [0, 4, 8]
    assert points[2].elevation_m == pytest.approx(32.0)
    assert points[2].latitude_deg == pytest.approx(52.0002)
    assert (points[1].time - T0).total_seconds() == 1
    assert points[0].heart_rate_bpm is None and points[0].power_w is None


def test_echte_pause_wird_nicht_ueberbrueckt():
    # Typische Lücke 2 s, dann 10 Minuten nichts (Auto-Pause): keine erfundenen Punkte.
    data = {
        "t": [0, 2, 4, 604, 606],
        "lat": [52.0, 52.0001, 52.0002, 52.0003, 52.0004],
        "lon": [13.0] * 5,
        "speed": [5.0] * 5,
    }
    points, anchor = points_from_track(data, T0)
    assert len(points) == 8  # 0,1,2,3,4 | 604,605,606
    assert anchor[3] == 5
    assert all(p.elevation_m is None for p in points)


def test_track_ohne_ortsdaten_ist_ein_fehler():
    with pytest.raises(ValueError):
        points_from_track({"t": [0, 1], "lat": [52.0], "lon": [13.0]}, T0)
