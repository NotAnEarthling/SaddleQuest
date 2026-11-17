"""Tests für Accounts & Login (api/security, /auth/*)."""

import pytest
from fastapi.testclient import TestClient

from conftest import mark_verified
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


def _register(client, **overrides):
    """Registriert und markiert bei Erfolg sofort als bestätigt (§17 Pflicht-
    Verifizierung) — damit bleiben die Login-/Profil-/Logout-Tests hier von
    dem Gate unberührt; sie testen etwas anderes. Erwartete Fehlschläge (422
    bei ungültigen Daten) legen gar kein Konto an, da gibt es nichts zu
    markieren."""
    resp = client.post("/auth/register", json={**REG, **overrides})
    if resp.status_code == 201:
        mark_verified(client.app, resp.json()["id"])
    return resp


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
    resp = _register(client)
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
    _register(client)
    zweit = _register(client, username="andere")
    assert zweit.status_code == 409
    assert "E-Mail" in zweit.json()["detail"]["message"]


def test_doppelter_nutzername_wird_abgelehnt(client):
    _register(client)
    zweit = _register(client, email="andere@example.com")
    assert zweit.status_code == 409
    assert "Nutzername" in zweit.json()["detail"]["message"]


def test_zu_kurzes_passwort_abgelehnt(client):
    resp = _register(client, password="kurz")
    assert resp.status_code == 422


def test_email_ohne_at_abgelehnt(client):
    resp = _register(client, email="keinatzeichen")
    assert resp.status_code == 422


# --- Login ----------------------------------------------------------------------


def test_login_per_email_und_per_nutzername(client):
    _register(client)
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
    _register(client)
    falsch = client.post("/auth/login", json={"identifier": "nils", "password": "daneben"})
    unbekannt = client.post("/auth/login", json={"identifier": "gibtsnicht", "password": "egal"})
    assert falsch.status_code == unbekannt.status_code == 401
    # Gleiche Meldung -> verraet nicht, ob das Konto existiert.
    assert falsch.json()["detail"] == unbekannt.json()["detail"]


def test_angemeldet_bleiben_setzt_dauerhaftes_cookie(client):
    _register(client)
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


def test_cookie_ohne_secure_solange_nicht_konfiguriert(client, monkeypatch):
    # Lokale Entwicklung (http://localhost über den Vite-Proxy) und Tests: kein Secure.
    monkeypatch.delenv("SADDLEQUEST_COOKIE_SECURE", raising=False)
    resp = _register(client)
    assert "secure" not in resp.headers["set-cookie"].lower()


def test_cookie_secure_hinter_https(client, monkeypatch):
    # Öffentliche Instanz (Cloudflare Tunnel → https://saddlequest.de): Cookie nur
    # über HTTPS, auch beim Abmelden mit denselben Attributen gelöscht.
    monkeypatch.setenv("SADDLEQUEST_COOKIE_SECURE", "true")
    resp = _register(client)
    cookie = resp.headers["set-cookie"].lower()
    assert "secure" in cookie and "httponly" in cookie and "samesite=lax" in cookie
    out = client.post("/auth/logout")
    assert "secure" in out.headers["set-cookie"].lower()


# --- Logout / geschützt ---------------------------------------------------------


def test_logout_beendet_die_sitzung(client):
    _register(client)
    assert client.get("/auth/me").status_code == 200
    client.post("/auth/logout")
    assert client.get("/auth/me").status_code == 401


def test_me_ohne_anmeldung_ist_401(client):
    assert client.get("/auth/me").status_code == 401


def test_konto_loeschen_entfernt_das_konto(client):
    _register(client)
    assert client.delete("/auth/me").status_code == 204
    # Danach abgemeldet UND das Konto ist weg (Login schlaegt fehl).
    assert client.get("/auth/me").status_code == 401
    erneut = client.post("/auth/login", json={"identifier": "nils", "password": "geheim-passwort"})
    assert erneut.status_code == 401


def test_konto_loeschen_ohne_anmeldung_ist_401(client):
    assert client.delete("/auth/me").status_code == 401


# --- Profil / Konto ändern (/me/profile, /me/email, /me/password) ---------------


