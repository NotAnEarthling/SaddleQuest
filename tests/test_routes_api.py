"""Tests für den Quest-Routen-Endpoint (POST /me/routes/suggest, §10.2).

BRouter und OSM werden gemockt — der Endpoint/Service ist so ohne laufende
Dienste prüfbar. Der „Feature-aus"-Pfad (leere SADDLEQUEST_BROUTER_URL) ist der
Default im Testlauf.
"""

from datetime import date, datetime
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from conftest import mark_verified
from saddlequest.api import create_app
from saddlequest.api import routes as api_routes
from saddlequest.api import services
from saddlequest.adapters.brouter import RoutedTrack
from saddlequest.adapters.github_releases import LatestRelease, ReleaseAsset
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
    mark_verified(client.app, r.json()["id"])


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
    monkeypatch.setattr(services.pois, "pois_in_bbox", lambda *a, **k: ([], set()))
    monkeypatch.setattr(services.extern, "fetch_route", _fake_router)
    _register(client)

    r = client.post("/me/routes/suggest", json=_REQ)
    assert r.status_code == 200, r.text
    body = r.json()
    # Ohne Historie greift der neutrale Default (20 km/h) → ~20 km Ziel; die
    # Distanz ist intensitäts-unabhängig (intensity "easy" ändert sie nicht).
    assert 16.0 < body["length_km"] < 24.0
    assert body["target_km"] == pytest.approx(20.0, abs=0.5)
    assert body["duration_min"] > 0
    assert body["gpx"].startswith("<?xml")
    assert len(body["coords"]) >= 5  # Start + 4 Vias (+ Rückweg)
    assert body["poi_count"] == 0


