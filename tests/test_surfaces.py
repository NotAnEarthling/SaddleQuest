"""Tests für die Untergrund-Zuordnung (Phase C, PROJECT.md §8)."""

from datetime import datetime, timezone

import pytest

from saddlequest.core.constants import Surface
from saddlequest.core.models import TrackPoint
from saddlequest.core.surfaces import (
    SurfaceWay,
    match_surfaces,
    surface_from_tags,
    surface_shares,
)

T0 = datetime(2026, 7, 1, 10, 0, 0, tzinfo=timezone.utc)


def _pt(lat: float, lon: float) -> TrackPoint:
    return TrackPoint(time=T0, latitude_deg=lat, longitude_deg=lon)


# --- surface_from_tags -----------------------------------------------------------


@pytest.mark.parametrize(
    ("tags", "expected"),
    [
        ({"highway": "residential", "surface": "asphalt"}, Surface.ASPHALT),
        ({"highway": "track", "surface": "gravel"}, Surface.GRAVEL_COMPACTED),
        ({"highway": "path", "surface": "sand"}, Surface.GRAVEL_ROUGH),
        # Fallback ohne surface-Tag: Wegtyp entscheidet (§8).
        ({"highway": "track"}, Surface.GRAVEL_COMPACTED),
        ({"highway": "path"}, Surface.GRAVEL_ROUGH),
        ({"highway": "residential"}, Surface.ASPHALT),
        # Mehrfachwert: erster zählt.
        ({"highway": "track", "surface": "asphalt;gravel"}, Surface.ASPHALT),
        # Unbekannter surface-Wert → highway-Fallback.
        ({"highway": "track", "surface": "metal_grid"}, Surface.GRAVEL_COMPACTED),
        # Gar nichts ableitbar.
        ({"building": "yes"}, None),
    ],
)
def test_surface_from_tags(tags, expected):
    assert surface_from_tags(tags) is expected


# --- match_surfaces ---------------------------------------------------------------

# Ein Asphaltweg entlang lon 13.0 und ein Schotterweg entlang lon 13.001 (~68 m daneben).
ASPHALT_WAY = SurfaceWay(points=((52.000, 13.0), (52.010, 13.0)), surface=Surface.ASPHALT)
GRAVEL_WAY = SurfaceWay(
    points=((52.000, 13.001), (52.010, 13.001)), surface=Surface.GRAVEL_COMPACTED
)


def test_punkte_auf_dem_weg_werden_zugeordnet():
    pts = [_pt(52.001, 13.0), _pt(52.005, 13.0), _pt(52.009, 13.0)]
    assert match_surfaces(pts, [ASPHALT_WAY]) == [Surface.ASPHALT] * 3


def test_punkt_ausserhalb_der_toleranz_bleibt_none():
    pts = [_pt(52.005, 13.0035)]  # ~240 m neben beiden Wegen
    assert match_surfaces(pts, [ASPHALT_WAY, GRAVEL_WAY]) == [None]


def test_naeherer_weg_gewinnt():
    # Punkt bei lon 13.0008: ~55 m vom Asphalt, ~14 m vom Schotter → Schotter.
    pts = [_pt(52.005, 13.0008)]
    result = match_surfaces(pts, [ASPHALT_WAY, GRAVEL_WAY], tolerance_m=60.0)
    assert result == [Surface.GRAVEL_COMPACTED]


def test_leichter_gps_versatz_wird_toleriert():
    # ~14 m neben dem Weg (typischer GPS-Fehler) → trotzdem zugeordnet.
    pts = [_pt(52.005, 13.0002)]
    assert match_surfaces(pts, [ASPHALT_WAY]) == [Surface.ASPHALT]


def test_ohne_wege_alles_none():
    pts = [_pt(52.005, 13.0)]
    assert match_surfaces(pts, []) == [None]


def test_mischtour_wird_punktweise_zugeordnet():
    pts = [_pt(52.001, 13.0), _pt(52.005, 13.001), _pt(52.009, 13.0)]
    result = match_surfaces(pts, [ASPHALT_WAY, GRAVEL_WAY])
    assert result == [Surface.ASPHALT, Surface.GRAVEL_COMPACTED, Surface.ASPHALT]


# --- surface_shares ---------------------------------------------------------------


def test_anteile_summieren_auf_eins():
    surfaces = [Surface.ASPHALT, Surface.ASPHALT, Surface.GRAVEL_COMPACTED, None]
    shares = surface_shares(surfaces)
    assert shares[Surface.ASPHALT] == pytest.approx(0.5)
    assert shares[Surface.GRAVEL_COMPACTED] == pytest.approx(0.25)
    assert shares[None] == pytest.approx(0.25)
    assert sum(shares.values()) == pytest.approx(1.0)


def test_anteile_leerer_input():
    assert surface_shares([]) == {}