def test_profil_aendern_speichert_neue_werte(client):
    _register(client)
    # Radtyp/Gewicht liegen seit dem Stall (§13) je Rad, nicht mehr im Profil.
    resp = client.patch(
        "/me/profile",
        json={
            "rider_weight_kg": 61.0,
            "sex": "female",
            "birth_year": 1985,
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["rider_weight_kg"] == 61.0
    assert body["sex"] == "female"
    assert body["birth_year"] == 1985
    # Persistiert — beim nächsten Laden noch da.
    assert client.get("/auth/me").json()["rider_weight_kg"] == 61.0


def test_profil_aendern_ohne_anmeldung_ist_401(client):
    assert client.patch("/me/profile", json={
        "rider_weight_kg": 61.0, "bike_weight_kg": 9.5,
        "bike_type": "road", "sex": "female", "birth_year": 1985,
    }).status_code == 401


def test_profil_negatives_gewicht_abgelehnt(client):
    _register(client)
    resp = client.patch("/me/profile", json={
        "rider_weight_kg": -5, "bike_weight_kg": 9.5,
        "bike_type": "road", "sex": "female", "birth_year": 1985,
    })
    assert resp.status_code == 422


def test_email_aendern(client):
    _register(client)
    resp = client.patch("/me/email", json={"email": "neu@example.com", "current_password": "geheim-passwort"})
    assert resp.status_code == 200
    assert resp.json()["email"] == "neu@example.com"
    # Login geht jetzt mit der neuen Adresse.
    client.post("/auth/logout")
    assert client.post(
        "/auth/login", json={"identifier": "neu@example.com", "password": "geheim-passwort"}
    ).status_code == 200


def test_email_aendern_auf_vergebene_adresse_ist_409(client):
    _register(client)
    client.post("/auth/logout")
    _register(client, email="zwei@example.com", username="zwei")
    # Als „zwei" angemeldet — will die schon vergebene Adresse von „nils".
    kollision = client.patch("/me/email", json={"email": "nils@example.com", "current_password": "geheim-passwort"})
    assert kollision.status_code == 409


def test_email_auf_die_eigene_adresse_ist_ok(client):
    _register(client)
    # Dieselbe Adresse erneut zu setzen darf nicht an der Eindeutigkeit scheitern.
    assert client.patch("/me/email", json={"email": "nils@example.com", "current_password": "geheim-passwort"}).status_code == 200


def test_email_aendern_nur_mit_richtigem_passwort(client):
    """Gestohlenes Session-Cookie allein reicht nicht: Ohne das aktuelle
    Passwort bleibt die Adresse (und damit „Passwort vergessen") beim Besitzer."""
    _register(client)
    falsch = client.patch("/me/email", json={"email": "dieb@example.com", "current_password": "falsch"})
    assert falsch.status_code == 403
    assert falsch.json()["detail"]["code"] == "wrong_password"
    ohne = client.patch("/me/email", json={"email": "dieb@example.com"})
    assert ohne.status_code == 422
    assert client.get("/auth/me").json()["email"] == "nils@example.com"


def test_passwort_aendern_mit_richtigem_alten(client):
    _register(client)
    resp = client.patch(
        "/me/password",
        json={"current_password": "geheim-passwort", "new_password": "ganz-neues-geheimnis"},
    )
    assert resp.status_code == 204
    # Altes Passwort gilt nicht mehr, neues schon.
    client.post("/auth/logout")
    assert client.post(
        "/auth/login", json={"identifier": "nils", "password": "geheim-passwort"}
    ).status_code == 401
    assert client.post(
        "/auth/login", json={"identifier": "nils", "password": "ganz-neues-geheimnis"}
    ).status_code == 200


def test_passwort_aendern_mit_falschem_alten_ist_403(client):
    _register(client)
    resp = client.patch(
        "/me/password",
        json={"current_password": "daneben", "new_password": "ganz-neues-geheimnis"},
    )
    assert resp.status_code == 403
    # Das Passwort ist unverändert geblieben — altes gilt weiter.
    client.post("/auth/logout")
    assert client.post(
        "/auth/login", json={"identifier": "nils", "password": "geheim-passwort"}
    ).status_code == 200


def test_neues_passwort_zu_kurz_abgelehnt(client):
    _register(client)
    resp = client.patch(
        "/me/password", json={"current_password": "geheim-passwort", "new_password": "kurz"}
    )
    assert resp.status_code == 422


# --- Willkommens-Tutorial (Flag tutorial_seen) --------------------------------


def test_tutorial_seen_startet_false_und_laesst_sich_merken(client):
    reg = _register(client)
    assert reg.status_code == 201
    assert reg.json()["tutorial_seen"] is False
    # Merken → True, und /auth/me spiegelt es.
    marked = client.post("/me/tutorial-seen")
    assert marked.status_code == 200 and marked.json()["tutorial_seen"] is True
    assert client.get("/auth/me").json()["tutorial_seen"] is True
    # Idempotent.
    assert client.post("/me/tutorial-seen").json()["tutorial_seen"] is True


def test_tutorial_seen_braucht_anmeldung(client):
    assert client.post("/me/tutorial-seen").status_code == 401
