"""Tests für den Geocoding-Adapter (adapters/nominatim.py, §10.2) — ohne Netz."""

import json

import pytest

from saddlequest.adapters.nominatim import (
    GeoResult,
    NominatimError,
    build_search_url,
    geocode,
    parse_results,
)


def test_url_enthaelt_query_und_bias_box():
    url = build_search_url("Hauptbahnhof", near=(52.40, 13.06), limit=5)
    assert "q=Hauptbahnhof" in url
    assert "format=jsonv2" in url
    assert "viewbox=" in url and "bounded=0" in url


def test_url_ohne_near_hat_keine_box():
    url = build_search_url("Potsdam")
    assert "viewbox=" not in url


def test_parse_dreht_lat_lon_zu_float_und_ueberspringt_kaputte():
    data = [
        {"lat": "52.39", "lon": "13.06", "name": "Hbf", "display_name": "Hauptbahnhof, Potsdam"},
        {"name": "kaputt"},  # keine Koordinate → übersprungen
    ]
    res = parse_results(data)
    assert len(res) == 1
    assert isinstance(res[0], GeoResult)
    assert (res[0].lat, res[0].lon) == (52.39, 13.06)
    assert res[0].name == "Hbf"
    assert "Potsdam" in res[0].label


def test_parse_nichtliste_ist_fehler():
    with pytest.raises(NominatimError):
        parse_results({"error": "x"})


def test_geocode_leerer_text_kein_aufruf(tmp_path):
    calls = []
    geocode("   ", tmp_path, http_get=lambda u, t: calls.append(u) or b"[]")
    assert calls == []


def test_geocode_injiziert_und_cacht(tmp_path):
    payload = json.dumps(
        [{"lat": "52.4", "lon": "13.0", "name": "Ziel", "display_name": "Ziel, Ort"}]
    ).encode()
    calls = []

    def fake_get(url, timeout):
        calls.append(url)
        return payload

    res1 = geocode("Ziel", tmp_path, near=(52.4, 13.0), http_get=fake_get)
    res2 = geocode("Ziel", tmp_path, near=(52.4, 13.0), http_get=fake_get)  # aus Cache
    assert res1 == res2
    assert res1[0].name == "Ziel"
    assert len(calls) == 1  # zweiter Aufruf traf den Platten-Cache
