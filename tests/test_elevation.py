"""Reine Tests für den Höhen-Adapter + die Orts-Revier-Klassifikation (§9).

Kein Netz: grid_points, relief_from_elevations, elevation_from_open_meteo_json
und classify_location_terrain sind reine Funktionen. Der Netz-Abruf fetch_relief
wird auf API-Ebene per Monkeypatch getestet (tests/test_api.py).
"""

from __future__ import annotations

from saddlequest.adapters.elevation import (
    elevation_from_open_meteo_json,
    grid_points,
    relief_from_elevations,
)
from saddlequest.core.constants import TERRAIN_HILLY_MIN_RELIEF_M
from saddlequest.core.terrain import Terrain, classify_location_terrain


def test_grid_ist_5x5_und_zentriert():
    pts = grid_points(52.5, 13.4)
    assert len(pts) == 25  # (2*2+1)^2
    assert (52.5, 13.4) in pts  # der Mittelpunkt ist dabei


def test_grid_laengenschritt_waechst_nach_norden():
    # Näher am Pol rücken Längengrade zusammen → größerer Grad-Schritt in Länge,
    # damit die Maschen in km quadratisch bleiben.
    sued = grid_points(45.0, 10.0)
    nord = grid_points(70.0, 10.0)
    span_lon = lambda pts: max(p[1] for p in pts) - min(p[1] for p in pts)  # noqa: E731
    assert span_lon(nord) > span_lon(sued)


def test_relief_ist_spanne():
    assert relief_from_elevations([10.0, 50.0, 5.0, 30.0]) == 45.0
    assert relief_from_elevations([]) == 0.0


def test_parsen_der_open_meteo_antwort():
    assert elevation_from_open_meteo_json({"elevation": [1.0, 2.5, 3.0]}) == [1.0, 2.5, 3.0]
    assert elevation_from_open_meteo_json({}) == []


def test_klassifikation_an_der_schwelle():
    assert classify_location_terrain(TERRAIN_HILLY_MIN_RELIEF_M - 1) is Terrain.FLACH
    assert classify_location_terrain(TERRAIN_HILLY_MIN_RELIEF_M) is Terrain.HUEGELIG
    assert classify_location_terrain(800.0) is Terrain.HUEGELIG  # alpin
    assert classify_location_terrain(15.0) is Terrain.FLACH  # Tiefland
