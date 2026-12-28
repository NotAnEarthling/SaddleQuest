"""API-Tests der Werkstatt (routes/workshop.py, services/maintenance.py)."""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from conftest import mark_verified
from saddlequest.api import create_app
from saddlequest.db.migrate import upgrade_head
from saddlequest.db.models import BikeComponent, Ride, User

_BASE = {
    "password": "geheim-passwort",
    "rider_weight_kg": 70.0,
    "bike_weight_kg": 10.0,
    "bike_type": "gravel",
    "sex": "male",
    "birth_year": 1990,
}


@pytest.fixture()
def app(tmp_path):
    database_url = f"sqlite:///{tmp_path / 'test.db'}"
    upgrade_head(database_url)
    return create_app(database_url=database_url, osm_cache_dir=tmp_path / "cache")


def _register(app, who: str = "nils") -> tuple[TestClient, int]:
    client = TestClient(app)
    resp = client.post(
        "/auth/register",
        json={**_BASE, "email": f"{who}@example.com", "username": who.capitalize()},
    )
    assert resp.status_code == 201, resp.text
    uid = resp.json()["id"]
    mark_verified(app, uid)
    return client, uid


def _bike_id(client: TestClient) -> int:
    return client.get("/me/bikes").json()[0]["id"]


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _add_rides(app, uid: int, bike_id: int, kms: list[float], *, start: datetime, rain_km: float = 0.0):
    with app.state.session_factory() as session:
        for i, km in enumerate(kms):
            session.add(
                Ride(
                    user_id=uid,
                    bike_id=bike_id,
                    source_format="gpx",
                    start_time=start + timedelta(hours=i),
                    duration_s=km / 25 * 3600,
                    moving_time_s=km / 25 * 3600,
                    distance_m=km * 1000,
                    best_5min_w=None,
                    best_20min_w=None,
                    normalized_power_w=None,
                    intensity_factor=None,
                    effort_score=None,
                    rpe=None,
                    surface_shares={"asphalt": 1.0},
                    weather={"rain_m": rain_km * 1000},
                )
            )
        session.commit()


def _comp(workshop: dict, kind: str) -> dict:
    return next(c for c in workshop["components"] if c["kind"] == kind)


def _gold(app, uid: int) -> int:
    with app.state.session_factory() as session:
        return session.get(User, uid).gold or 0


def test_neues_rad_bekommt_katalog_teile_ohne_assistent(app):
    client, _ = _register(app)
    ws = client.get(f"/me/bikes/{_bike_id(client)}/workshop").json()
    kinds = {c["kind"] for c in ws["components"]}
    assert {"chain", "brake_pads", "tires", "tubeless", "bike"} <= kinds
    assert "fork" not in kinds
    assert ws["setup_pending"] is False
    assert ws["top_shape"] is True


def test_bestandsrad_startet_unbekannt_ohne_quest_lawine(app):
    client, uid = _register(app)
    bike = _bike_id(client)
    _add_rides(app, uid, bike, [100.0] * 30, start=_now() - timedelta(days=20))
    ws = client.get(f"/me/bikes/{bike}/workshop").json()
    assert ws["setup_pending"] is True
    assert ws["due_count"] == 0  # Zähler starten jetzt, nicht bei Fahrt 1
    due = client.get("/me/workshop/due").json()
    assert due["quests"] == []
    assert due["inventory"][0]["bike_id"] == bike


def test_faellige_pruefung_wird_quest_und_zahlt_gold_einmal(app):
    client, uid = _register(app)
    bike = _bike_id(client)
    client.get(f"/me/bikes/{bike}/workshop")  # legt die Teile an (neues Rad)
    with app.state.session_factory() as session:
        for c in session.query(BikeComponent).all():
            c.installed_at = _now() - timedelta(days=30)
        session.commit()
    _add_rides(app, uid, bike, [110.0] * 10, start=_now() - timedelta(days=5))

    due = client.get("/me/workshop/due").json()
    kinds = [(q["kind"], q["task"]) for q in due["quests"]]
    assert ("brake_pads", "check") == kinds[0]  # Sicherheit zuerst
    assert ("chain", "check") in kinds or due["more"] > 0
    assert ("chain", "lube") not in kinds  # Kettenpflege ohne Regen keine Quest

    ws = client.get(f"/me/bikes/{bike}/workshop").json()
    chain = _comp(ws, "chain")
    gold_before = _gold(app, uid)
    resp = client.post(f"/me/components/{chain['id']}/events", json={"task": "check", "result": "ok"})
    assert resp.status_code == 201, resp.text
    assert resp.json()["gold"] == 3
    assert _gold(app, uid) == gold_before + 3

    again = client.post(f"/me/components/{chain['id']}/events", json={"task": "check", "result": "ok"})
    assert again.json()["gold"] == 0  # Zähler steht auf null → nicht fällig

    # Zurücknehmen zieht das Gold wieder ab.
    client.delete(f"/me/maintenance-events/{again.json()['event_id']}")
    assert client.delete(f"/me/maintenance-events/{resp.json()['event_id']}").status_code == 204
    assert _gold(app, uid) == gold_before


