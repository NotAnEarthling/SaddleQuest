"""Tests fürs Aussehen (/me/appearance) und die Gold-Währung (§11, /door + UserOut).

Aussehen ist reine Ausdrucks-Ökonomie: gespeicherte Slot-Wahl, validiert; Gold ist
die weiche Währung, die ein Admin vergeben kann. Beides nie ein Spielvorteil.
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
            "top": {"item_id": "top_jersey", "tint": "#3A2F27"},  # freies Teil
            "helmet": {"item_id": None},  # „keiner" (Helm aus)
            "figure_base": {"item_id": "female"},  # kosmetischer Override
        }
    }
    body = client.put("/me/appearance", json=payload).json()
    assert body["resolved_figure_base"] == "female"
    assert body["slots"]["top"]["tint"] == "#3a2f27"  # normalisiert (lowercase)
    assert body["slots"]["helmet"]["item_id"] is None  # „keiner" bleibt erhalten
    # persistiert
    again = client.get("/me/appearance").json()
    assert again["slots"]["top"]["item_id"] == "top_jersey"


def test_appearance_lehnt_identitaets_slots_ab(app):
    # Hautton/Haare/Augenfarbe/Bart gehören zur freien Identität (/me/character),
    # nicht zur Garderobe — doppelte Quelle für dieselbe Farbe wäre genau die
    # Dopplung, die wir vermeiden wollen.
    client, _ = _register(app, "u@e.com", "usr")
    for slot in ("skin", "hair", "eyes", "beard"):
        assert client.put("/me/appearance", json={"slots": {slot: {"item_id": "x"}}}).status_code == 422


def test_appearance_lehnt_unbekannten_slot_ab(app):
    client, _ = _register(app, "u@e.com", "usr")
    assert client.put("/me/appearance", json={"slots": {"wings": {"item_id": "x"}}}).status_code == 422


def test_appearance_lehnt_ungueltige_werte_ab(app):
    client, _ = _register(app, "u@e.com", "usr")
    assert client.put("/me/appearance", json={"slots": {"top": {"tint": "rot"}}}).status_code == 422
    assert client.put("/me/appearance", json={"slots": {"figure_base": {"item_id": "alien"}}}).status_code == 422
    assert client.put("/me/appearance", json={"slots": {"hair": {"item_id": "Bad Id!"}}}).status_code == 422


def test_appearance_braucht_anmeldung(app):
    assert TestClient(app).get("/me/appearance").status_code == 401


# --- Kosmetik-Katalog + Kauf ---------------------------------------------------


def test_cosmetics_liste_zeigt_besitz_und_sperren(app):
    client, _ = _register(app, "u@e.com", "usr")
    data = client.get("/me/cosmetics").json()
    assert data["gold"] == 0 and data["level"] == 1
    by_id = {i["id"]: i for i in data["items"]}
    assert by_id["helmet_road"]["owned"] is True  # frei
    assert by_id["glasses_mirror"]["owned"] is False
    assert by_id["glasses_mirror"]["locked_reason"] == "gold"  # kaufbar
    assert by_id["helmet_pro"]["owned"] is False
    assert by_id["helmet_pro"]["locked_reason"] == "level"  # erspielbar (Level 5)


def test_kauf_mit_gold(app, monkeypatch):
    monkeypatch.setenv(ADMIN_EMAILS_ENV, ADMIN_EMAIL)
    admin, _ = _register(app, ADMIN_EMAIL, "chef")
    user, ub = _register(app, "u@e.com", "usr")

    # Ohne Gold: Kauf scheitert.
    assert user.post("/me/cosmetics/glasses_mirror/buy").status_code == 400
    admin.post(f"/door/users/{ub['id']}/gold", json={"amount": 200})
    bought = user.post("/me/cosmetics/glasses_mirror/buy")
    assert bought.status_code == 200
    assert bought.json()["gold"] == 50  # 200 - 150
    assert "glasses_mirror" in bought.json()["unlocked"]
    # Nochmal kaufen → schon besessen.
    assert user.post("/me/cosmetics/glasses_mirror/buy").status_code == 409
    # Erspielbares Teil ist NICHT käuflich.
    assert user.post("/me/cosmetics/top_champion/buy").status_code == 400
    # Unbekanntes Teil.
    assert user.post("/me/cosmetics/gibtsnicht/buy").status_code == 404


def test_appearance_prueft_besitz_und_nullbarkeit(app, monkeypatch):
    monkeypatch.setenv(ADMIN_EMAILS_ENV, ADMIN_EMAIL)
    admin, _ = _register(app, ADMIN_EMAIL, "chef")
    user, ub = _register(app, "u@e.com", "usr")

    # Gesperrtes Gold-Teil anlegen → 403.
    assert user.put(
        "/me/appearance", json={"slots": {"glasses": {"item_id": "glasses_mirror"}}}
    ).status_code == 403
    # Freies Teil → ok.
    assert user.put(
        "/me/appearance", json={"slots": {"glasses": {"item_id": "glasses_sport"}}}
    ).status_code == 200
    # Unbekanntes Teil für den Slot → 422.
    assert user.put(
        "/me/appearance", json={"slots": {"helmet": {"item_id": "helmet_alien"}}}
    ).status_code == 422
    # „keiner" für nullbaren Slot (Helm) ok, für nicht-nullbaren (Trikot) nicht.
    assert user.put("/me/appearance", json={"slots": {"helmet": {"item_id": None}}}).status_code == 200
    assert user.put("/me/appearance", json={"slots": {"top": {"item_id": None}}}).status_code == 422

    # Nach dem Kauf lässt sich das Gold-Teil anlegen.
    admin.post(f"/door/users/{ub['id']}/gold", json={"amount": 200})
    user.post("/me/cosmetics/glasses_mirror/buy")
    assert user.put(
        "/me/appearance", json={"slots": {"glasses": {"item_id": "glasses_mirror"}}}
    ).status_code == 200


def test_glastoenung_eigener_slot(app, monkeypatch):
    """Brillengläser (Slot lens): frei, „Original" (keiner), kaufbar, erspielbar."""
    monkeypatch.setenv(ADMIN_EMAILS_ENV, ADMIN_EMAIL)
    admin, _ = _register(app, ADMIN_EMAIL, "chef")
    user, ub = _register(app, "l@e.com", "lens")

    def put_lens(item_id):
        return user.put(
            "/me/appearance",
            json={"slots": {"glasses": {"item_id": "glasses_sport"}, "lens": {"item_id": item_id}}},
        )

    assert put_lens("lens_bronze").status_code == 200        # frei
    assert put_lens(None).status_code == 200                 # Originalglas des Modells
    assert put_lens("lens_mirror_blue").status_code == 403   # Gold, noch nicht gekauft
    assert put_lens("lens_mirror_gold").status_code == 403   # erspielbar erst ab Level 8
    assert put_lens("glasses_sport").status_code == 422      # gehört nicht in den Slot

    admin.post(f"/door/users/{ub['id']}/gold", json={"amount": 150})
    assert user.post("/me/cosmetics/lens_mirror_blue/buy").status_code == 200
    assert put_lens("lens_mirror_blue").status_code == 200
    assert user.get("/me/appearance").json()["slots"]["lens"]["item_id"] == "lens_mirror_blue"

    # Der Katalog zeigt die Gläser mit Sperrgrund — Grundlage für Editor und Shop.
    by_id = {i["id"]: i for i in user.get("/me/cosmetics").json()["items"]}
    assert by_id["lens_smoke"]["owned"] is True
    assert by_id["lens_neon_cyan"]["locked_reason"] == "gold"
    assert by_id["lens_mirror_gold"]["locked_reason"] == "level"
