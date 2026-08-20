"""Tests des OSM-Kachel-Proxys (adapters/tiles.py) — §15, ohne echtes Netz.

Der Netzabruf wird gemockt; geprüft werden Koordinaten-Riegel, Platten-Cache
(zweiter Abruf ohne Netz) und die Fehlerübersetzung.
"""

from __future__ import annotations

import urllib.error

import pytest

from saddlequest.adapters import tiles
from saddlequest.adapters.tiles import TileError, fetch_tile, valid_tile


class _FakeResponse:
    def __init__(self, data: bytes) -> None:
        self._data = data

    def read(self) -> bytes:
        return self._data

    def __enter__(self) -> "_FakeResponse":
        return self

    def __exit__(self, *exc) -> bool:
        return False


def test_valid_tile_grenzen() -> None:
    assert valid_tile(0, 0, 0)
    assert valid_tile(2, 3, 3)  # 2^2 = 4 Kacheln je Achse -> 0..3
    assert not valid_tile(2, 4, 0)  # x zu groß
    assert not valid_tile(-1, 0, 0)  # Zoom negativ
    assert not valid_tile(20, 0, 0)  # über MAX_TILE_ZOOM


def test_fetch_tile_holt_einmal_und_cacht(tmp_path, monkeypatch) -> None:
    calls: list[str] = []

    def fake_urlopen(request, timeout=None):
        calls.append(request.full_url)
        return _FakeResponse(b"PNGDATA")

    monkeypatch.setattr(tiles.urllib.request, "urlopen", fake_urlopen)

    data = fetch_tile(14, 8800, 5370, tmp_path)
    assert data == b"PNGDATA"
    # Unter einem quellen-abhängigen Cache-Unterordner (Tag) abgelegt.
    assert list(tmp_path.rglob("14/8800/5370.png"))

    # Zweiter Abruf kommt aus dem Cache — kein weiterer Netz-Call.
    again = fetch_tile(14, 8800, 5370, tmp_path)
    assert again == b"PNGDATA"
    assert len(calls) == 1


def test_fetch_tile_setzt_user_agent(tmp_path, monkeypatch) -> None:
    # OSMs Tile-Policy verlangt einen identifizierenden User-Agent.
    seen: dict[str, str] = {}

    def fake_urlopen(request, timeout=None):
        seen["ua"] = request.get_header("User-agent") or ""
        return _FakeResponse(b"PNG")

    monkeypatch.setattr(tiles.urllib.request, "urlopen", fake_urlopen)
    fetch_tile(10, 1, 1, tmp_path)
    assert "Saddlequest" in seen["ua"]


def test_fetch_tile_netzfehler_wird_tileerror(tmp_path, monkeypatch) -> None:
    def boom(request, timeout=None):
        raise urllib.error.URLError("down")

    monkeypatch.setattr(tiles.urllib.request, "urlopen", boom)
    with pytest.raises(TileError):
        fetch_tile(10, 1, 1, tmp_path)


def test_fetch_tile_ungueltige_koordinaten(tmp_path) -> None:
    with pytest.raises(TileError):
        fetch_tile(30, 0, 0, tmp_path)
