"""Tests für das Erkundungs-Feldraster (core/areas.py, §10.1)."""

from datetime import datetime, timezone

import pytest

from saddlequest.core.areas import (
    tile_of,
    tiles_from_coords,
    tiles_from_track,
    tiles_in_bbox,
)
from saddlequest.core.models import TrackPoint


def _pt(lat: float, lon: float) -> TrackPoint:
    return TrackPoint(time=datetime(2026, 7, 29, tzinfo=timezone.utc), latitude_deg=lat, longitude_deg=lon)


# --- tile_of: die Standard-Slippy-Map-Formel ---------------------------------


def test_tile_of_bekannte_werte():
    # Referenz gegen die OSM-Slippy-Map-Formel.
    assert tile_of(0.0, 0.0, 0) == (0, 0)
    assert tile_of(0.0, 0.0, 1) == (1, 1)
    # Berlin-Mitte bei Zoom 14 — die bekannte OSM-Kachel z14/8802/5373.
    assert tile_of(52.52, 13.405, 14) == (8802, 5373)


def test_tile_of_klemmt_an_den_raendern():
    n = 2**14
    x, y = tile_of(89.9, 179.9, 14)
    assert 0 <= x <= n - 1
    assert 0 <= y <= n - 1


def test_tile_of_ist_deterministisch_und_grob():
    # Zwei Punkte dicht beieinander → dasselbe ~1,5-km-Feld.
    a = tile_of(52.5200, 13.4050, 14)
    b = tile_of(52.5205, 13.4055, 14)
    assert a == b
    # Ein Punkt ~5 km weiter → anderes Feld.
    far = tile_of(52.5200, 13.4800, 14)
    assert far != a


# --- tiles_from_track / _coords ----------------------------------------------


def test_tiles_from_track_sammelt_beruehrte_felder():
    # Drei Punkte, zwei im selben Feld, einer weit weg → zwei Felder.
    points = [_pt(52.5200, 13.4050), _pt(52.5203, 13.4052), _pt(52.5200, 13.4800)]
    tiles = tiles_from_track(points)
    assert tiles == {tile_of(52.5200, 13.4050), tile_of(52.5200, 13.4800)}
    assert len(tiles) == 2


def test_tiles_from_coords_gleicht_track():
    coords = [(52.52, 13.405), (52.50, 13.30)]
    assert tiles_from_coords(coords) == {tile_of(52.52, 13.405), tile_of(52.50, 13.30)}


def test_leerer_track_leere_menge():
    assert tiles_from_track([]) == frozenset()


# --- tiles_in_bbox -----------------------------------------------------------


def test_tiles_in_bbox_umschliesst_die_ecken():
    south, west, north, east = 52.45, 13.30, 52.55, 13.50
    x_min, y_min, x_max, y_max = tiles_in_bbox(south, west, north, east)
    assert x_min <= x_max
    assert y_min <= y_max  # y wächst nach Süden
    # Ein Punkt in der Box liegt im Indexbereich.
    cx, cy = tile_of((south + north) / 2, (west + east) / 2)
    assert x_min <= cx <= x_max
    assert y_min <= cy <= y_max
