"""Tests fürs Aussehen (/me/appearance) und die Gold-Währung (§11, /door + UserOut).

Aussehen ist reine Ausdrucks-Ökonomie: gespeicherte Slot-Wahl, validiert; Gold ist
die weiche Währung, die ein Admin vergeben kann. Beides nie ein Spielvorteil.
"""

import pytest
from fastapi.testclient import TestClient

from saddlequest.admin import ADMIN_EMAILS_ENV
from saddlequest.api import create_app
from saddlequest.db.migrate import upgrade_head

ADMIN_EMAIL = "chef@example.com"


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
    return client, resp.json()


# --- Gold ----------------------------------------------------------------------


def test_gold_startet_bei_null(app):
    client, body = _register(app, "u@e.com", "usr")
    assert body["gold"] == 0
    assert client.get("/auth/me").json()["gold"] == 0


def test_admin_vergibt_gold_addiert_und_klemmt_bei_null(app, monkeypatch):
    monkeypatch.setenv(ADMIN_EMAILS_ENV, ADMIN_EMAIL)
    admin, _ = _register(app, ADMIN_EMAIL, "chef")
    user, ub = _register(app, "u@e.com", "usr")

    assert admin.post(f"/door/users/{ub['id']}/gold", json={"amount": 50}).json()["gold"] == 50
    admin.post(f"/door/users/{ub['id']}/gold", json={"amount": 25})
    assert user.get("/auth/me").json()["gold"] == 75  # addiert, nicht ersetzt
    # Ins Minus korrigieren wird bei 0 geklemmt (kein negatives Konto).
    assert admin.post(f"/door/users/{ub['id']}/gold", json={"amount": -1000}).json()["gold"] == 0
    row = next(u for u in admin.get("/door/users").json() if u["id"] == ub["id"])
    assert row["gold"] == 0


def test_gold_vergeben_nur_admin(app, monkeypatch):
    monkeypatch.setenv(ADMIN_EMAILS_ENV, ADMIN_EMAIL)
    user, _ = _register(app, "u@e.com", "usr")
    assert user.post("/door/users/1/gold", json={"amount": 10}).status_code == 404


def test_gold_unbekannter_nutzer_404(app, monkeypatch):
    monkeypatch.setenv(ADMIN_EMAILS_ENV, ADMIN_EMAIL)
    admin, _ = _register(app, ADMIN_EMAIL, "chef")
    assert admin.post("/door/users/99999/gold", json={"amount": 10}).status_code == 404


# --- Aussehen ------------------------------------------------------------------


def test_appearance_default_aus_sex(app):
    male, _ = _register(app, "m@e.com", "man", sex="male")
    assert male.get("/me/appearance").json() == {"slots": {}, "resolved_figure_base": "male"}
    female, _ = _register(app, "f@e.com", "fem", sex="female")
    assert female.get("/me/appearance").json()["resolved_figure_base"] == "female"


def test_appearance_put_roundtrip_mit_keiner_und_override(app):
    client, _ = _register(app, "u@e.com", "usr", sex="male")
    payload = {
        "slots": {
            "hair": {"item_id": "short", "tint": "#3A2F27"},
            "helmet": {"item_id": None},  # „keiner" (Helm aus)
            "figure_base": {"item_id": "female"},  # kosmetischer Override
        }
    }
    body = client.put("/me/appearance", json=payload).json()
    assert body["resolved_figure_base"] == "female"
    assert body["slots"]["hair"]["tint"] == "#3a2f27"  # normalisiert (lowercase)
    assert body["slots"]["helmet"]["item_id"] is None  # „keiner" bleibt erhalten
    # persistiert
    again = client.get("/me/appearance").json()
    assert again["slots"]["hair"]["item_id"] == "short"


def test_appearance_lehnt_unbekannten_slot_ab(app):
    client, _ = _register(app, "u@e.com", "usr")
    assert client.put("/me/appearance", json={"slots": {"wings": {"item_id": "x"}}}).status_code == 422


def test_appearance_lehnt_ungueltige_werte_ab(app):
    client, _ = _register(app, "u@e.com", "usr")
    assert client.put("/me/appearance", json={"slots": {"jersey": {"tint": "rot"}}}).status_code == 422
    assert client.put("/me/appearance", json={"slots": {"figure_base": {"item_id": "alien"}}}).status_code == 422
    assert client.put("/me/appearance", json={"slots": {"hair": {"item_id": "Bad Id!"}}}).status_code == 422


def test_appearance_braucht_anmeldung(app):
    assert TestClient(app).get("/me/appearance").status_code == 401
