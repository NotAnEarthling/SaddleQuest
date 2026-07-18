"""Tests für Accounts & Login (api/security, /auth/*)."""

import pytest
from fastapi.testclient import TestClient

from saddlequest.api import create_app
from saddlequest.api.security import hash_password, verify_password
from saddlequest.db.migrate import upgrade_head

REG = {
    "email": "nils@example.com",
    "username": "nils",
    "password": "geheim-passwort",
    "name": "Nils",
    "rider_weight_kg": 66.4,
    "bike_weight_kg": 14.0,
    "bike_type": "gravel",
    "sex": "male",
    "birth_year": 1990,
}


@pytest.fixture()
def client(tmp_path):
    database_url = f"sqlite:///{tmp_path / 'test.db'}"
    upgrade_head(database_url)
    app = create_app(database_url=database_url, osm_cache_dir=tmp_path / "cache")
    with TestClient(app) as test_client:
        yield test_client


# --- Passwort-Hashing (api/security) --------------------------------------------


def test_hash_ist_kein_klartext_und_verifiziert():
    h = hash_password("geheim-passwort")
    assert "geheim-passwort" not in h
    assert h.startswith("scrypt$")
    assert verify_password("geheim-passwort", h)
    assert not verify_password("falsch", h)


def test_gleiches_passwort_zwei_verschiedene_hashes():
    # Zufaelliges Salt -> nie zweimal derselbe Hash (kein Rainbow-Table-Angriff).
    assert hash_password("x") != hash_password("x")


def test_kaputter_hash_gilt_als_falsch_statt_zu_knallen():
    assert verify_password("x", "unsinn") is False


# --- Registrierung --------------------------------------------------------------


def test_register_legt_konto_an_und_ich_bin_eingeloggt(client):
    resp = client.post("/auth/register", json=REG)
    assert resp.status_code == 201
    body = resp.json()
    assert body["email"] == "nils@example.com"
    assert body["username"] == "nils"
    assert "password" not in body and "password_hash" not in body
    # Cookie ist gesetzt -> /auth/me kennt mich (TestClient traegt Cookies mit).
    me = client.get("/auth/me")
    assert me.status_code == 200
    assert me.json()["id"] == body["id"]


def test_doppelte_email_wird_abgelehnt(client):
    client.post("/auth/register", json=REG)
    zweit = client.post("/auth/register", json={**REG, "username": "andere"})
    assert zweit.status_code == 409
    assert "E-Mail" in zweit.json()["detail"]


def test_doppelter_nutzername_wird_abgelehnt(client):
    client.post("/auth/register", json=REG)
    zweit = client.post("/auth/register", json={**REG, "email": "andere@example.com"})
    assert zweit.status_code == 409
    assert "Nutzername" in zweit.json()["detail"]


def test_zu_kurzes_passwort_abgelehnt(client):
    resp = client.post("/auth/register", json={**REG, "password": "kurz"})
    assert resp.status_code == 422


def test_email_ohne_at_abgelehnt(client):
    resp = client.post("/auth/register", json={**REG, "email": "keinatzeichen"})
    assert resp.status_code == 422


# --- Login ----------------------------------------------------------------------


def test_login_per_email_und_per_nutzername(client):
    client.post("/auth/register", json=REG)
    client.post("/auth/logout")
    per_mail = client.post(
        "/auth/login", json={"identifier": "nils@example.com", "password": "geheim-passwort"}
    )
    assert per_mail.status_code == 200
    client.post("/auth/logout")
    per_name = client.post(
        "/auth/login", json={"identifier": "nils", "password": "geheim-passwort"}
    )
    assert per_name.status_code == 200


def test_falsches_passwort_und_unbekannt_gleich_401(client):
    client.post("/auth/register", json=REG)
    falsch = client.post("/auth/login", json={"identifier": "nils", "password": "daneben"})
    unbekannt = client.post("/auth/login", json={"identifier": "gibtsnicht", "password": "egal"})
    assert falsch.status_code == unbekannt.status_code == 401
    # Gleiche Meldung -> verraet nicht, ob das Konto existiert.
    assert falsch.json()["detail"] == unbekannt.json()["detail"]


def test_angemeldet_bleiben_setzt_dauerhaftes_cookie(client):
    client.post("/auth/register", json=REG)
    client.post("/auth/logout")
    mit = client.post(
        "/auth/login",
        json={"identifier": "nils", "password": "geheim-passwort", "remember_me": True},
    )
    assert "max-age" in mit.headers["set-cookie"].lower()  # dauerhaft -> Auto-Login
    client.post("/auth/logout")
    ohne = client.post(
        "/auth/login",
        json={"identifier": "nils", "password": "geheim-passwort", "remember_me": False},
    )
    assert "max-age" not in ohne.headers["set-cookie"].lower()  # Sitzungs-Cookie


# --- Logout / geschützt ---------------------------------------------------------


def test_logout_beendet_die_sitzung(client):
    client.post("/auth/register", json=REG)
    assert client.get("/auth/me").status_code == 200
    client.post("/auth/logout")
    assert client.get("/auth/me").status_code == 401


def test_me_ohne_anmeldung_ist_401(client):
    assert client.get("/auth/me").status_code == 401


def test_konto_loeschen_entfernt_das_konto(client):
    client.post("/auth/register", json=REG)
    assert client.delete("/auth/me").status_code == 204
    # Danach abgemeldet UND das Konto ist weg (Login schlaegt fehl).
    assert client.get("/auth/me").status_code == 401
    erneut = client.post("/auth/login", json={"identifier": "nils", "password": "geheim-passwort"})
    assert erneut.status_code == 401


def test_konto_loeschen_ohne_anmeldung_ist_401(client):
    assert client.delete("/auth/me").status_code == 401