def test_direkte_km_vorgabe(client, monkeypatch):
    monkeypatch.setenv("SADDLEQUEST_BROUTER_URL", "http://brouter:17777/brouter")
    monkeypatch.setattr(services.pois, "pois_in_bbox", lambda *a, **k: ([], set()))
    monkeypatch.setattr(services.extern, "fetch_route", _fake_router)
    _register(client)
    # Distanz direkt (ohne Dauer): 40 km → Ziel 40, Route in der Größenordnung.
    r = client.post(
        "/me/routes/suggest",
        json={"start_lat": 52.40, "start_lon": 13.06, "target_km": 40},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["target_km"] == pytest.approx(40.0, abs=0.5)
    assert 32.0 < body["length_km"] < 48.0
    assert "40km" in body["gpx"]  # Label im GPX-Namen


def test_km_hat_vorrang_vor_dauer(client, monkeypatch):
    monkeypatch.setenv("SADDLEQUEST_BROUTER_URL", "http://brouter:17777/brouter")
    monkeypatch.setattr(services.pois, "pois_in_bbox", lambda *a, **k: ([], set()))
    monkeypatch.setattr(services.extern, "fetch_route", _fake_router)
    _register(client)
    # Beides gesetzt → die km-Vorgabe gewinnt (nicht die 60 min ≈ 20 km).
    r = client.post(
        "/me/routes/suggest",
        json={"start_lat": 52.40, "start_lon": 13.06, "minutes": 60, "target_km": 50},
    )
    assert r.status_code == 200, r.text
    assert r.json()["target_km"] == pytest.approx(50.0, abs=0.5)


def test_weder_km_noch_dauer_ist_422(client, monkeypatch):
    monkeypatch.setenv("SADDLEQUEST_BROUTER_URL", "http://brouter:17777/brouter")
    monkeypatch.setattr(services.extern, "fetch_route", _fake_router)
    _register(client)
    r = client.post("/me/routes/suggest", json={"start_lat": 52.40, "start_lon": 13.06})
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "route_target_invalid"


def test_poi_ausfall_kostet_die_route_nicht(client, monkeypatch):
    # OSM/POI-Abgleich wirft — die Route muss trotzdem entstehen (POIs sind Kür).
    def boom(*a, **k):
        raise OSError("kein Netz")

    monkeypatch.setenv("SADDLEQUEST_BROUTER_URL", "http://brouter:17777/brouter")
    monkeypatch.setattr(services.pois, "pois_in_bbox", boom)
    monkeypatch.setattr(services.extern, "fetch_route", _fake_router)
    _register(client)

    r = client.post("/me/routes/suggest", json=_REQ)
    assert r.status_code == 200, r.text
    assert r.json()["poi_count"] == 0


# --- Navigation: Geocoding + Punkt-zu-Punkt (§10.2) --------------------------


def test_geocode_liefert_treffer(client, monkeypatch):
    monkeypatch.setattr(
        api_routes.explore,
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
    monkeypatch.setattr(services.extern, "fetch_route", _fake_router)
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


# --- In-App-Updater (Android-Stufe 3) ----------------------------------------




def _release(version, *, with_apk=True):
    apk = ReleaseAsset("saddlequest.apk", "https://api/assets/1", 6_000_000) if with_apk else None
    return LatestRelease(tag=f"v{version}", version=version, name=f"Release {version}",
                         notes="Neu: dies und das.", apk=apk)


def test_app_update_feature_aus_ohne_token(client, monkeypatch):
    monkeypatch.delenv("SADDLEQUEST_GITHUB_TOKEN", raising=False)
    _register(client)
    r = client.get("/me/app/update", params={"current": "1.0.0"})
    assert r.status_code == 200, r.text
    assert r.json()["available"] is False


def test_app_update_kein_update_wenn_aktuell(client, monkeypatch):
    monkeypatch.setenv("SADDLEQUEST_GITHUB_TOKEN", "tok")
    monkeypatch.setattr(api_routes.downloads, "fetch_latest_release", lambda *a, **k: _release("1.2.0"))
    _register(client)
    r = client.get("/me/app/update", params={"current": "1.2.0"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["available"] is False
    assert body["latest"] == "1.2.0"


def test_app_update_bietet_neueres_release_mit_token(client, monkeypatch):
    monkeypatch.setenv("SADDLEQUEST_GITHUB_TOKEN", "tok")
    monkeypatch.setattr(api_routes.downloads, "fetch_latest_release", lambda *a, **k: _release("1.3.0"))
    _register(client)
    r = client.get("/me/app/update", params={"current": "1.2.0"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["available"] is True
    assert body["latest"] == "1.3.0"
    assert body["apk_name"] == "saddlequest.apk"
    assert body["token"]

    # Der frische Token lädt die APK über den Pi (Asset-Bytes gemockt).
    monkeypatch.setattr(api_routes.downloads, "fetch_asset_bytes", lambda url, token, **k: b"APKDATA")
    d = client.get("/app/download", params={"t": body["token"]})
    assert d.status_code == 200, d.text
    assert d.content == b"APKDATA"
    assert d.headers["content-type"] == "application/vnd.android.package-archive"


def test_app_download_ungueltiger_token_ist_404(client, monkeypatch):
    monkeypatch.setenv("SADDLEQUEST_GITHUB_TOKEN", "tok")
    r = client.get("/app/download", params={"t": "gibtsnicht"})
    assert r.status_code == 404
    assert r.json()["detail"]["code"] == "download_expired"


# --- Fahrt-Belohnungs-Karte (§8/§9) ------------------------------------------



def _ride_stub(rid, effort, when, rpe=None, dur=3600.0):
    return SimpleNamespace(id=rid, effort_score=effort, start_time=when, rpe=rpe, duration_s=dur)


def test_ride_reward_xp_und_mana():
    # Vorgeschichte über mehrere Tage baut Form auf; die harte Fahrt HEUTE kostet
    # dann sichtbar Mana (Ermüdung spikt schneller als die Form).
    today = date(2026, 1, 20)
    history = [_ride_stub(i, 45.0, datetime(2026, 1, 5 + i, 10, 0)) for i in range(10)]
    fresh = _ride_stub(999, 90.0, datetime(2026, 1, 20, 10, 0))
    user = SimpleNamespace(rides=[*history, fresh], campaign_bonus_xp=0.0)

    rew = services.ride_reward(user, fresh, today=today)
    assert rew["xp_earned"] > 0
    assert rew["effort_score"] == 90.0
    assert 0.0 <= rew["mana_after"] <= 1.0
    assert 0.0 <= rew["mana_before"] <= 1.0
    # Harte Fahrt → Mana sinkt (Verbrauch sichtbar).
    assert rew["mana_after"] < rew["mana_before"]
    assert isinstance(rew["leveled_up"], bool)


def test_ride_reward_erste_fahrt_kein_verbrauch_davor():
    # Allererste Fahrt: „davor" gibt es nichts zu verbrauchen → Mana_before = 1.0.
    today = date(2026, 1, 20)
    fresh = _ride_stub(1, 60.0, datetime(2026, 1, 20, 10, 0))
    user = SimpleNamespace(rides=[fresh], campaign_bonus_xp=0.0)
    rew = services.ride_reward(user, fresh, today=today)
    assert rew["mana_before"] == 1.0
    assert rew["xp_earned"] > 0


# --- GPX-Export über kurzlebigen Download-Link (§10.2) ------------------------


def test_gpx_hinterlegen_und_abholen(client):
    _register(client)
    gpx = '<?xml version="1.0"?><gpx></gpx>'
    r = client.post("/me/gpx", json={"gpx": gpx, "name": "Meine Tour 40km"})
    assert r.status_code == 200, r.text
    token = r.json()["token"]

    dl = client.get(f"/gpx/download?t={token}")
    assert dl.status_code == 200
    assert dl.text == gpx
    assert dl.headers["content-type"].startswith("application/gpx+xml")
    # Dateiname bereinigt (+ .gpx angehängt) und als Attachment.
    cd = dl.headers["content-disposition"]
    assert "attachment" in cd and cd.endswith('.gpx"')
    assert " " not in cd.split("filename=")[1]  # Leerzeichen ersetzt


def test_gpx_unbekannter_token_ist_404(client):
    _register(client)
    assert client.get("/gpx/download?t=gibtsnicht").status_code == 404


def test_gpx_hinterlegen_braucht_anmeldung(client):
    r = client.post("/me/gpx", json={"gpx": "<gpx/>", "name": "x"})
    assert r.status_code == 401