def test_tausch_legt_neues_teil_an_und_rueckgaengig_stellt_altes_wieder_her(app):
    client, uid = _register(app)
    bike = _bike_id(client)
    ws = client.get(f"/me/bikes/{bike}/workshop").json()
    chain_id = _comp(ws, "chain")["id"]
    with app.state.session_factory() as session:
        session.get(BikeComponent, chain_id).installed_at = _now() - timedelta(days=60)
        session.commit()
    _add_rides(app, uid, bike, [100.0] * 12, start=_now() - timedelta(days=10))

    resp = client.post(
        f"/me/components/{chain_id}/events",
        json={"task": "check", "result": "replaced", "new_label": "KMC X11"},
    ).json()
    assert resp["gold"] == 6
    assert resp["replaced_km"] == 1200
    ws = client.get(f"/me/bikes/{bike}/workshop").json()
    chain = _comp(ws, "chain")
    assert chain["id"] == resp["new_component_id"]
    assert chain["label"] == "KMC X11"
    assert chain["previous_lifetimes_km"] == [1200]
    assert chain["tasks"][0]["km_driven"] == 0

    client.delete(f"/me/maintenance-events/{resp['event_id']}")
    ws = client.get(f"/me/bikes/{bike}/workshop").json()
    assert _comp(ws, "chain")["id"] == chain_id


def test_wochen_deckel_greift(app):
    client, uid = _register(app)
    bike = _bike_id(client)
    ws = client.get(f"/me/bikes/{bike}/workshop").json()
    with app.state.session_factory() as session:
        for c in session.query(BikeComponent).all():
            c.installed_at = _now() - timedelta(days=800)
        session.commit()
    # Nach > 2 Jahren sind alle Zeit-Aufgaben fällig: Jahresinspektion (10),
    # Bremsflüssigkeit (6), Tubeless (6) … — Summe deutlich über 20.
    total = 0
    for kind, task in [("bike", "inspect"), ("brake_fluid", "service"), ("tubeless", "service")]:
        cid = _comp(ws, kind)["id"]
        total += client.post(f"/me/components/{cid}/events", json={"task": task}).json()["gold"]
    assert total == 20


def test_einrichtung_offset_und_unbekannt(app):
    client, uid = _register(app)
    bike = _bike_id(client)
    _add_rides(app, uid, bike, [50.0], start=_now() - timedelta(days=3))
    ws = client.get(f"/me/bikes/{bike}/workshop").json()
    chain = _comp(ws, "chain")
    pads = _comp(ws, "brake_pads")
    tubeless = _comp(ws, "tubeless")
    resp = client.post(
        f"/me/bikes/{bike}/workshop/setup",
        json={"entries": [
            {"component_id": chain["id"], "state": "km", "km": 1200},
            {"component_id": pads["id"], "state": "new"},
            {"component_id": tubeless["id"], "state": "absent"},
        ]},
    )
    assert resp.status_code == 204, resp.text
    ws = client.get(f"/me/bikes/{bike}/workshop").json()
    chain = _comp(ws, "chain")
    assert chain["tasks"][1]["state"] == "due"  # 1.200 von 1.000 km
    assert _comp(ws, "tubeless")["hidden"] is True
    # Offset aus der Einrichtung zahlt im ersten Intervall kein Gold.
    got = client.post(f"/me/components/{chain['id']}/events", json={"task": "check"}).json()
    assert got["gold"] == 0 and got["was_due"] is True


def test_spaeter_erinnern_blendet_quest_aus(app):
    client, uid = _register(app)
    bike = _bike_id(client)
    ws = client.get(f"/me/bikes/{bike}/workshop").json()
    pads = _comp(ws, "brake_pads")
    with app.state.session_factory() as session:
        session.get(BikeComponent, pads["id"]).installed_at = _now() - timedelta(days=30)
        session.commit()
    _add_rides(app, uid, bike, [110.0] * 10, start=_now() - timedelta(days=5))
    assert any(q["component_id"] == pads["id"] for q in client.get("/me/workshop/due").json()["quests"])
    client.patch(f"/me/components/{pads['id']}", json={"snooze_task": "check"})
    assert not any(
        q["component_id"] == pads["id"] for q in client.get("/me/workshop/due").json()["quests"]
    )


