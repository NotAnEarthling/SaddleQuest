"""Tests für den Quest-Routen-Endpoint (POST /me/routes/suggest, §10.2).

BRouter und OSM werden gemockt — der Endpoint/Service ist so ohne laufende
Dienste prüfbar. Der „Feature-aus"-Pfad (leere SADDLEQUEST_BROUTER_URL) ist der
Default im Testlauf.
"""

import pytest
from fastapi.testclient import TestClient

from saddlequest.api import create_app
from saddlequest.api import routes as api_routes
from saddlequest.api import services
from saddlequest.adapters.brouter import RoutedTrack
from saddlequest.adapters.nominatim import GeoResult
from saddlequest.core.physics import haversine_m
from saddlequest.db.migrate import upgrade_head


@pytest.fixture()
def app(tmp_path):
    url = f"sqlite:///{tmp_path / 't.db'}"
    upgrade_head(url)
    return create_app(database_url=url, osm_cache_dir=tmp_path / "cache", photos_dir=tmp_path / "photos")


@pytest.fixture()
def client(app):
    with TestClient(app) as c:
        yield c


def _register(client) -> None:
    payload = {
        "email": "nils@example.com",
        "username": "nils",
        "password": "geheim-passwort",
        "name": "Nils",
        "rider_weight_kg": 70.0,
        "bike_weight_kg": 10.0,
        "bike_type": "road",
        "sex": "male",
        "birth_year": 1990,
    }
    r = client.post("/auth/register", json=payload)
    assert r.status_code == 201, r.text


_REQ = {"start_lat": 52.40, "start_lon": 13.06, "minutes": 60, "intensity": "easy"}


def test_feature_aus_ohne_brouter_url_ist_503(client, monkeypatch):
    monkeypatch.delenv("SADDLEQUEST_BROUTER_URL", raising=False)
    _register(client)
    r = client.post("/me/routes/suggest", json=_REQ)
    assert r.status_code == 503
    assert r.json()["detail"]["code"] == "route_engine_off"


def _fake_router(points, **_kw):
    # Simuliert BRouter: Länge ~ Luftlinien-Umfang × Straßen-Faktor.
    perim = sum(haversine_m(*points[i], *points[i + 1]) for i in range(len(points) - 1))
    length = perim * 1.3
    return RoutedTrack(coords=list(points), length_m=length, duration_s=length / 5.0)


def test_liefert_route_und_gpx(client, monkeypatch):
    monkeypatch.setenv("SADDLEQUEST_BROUTER_URL", "http://brouter:17777/brouter")
    monkeypatch.setattr(services, "pois_in_bbox", lambda *a, **k: ([], set()))
    monkeypatch.setattr(services, "fetch_route", _fake_router)
    _register(client)

    r = client.post("/me/routes/suggest", json=_REQ)
    assert r.status_code == 200, r.text
    body = r.json()
    # Ohne Historie greift der easy-Fallback (18 km/h) → ~18 km Ziel, ~18 km real.
    assert 14.0 < body["length_km"] < 22.0
    assert body["target_km"] == pytest.approx(18.0, abs=0.5)
    assert body["duration_min"] > 0
    assert body["gpx"].startswith("<?xml")
    assert len(body["coords"]) >= 5  # Start + 4 Vias (+ Rückweg)
    assert body["poi_count"] == 0


def test_poi_ausfall_kostet_die_route_nicht(client, monkeypatch):
    # OSM/POI-Abgleich wirft — die Route muss trotzdem entstehen (POIs sind Kür).
    def boom(*a, **k):
        raise OSError("kein Netz")

    monkeypatch.setenv("SADDLEQUEST_BROUTER_URL", "http://brouter:17777/brouter")
    monkeypatch.setattr(services, "pois_in_bbox", boom)
    monkeypatch.setattr(services, "fetch_route", _fake_router)
    _register(client)

    r = client.post("/me/routes/suggest", json=_REQ)
    assert r.status_code == 200, r.text
    assert r.json()["poi_count"] == 0


# --- Navigation: Geocoding + Punkt-zu-Punkt (§10.2) --------------------------


def test_geocode_liefert_treffer(client, monkeypatch):
    monkeypatch.setattr(
        api_routes,
        "geocode",
        lambda q, cache, **k: [GeoResult("Hbf", "Hauptbahnhof, Potsdam", 52.39, 13.07)],
    )
    _register(client)
    r = client.get("/me/geocode", params={"q": "Hauptbahnhof", "lat": 52.4, "lon": 13.06})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body[0]["name"] == "Hbf"
    assert body[0]["lat"] == 52.39


def test_route_to_feature_aus_ist_503(client, monkeypatch):
    monkeypatch.delenv("SADDLEQUEST_BROUTER_URL", raising=False)
    _register(client)
    r = client.post(
        "/me/routes/to",
        json={"start_lat": 52.40, "start_lon": 13.06, "dest_lat": 52.39, "dest_lon": 13.07},
    )
    assert r.status_code == 503
    assert r.json()["detail"]["code"] == "route_engine_off"


def test_route_to_liefert_route_und_gpx(client, monkeypatch):
    monkeypatch.setenv("SADDLEQUEST_BROUTER_URL", "http://brouter:17777/brouter")
    monkeypatch.setattr(services, "fetch_route", _fake_router)
    _register(client)
    r = client.post(
        "/me/routes/to",
        json={
            "start_lat": 52.40,
            "start_lon": 13.06,
            "dest_lat": 52.39,
            "dest_lon": 13.07,
            "dest_name": "Hauptbahnhof",
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["length_km"] > 0
    assert body["dest_name"] == "Hauptbahnhof"
    assert body["gpx"].startswith("<?xml")
    assert len(body["coords"]) == 2  # Start + Ziel (der Fake gibt die Punkte zurück)
