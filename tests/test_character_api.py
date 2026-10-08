"""Tests für die Charakter-Identität (/me/character) — der Creator 2D v1.0.

Die kostenlose Identitäts-Schicht: gespeicherte frozen-IDs, gegen die Registry
validiert, immer gratis (kein Gold, kein Besitz — anders als die Garderobe)."""

import pytest
from fastapi.testclient import TestClient

from conftest import mark_verified
from saddlequest.api import create_app
from saddlequest.db.migrate import upgrade_head


@pytest.fixture()
def app(tmp_path):
    url = f"sqlite:///{tmp_path / 't.db'}"
    upgrade_head(url)
    return create_app(database_url=url, osm_cache_dir=tmp_path / "cache")


def _register(app, email, username, sex="male"):
    client = TestClient(app)
    payload = {
        "email": email,
        "username": username,
        "password": "geheim-passwort",
        "name": "Test",
        "rider_weight_kg": 70.0,
        "bike_weight_kg": 10.0,
        "bike_type": "road",
        "sex": sex,
        "birth_year": 1990,
    }
    resp = client.post("/auth/register", json=payload)
    assert resp.status_code == 201, resp.text
    mark_verified(app, resp.json()["id"])
    return client, client.get("/auth/me").json()


def test_default_wird_geliefert_wenn_nie_gesetzt(app):
    client, _ = _register(app, "u@e.com", "usr")
    body = client.get("/me/character").json()
    # Neutrale Referenz aus dem Spec.
    assert body["config"]["base_face"] == "BF01"
    assert body["config"]["skin_tone"] == "ST05"
    assert body["config"]["hairstyle"] == "HS08"
    assert body["config"]["hair_color"] == "HC03"
    # Abgeleitete Farben folgen der Haarfarbe.
    assert body["derived"]["eyebrow_color"] == "HC03"
    assert body["derived"]["facial_hair_color"] == "HC03"
    # Default fürs Reset ist mitgeliefert.
    assert body["default"]["chin_shape"] == "CS01"


def test_created_erst_nach_dem_ersten_speichern(app):
    # Der Editor startet den Schritt-für-Schritt-Assistenten nur, solange die Figur
    # noch nie gespeichert wurde (Entscheidung Nils, 06.10.2026).
    client, _ = _register(app, "u@e.com", "usr")
    assert client.get("/me/character").json()["created"] is False
    cfg = client.get("/me/character").json()["config"]
    assert client.put("/me/character", json={"config": cfg}).json()["created"] is True
    assert client.get("/me/character").json()["created"] is True


def test_registry_deckt_alle_kategorien(app):
    client, _ = _register(app, "u@e.com", "usr")
    reg = client.get("/me/character/registry").json()
    assert [c["category"] for c in reg] == ["Character", "Hair", "Eyes", "Nose", "Mouth", "Chin"]
    # Farb-Parameter tragen Hex, andere nicht.
    params = {p["key"]: p for c in reg for p in c["params"]}
    assert params["hair_color"]["is_color"] is True
    assert all(o["hex"] for o in params["hair_color"]["options"])
    assert params["hairstyle"]["is_color"] is False
    assert all(o["hex"] is None for o in params["hairstyle"]["options"])


def test_put_roundtrip_und_abgeleitete_farbe(app):
    client, _ = _register(app, "u@e.com", "usr")
    cfg = client.get("/me/character").json()["config"]
    cfg["hair_color"] = "HC09"
    cfg["hairstyle"] = "HS03"
    body = client.put("/me/character", json={"config": cfg}).json()
    assert body["config"]["hair_color"] == "HC09"
    assert body["config"]["hairstyle"] == "HS03"
    assert body["derived"]["facial_hair_color"] == "HC09"  # folgt der Haarfarbe
    # Persistiert.
    assert client.get("/me/character").json()["config"]["hair_color"] == "HC09"


def test_put_lehnt_ungueltige_id_ab(app):
    client, _ = _register(app, "u@e.com", "usr")
    cfg = client.get("/me/character").json()["config"]
    cfg["hairstyle"] = "HS99"
    assert client.put("/me/character", json={"config": cfg}).status_code == 422


def test_put_lehnt_unbekannten_parameter_ab(app):
    client, _ = _register(app, "u@e.com", "usr")
    assert client.put("/me/character", json={"config": {"fluegel": "F1"}}).status_code == 422


def test_teilstand_fuellt_fehlende_mit_default(app):
    client, _ = _register(app, "u@e.com", "usr")
    # Nur ein Feld gesetzt → Rest kommt sauber auf Default.
    body = client.put("/me/character", json={"config": {"eye_color": "EC04"}}).json()
    assert body["config"]["eye_color"] == "EC04"
    assert body["config"]["base_face"] == "BF01"  # Default gefüllt
    assert body["config"]["mouth_shape"] == "MS01"


def test_braucht_anmeldung(app):
    assert TestClient(app).get("/me/character").status_code == 401
    assert TestClient(app).get("/me/character/registry").status_code == 401