def test_fremde_teile_sind_unsichtbar(app):
    nils, _ = _register(app, "nils")
    eva, _ = _register(app, "eva")
    ws = nils.get(f"/me/bikes/{_bike_id(nils)}/workshop").json()
    cid = _comp(ws, "chain")["id"]
    assert eva.post(f"/me/components/{cid}/events", json={"task": "check"}).status_code == 404
    assert eva.get(f"/me/bikes/{_bike_id(nils)}/workshop").status_code == 404


def test_falsche_aufgabe_wird_abgelehnt(app):
    client, _ = _register(app)
    ws = client.get(f"/me/bikes/{_bike_id(client)}/workshop").json()
    pads = _comp(ws, "brake_pads")
    assert client.post(f"/me/components/{pads['id']}/events", json={"task": "lube"}).status_code == 422


def test_regenfahrt_zeigt_verschleiss_in_der_auswertung(app):
    client, uid = _register(app)
    bike = _bike_id(client)
    client.get(f"/me/bikes/{bike}/workshop")
    with app.state.session_factory() as session:
        for c in session.query(BikeComponent).all():
            c.installed_at = _now() - timedelta(days=30)
        session.commit()
    _add_rides(app, uid, bike, [30.0], start=_now() - timedelta(days=1), rain_km=15)
    with app.state.session_factory() as session:
        ride_id = session.query(Ride).one().id
    wear = client.get(f"/me/rides/{ride_id}/wear").json()
    assert wear["chain_km_effective"] == pytest.approx(30 * (1 + 0.5 * 1.0), rel=0.01)
    assert {"kind": "chain", "task": "lube"}.items() <= wear["newly_due"][0].items()
    due = client.get("/me/workshop/due").json()
    assert any(q["kind"] == "chain" and q["task"] == "lube" for q in due["quests"])


def test_eigenes_bauteil_und_export(app):
    client, _ = _register(app)
    bike = _bike_id(client)
    resp = client.post(f"/me/bikes/{bike}/components", json={"label": "Dynamo", "interval_km": 3000})
    assert resp.status_code == 201
    ws = client.get(f"/me/bikes/{bike}/workshop").json()
    custom = _comp(ws, "custom")
    assert custom["label"] == "Dynamo"
    assert custom["tasks"][0]["interval"] == {"km": 3000.0}


# --- Vorn/hinten und Handy-Erinnerungen (Werkstatt-Ausbau 27.12.2026) ------------


def _age_components(app, days: int = 30) -> None:
    with app.state.session_factory() as session:
        for c in session.query(BikeComponent).all():
            c.installed_at = _now() - timedelta(days=days)
        session.commit()


def test_reifen_und_belaege_vorn_und_hinten_getrennt(app):
    client, uid = _register(app)
    bike = _bike_id(client)
    ws = client.get(f"/me/bikes/{bike}/workshop").json()
    tires = [c for c in ws["components"] if c["kind"] == "tires"]
    pads = [c for c in ws["components"] if c["kind"] == "brake_pads"]
    assert [c["position"] for c in tires] == ["front", "rear"]
    assert [c["position"] for c in pads] == ["front", "rear"]
    assert _comp(ws, "chain")["position"] is None

    # 1.100 km Gravel: Hinterreifen (1.000) fällig, Vorderreifen (1.600) nicht;
    # vordere Beläge (1.000) fällig, hintere (1.500) nicht.
    _age_components(app)
    _add_rides(app, uid, bike, [110.0] * 10, start=_now() - timedelta(days=5))
    ws = client.get(f"/me/bikes/{bike}/workshop").json()
    state = {(c["kind"], c["position"]): c["tasks"][0]["state"] for c in ws["components"]
             if c["kind"] in ("tires", "brake_pads")}
    assert state[("tires", "rear")] == "due"
    assert state[("tires", "front")] == "ok"
    assert state[("brake_pads", "front")] == "due"
    assert state[("brake_pads", "rear")] == "ok"

    # Tausch hinten: Das neue Teil bleibt hinten, vorn ist unberührt.
    rear = next(c for c in ws["components"] if c["kind"] == "tires" and c["position"] == "rear")
    res = client.post(f"/me/components/{rear['id']}/events", json={"task": "check", "result": "replaced"})
    ws = client.get(f"/me/bikes/{bike}/workshop").json()
    new = next(c for c in ws["components"] if c["id"] == res.json()["new_component_id"])
    assert new["position"] == "rear"
    assert len([c for c in ws["components"] if c["kind"] == "tires"]) == 2


