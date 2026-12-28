"""Tests für den Rad-Umbau (Werkstatt-Reiter „Umbau", Bike.look).

Der Look gehört dem Rad (nicht dem Nutzer), die Teile kommen aus dem Kosmetik-
Katalog und müssen dem Nutzer gehören. Reine Ausdrucks-Ökonomie: Typ, Gewicht
und Physik des Rads bleiben unberührt.
"""

import pytest
from fastapi.testclient import TestClient

from conftest import mark_verified
from saddlequest import cosmetics
from saddlequest.api import create_app
from saddlequest.db.migrate import upgrade_head


@pytest.fixture()
def app(tmp_path):
    url = f"sqlite:///{tmp_path / 't.db'}"
    upgrade_head(url)
    return create_app(database_url=url, osm_cache_dir=tmp_path / "cache")


def _register(app, email="u@e.com", username="usr"):
    client = TestClient(app)
    payload = {
        "email": email,
        "username": username,
        "password": "geheim-passwort",
        "name": "Test",
        "rider_weight_kg": 70.0,
        "bike_weight_kg": 10.0,
        "bike_type": "gravel",
        "sex": "male",
        "birth_year": 1990,
    }
    resp = client.post("/auth/register", json=payload)
    assert resp.status_code == 201, resp.text
    mark_verified(app, resp.json()["id"])
    return client


def _bike(client):
    return client.get("/me/bikes").json()[0]


# --- Katalog (rein) ---------------------------------------------------------------


def test_jedes_fach_hat_gratis_standard_der_zum_fach_passt():
    for slot, default in cosmetics.BIKE_LOOK_DEFAULTS.items():
        item = cosmetics.get_item(slot, default)
        assert item is not None, slot
        assert item.source == "free"


def test_farb_faecher_tragen_hex_varianten_faecher_variant():
    variant_slots = {"bike_wheel", "bike_tire", "bike_brake"}
    for item in cosmetics.CATALOG:
        if item.slot not in cosmetics.BIKE_SLOTS:
            continue
        if item.slot in variant_slots:
            assert item.variant and item.hex is None, item.id
        elif item.id != "bike_decal_accent":  # „wie Akzent" hat bewusst keine eigene Farbe
            assert item.hex and len(item.hex) == 7 and item.hex.startswith("#"), item.id


def test_sanitize_fuellt_luecken_und_verwirft_muell():
    look = cosmetics.sanitize_bike_look(
        {"bike_paint": "bike_paint_red", "bike_tire": "bike_paint_red", "kein_fach": "x"}
    )
    assert look["bike_paint"] == "bike_paint_red"
    assert look["bike_tire"] == "bike_tire_gravel"  # Teil aus falschem Fach → Standard
    assert "kein_fach" not in look
    assert set(look) == set(cosmetics.BIKE_SLOTS)
    assert cosmetics.sanitize_bike_look(None) == cosmetics.BIKE_LOOK_DEFAULTS
    assert cosmetics.sanitize_bike_look("müll") == cosmetics.BIKE_LOOK_DEFAULTS


# --- API ------------------------------------------------------------------------------


def test_neues_rad_hat_standard_look(app):
    client = _register(app)
    assert _bike(client)["look"] == cosmetics.BIKE_LOOK_DEFAULTS


def test_umbau_speichern_und_im_stall_sehen(app):
    client = _register(app)
    bike = _bike(client)
    resp = client.put(
        f"/me/bikes/{bike['id']}/look",
        json={"look": {"bike_paint": "bike_paint_cobalt", "bike_tire": "bike_tire_slick"}},
    )
    assert resp.status_code == 200, resp.text
    look = resp.json()["look"]
    assert look["bike_paint"] == "bike_paint_cobalt"
    assert look["bike_tire"] == "bike_tire_slick"
    assert look["bike_tape"] == "bike_tape_black"  # nicht genannt → Standard
    assert _bike(client)["look"] == look
    # Rein kosmetisch: Typ und Gewicht unverändert
    after = _bike(client)
    assert (after["bike_type"], after["bike_weight_kg"]) == (bike["bike_type"], bike["bike_weight_kg"])


def test_umbau_lehnt_unbekanntes_ab(app):
    client = _register(app)
    bid = _bike(client)["id"]
    bad_slot = client.put(f"/me/bikes/{bid}/look", json={"look": {"bike_horn": "x"}})
    assert bad_slot.status_code == 422
    bad_item = client.put(f"/me/bikes/{bid}/look", json={"look": {"bike_paint": "bike_tire_slick"}})
    assert bad_item.status_code == 422


def test_umbau_gesperrtes_teil_403(app, monkeypatch):
    locked = cosmetics.CosmeticItem(
        "bike_paint_test_gold", "bike_paint", "Test-Gold", "epic", "gold", price=999, hex="#d4a72c"
    )
    monkeypatch.setitem(cosmetics._BY_SLOT_ID, (locked.slot, locked.id), locked)
    client = _register(app)
    bid = _bike(client)["id"]
    resp = client.put(f"/me/bikes/{bid}/look", json={"look": {"bike_paint": locked.id}})
    assert resp.status_code == 403
    assert _bike(client)["look"]["bike_paint"] == "bike_paint_sage"


def test_umbau_fremdes_rad_404(app):
    a = _register(app, "a@e.com", "aaa")
    b = _register(app, "b@e.com", "bbb")
    bid = _bike(a)["id"]
    resp = b.put(f"/me/bikes/{bid}/look", json={"look": {"bike_paint": "bike_paint_red"}})
    assert resp.status_code == 404
    assert _bike(a)["look"]["bike_paint"] == "bike_paint_sage"


def test_katalog_liefert_farbe_und_variante(app):
    client = _register(app)
    items = {i["id"]: i for i in client.get("/me/cosmetics").json()["items"]}
    assert items["bike_paint_sage"]["hex"] == "#5d6b5a"
    assert items["bike_wheel_classic"]["variant"] == "classic"
    assert items["bike_wheel_classic"]["owned"] is True
