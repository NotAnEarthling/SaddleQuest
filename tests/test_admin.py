"""Tests für die interne Verwaltung (`/door`, api/routes + saddlequest.admin).

Deckt die Sicherheits-Zusagen ab: Nicht-Admins sehen die Verwaltung gar nicht
(404, nicht 403), die Liste gibt keine Geheimnisse preis, der Passwort-Reset ist
ein Einweg-Wort und wirft alle Sitzungen des Nutzers raus, und das eigene
Admin-Konto lässt sich hier nicht löschen.
"""

import pytest
from fastapi.testclient import TestClient

from conftest import mark_verified
from saddlequest.admin import ADMIN_EMAILS_ENV
from saddlequest.api import create_app
from saddlequest.db.migrate import upgrade_head

ADMIN_EMAIL = "chef@example.com"


@pytest.fixture()
def app(tmp_path):
    database_url = f"sqlite:///{tmp_path / 'test.db'}"
    upgrade_head(database_url)
    return create_app(database_url=database_url, osm_cache_dir=tmp_path / "cache")


def _register(app, email, username, password="geheim-passwort"):
    """Neuer Client (eigener Cookie-Jar) + registriertes, eingeloggtes Konto."""
    client = TestClient(app)
    payload = {
        "email": email,
        "username": username,
        "password": password,
        "name": "Test",
        "rider_weight_kg": 70.0,
        "bike_weight_kg": 10.0,
        "bike_type": "road",
        "sex": "male",
        "birth_year": 1990,
    }
    resp = client.post("/auth/register", json=payload)
    assert resp.status_code == 201, resp.text
    mark_verified(app, resp.json()["id"])
    return client, client.get("/auth/me").json()


def _make_admin(monkeypatch, *emails):
    monkeypatch.setenv(ADMIN_EMAILS_ENV, ", ".join(emails))


# --- Zugang / Sichtbarkeit ------------------------------------------------------


def test_nicht_angemeldet_bekommt_401(app, monkeypatch):
    _make_admin(monkeypatch, ADMIN_EMAIL)
    resp = TestClient(app).get("/door/users")
    assert resp.status_code == 401


def test_normaler_nutzer_bekommt_404_nicht_403(app, monkeypatch):
    # Keine Auskunft, DASS es die Verwaltung gibt: 404 statt 403.
    _make_admin(monkeypatch, ADMIN_EMAIL)
    user, _ = _register(app, "user@example.com", "user")
    assert user.get("/door/users").status_code == 404
    assert user.post("/door/users/1/reset-password").status_code == 404
    assert user.delete("/door/users/1").status_code == 404


def test_leere_allowlist_macht_niemanden_zum_admin(app, monkeypatch):
    monkeypatch.delenv(ADMIN_EMAILS_ENV, raising=False)
    user, _ = _register(app, ADMIN_EMAIL, "chef")  # gleiche Mail, aber Liste leer
    assert user.get("/auth/me").json()["is_admin"] is False
    assert user.get("/door/users").status_code == 404


def test_me_zeigt_is_admin_flag(app, monkeypatch):
    _make_admin(monkeypatch, ADMIN_EMAIL)
    admin, _ = _register(app, ADMIN_EMAIL, "chef")
    user, _ = _register(app, "user@example.com", "user")
    assert admin.get("/auth/me").json()["is_admin"] is True
    assert user.get("/auth/me").json()["is_admin"] is False


def test_allowlist_ist_case_insensitiv_und_getrimmt(app, monkeypatch):
    monkeypatch.setenv(ADMIN_EMAILS_ENV, "  CHEF@Example.COM ,  other@x.com ")
    admin, _ = _register(app, ADMIN_EMAIL, "chef")
    assert admin.get("/auth/me").json()["is_admin"] is True


# --- Nutzerliste ----------------------------------------------------------------


def test_admin_listet_nutzer_ohne_geheimnisse(app, monkeypatch):
    _make_admin(monkeypatch, ADMIN_EMAIL)
    admin, admin_body = _register(app, ADMIN_EMAIL, "chef")
    _register(app, "user@example.com", "user")

    resp = admin.get("/door/users")
    assert resp.status_code == 200
    users = resp.json()
    assert len(users) == 2

    by_email = {u["email"]: u for u in users}
    assert by_email[ADMIN_EMAIL]["is_admin"] is True
    assert by_email["user@example.com"]["is_admin"] is False
    for u in users:
        # Keine Geheimnisse in der Liste — nur die sparsamen Felder.
        assert "password_hash" not in u
        assert "calendar_ics_url" not in u
        assert u["ride_count"] == 0
        assert set(u) == {
            "id", "name", "email", "username", "created_at", "ride_count", "is_admin", "gold"
        }


# --- Passwort-Reset -------------------------------------------------------------


def test_reset_gibt_einweg_passwort_und_wirft_sitzungen_raus(app, monkeypatch):
    _make_admin(monkeypatch, ADMIN_EMAIL)
    admin, _ = _register(app, ADMIN_EMAIL, "chef")
    target, target_body = _register(app, "user@example.com", "user", password="altes-passwort")

    # Der Zielnutzer ist gerade angemeldet.
    assert target.get("/auth/me").status_code == 200

    resp = admin.post(f"/door/users/{target_body['id']}/reset-password")
    assert resp.status_code == 200
    temp = resp.json()["temporary_password"]
    assert temp and len(temp) >= 12

    # Die alte Sitzung des Zielnutzers ist ungültig (überall abgemeldet).
    assert target.get("/auth/me").status_code == 401

    # Altes Passwort geht nicht mehr, das Einweg-Passwort schon.
    fresh = TestClient(app)
    assert fresh.post(
        "/auth/login", json={"identifier": "user@example.com", "password": "altes-passwort"}
    ).status_code == 401
    ok = fresh.post(
        "/auth/login", json={"identifier": "user@example.com", "password": temp}
    )
    assert ok.status_code == 200


def test_reset_unbekannter_nutzer_ist_404(app, monkeypatch):
    _make_admin(monkeypatch, ADMIN_EMAIL)
    admin, _ = _register(app, ADMIN_EMAIL, "chef")
    assert admin.post("/door/users/999999/reset-password").status_code == 404


# --- Löschen --------------------------------------------------------------------


def test_admin_loescht_fremdes_konto(app, monkeypatch):
    _make_admin(monkeypatch, ADMIN_EMAIL)
    admin, _ = _register(app, ADMIN_EMAIL, "chef")
    target, target_body = _register(app, "user@example.com", "user")

    assert admin.delete(f"/door/users/{target_body['id']}").status_code == 204
    # Weg aus der Liste, und der Nutzer kann sich nicht mehr anmelden.
    emails = {u["email"] for u in admin.get("/door/users").json()}
    assert "user@example.com" not in emails
    fresh = TestClient(app)
    assert fresh.post(
        "/auth/login", json={"identifier": "user@example.com", "password": "geheim-passwort"}
    ).status_code == 401


def test_admin_kann_sich_nicht_selbst_loeschen(app, monkeypatch):
    _make_admin(monkeypatch, ADMIN_EMAIL)
    admin, admin_body = _register(app, ADMIN_EMAIL, "chef")
    resp = admin.delete(f"/door/users/{admin_body['id']}")
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "cannot_delete_self"


def test_loeschen_unbekannter_nutzer_ist_404(app, monkeypatch):
    _make_admin(monkeypatch, ADMIN_EMAIL)
    admin, _ = _register(app, ADMIN_EMAIL, "chef")
    assert admin.delete("/door/users/999999").status_code == 404