def test_eigener_reifen_braucht_position(app):
    client, _ = _register(app)
    bike = _bike_id(client)
    bad = client.post(f"/me/bikes/{bike}/components", json={"kind": "tires", "label": "Spikes"})
    assert bad.status_code == 422
    ok = client.post(f"/me/bikes/{bike}/components",
                     json={"kind": "tires", "label": "Spikes", "position": "front"})
    assert ok.status_code == 201
    chain = client.post(f"/me/bikes/{bike}/components", json={"kind": "chain", "position": "rear"})
    assert chain.status_code == 422


def test_erinnerungen_fuers_handy(app):
    client, uid = _register(app)
    bike = _bike_id(client)
    empty = client.get("/me/workshop/reminders").json()
    assert empty == {"enabled": True, "items": [], "title": None, "body": None, "path": None}

    client.get(f"/me/bikes/{bike}/workshop")
    _age_components(app)
    _add_rides(app, uid, bike, [110.0] * 10, start=_now() - timedelta(days=5))
    rem = client.get("/me/workshop/reminders").json()
    texts = [i["text"] for i in rem["items"]]
    assert texts[0] == "Bremsbeläge vorn prüfen"  # Sicherheit zuerst
    assert "Hinterreifen prüfen" in texts
    assert "Vorderreifen prüfen" not in texts
    assert "Kette reinigen und ölen" not in texts  # ohne Regen keine Mahnung
    assert rem["title"].startswith("🔧 Werkstatt")
    assert rem["path"] == f"/werkstatt/{bike}"
    keys = {i["key"] for i in rem["items"]}
    assert len(keys) == len(rem["items"])
    # Stabil: zweiter Abruf, gleiche Schlüssel.
    assert {i["key"] for i in client.get("/me/workshop/reminders").json()["items"]} == keys

    en = client.get("/me/workshop/reminders", headers={"Accept-Language": "en-GB,en;q=0.9"}).json()
    assert en["items"][0]["text"] == "Check the front brake pads"

    # Erledigt → weg; „Später erinnern" → weg.
    pads = next(i for i in rem["items"] if i["kind"] == "brake_pads")
    client.post(f"/me/components/{pads['component_id']}/events", json={"task": "check", "result": "ok"})
    tire = next(i for i in rem["items"] if i["kind"] == "tires")
    client.patch(f"/me/components/{tire['component_id']}", json={"snooze_task": "check"})
    left = {i["component_id"] for i in client.get("/me/workshop/reminders").json()["items"]}
    assert pads["component_id"] not in left
    assert tire["component_id"] not in left

    # Ausschalten.
    assert client.put("/me/workshop/reminders", json={"enabled": False}).status_code == 204
    off = client.get("/me/workshop/reminders").json()
    assert off["enabled"] is False and off["items"] == []
    assert client.get(f"/me/bikes/{bike}/workshop").json()["reminders_enabled"] is False


def test_kettenschmierung_wachs_verlaengert_intervalle(app):
    client, uid = _register(app)
    bike = _bike_id(client)
    ws = client.get(f"/me/bikes/{bike}/workshop").json()
    assert ws["bike"]["chain_lube"] is None
    assert ws["chain_lubes"] == ["oil", "drip_wax", "hot_wax"]
    before = next(t for t in _comp(ws, "chain")["tasks"] if t["task"] == "check")

    resp = client.put(f"/me/bikes/{bike}/workshop/chain-lube", json={"chain_lube": "hot_wax"})
    assert resp.status_code == 204, resp.text
    ws = client.get(f"/me/bikes/{bike}/workshop").json()
    assert ws["bike"]["chain_lube"] == "hot_wax"
    after = next(t for t in _comp(ws, "chain")["tasks"] if t["task"] == "check")
    assert after["interval"]["km"] == before["interval"]["km"] * 2
    pads = next(t for t in _comp(ws, "brake_pads")["tasks"] if t["task"] == "check")
    assert pads["interval"] == pads["catalog_interval"]

    bad = client.put(f"/me/bikes/{bike}/workshop/chain-lube", json={"chain_lube": "fett"})
    assert bad.status_code == 422
    other, _ = _register(app, "eve")
    assert other.put(f"/me/bikes/{bike}/workshop/chain-lube", json={"chain_lube": "oil"}).status_code == 404
    assert client.put(f"/me/bikes/{bike}/workshop/chain-lube", json={"chain_lube": None}).status_code == 204
