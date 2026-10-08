"""Tests für geplante gemeinsame Ausfahrten (§20 Schritt 3, /me/planned-rides).

Zwei Sichtbarkeiten: öffentlich (über die grobe Region auffindbar) und privat
(nur eingeladene Freunde). Diese Tests decken Anlegen, Discovery, Zusagen/
Austreten, die Privatsphäre-Riegel und das Aufräumen beim Kontolöschen ab.
"""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from conftest import mark_verified
from saddlequest.api import create_app
from saddlequest.db.migrate import upgrade_head

_BASE = {
    "password": "geheim-passwort",
    "rider_weight_kg": 70.0,
    "bike_weight_kg": 10.0,
    "bike_type": "road",
    "sex": "male",
    "birth_year": 1990,
}

# Treffpunkte: Potsdam-nah (dieselbe Region) und München (weit weg, andere Region).
POTSDAM = (52.40, 13.06)
POTSDAM_NAH = (52.42, 13.10)
MUENCHEN = (48.14, 11.58)


@pytest.fixture()
def app(tmp_path):
    database_url = f"sqlite:///{tmp_path / 'test.db'}"
    upgrade_head(database_url)
    return create_app(database_url=database_url, osm_cache_dir=tmp_path / "cache")


def _register(app, who: str) -> TestClient:
    client = TestClient(app)
    resp = client.post(
        "/auth/register",
        json={**_BASE, "email": f"{who}@example.com", "username": who, "name": who.capitalize()},
    )
    assert resp.status_code == 201, resp.text
    mark_verified(app, resp.json()["id"])
    return client


def _befreundet(a: TestClient, b: TestClient) -> None:
    a.post("/me/friends/requests", json={"code": b.get("/me/friend-code").json()["code"]})
    fid = b.get("/me/friends").json()["incoming"][0]["friendship_id"]
    b.post(f"/me/friends/requests/{fid}/accept")


def _uid(client: TestClient) -> int:
    return client.get("/auth/me").json()["id"]


def _future(hours: float = 24) -> str:
    return (datetime.now(timezone.utc) + timedelta(hours=hours)).isoformat()


def _create(
    client: TestClient, *, at=POTSDAM, visibility="public", invite=None, hours=24, title="Feierabendrunde"
):
    body = {
        "title": title,
        "meetup_lat": at[0],
        "meetup_lon": at[1],
        "meetup_name": "Bahnhof",
        "start_time": _future(hours),
        "visibility": visibility,
    }
    if invite is not None:
        body["invite_user_ids"] = invite
    return client.post("/me/planned-rides", json=body)


# --- Anlegen ------------------------------------------------------------------


def test_anlegen_erscheint_bei_organisierten(app):
    nils = _register(app, "nils")
    resp = _create(nils)
    assert resp.status_code == 201, resp.text
    ride = resp.json()
    assert ride["my_role"] == "organizer"
    assert ride["attendee_count"] == 1  # nur der Organisator
    mine = nils.get("/me/planned-rides").json()
    assert [r["title"] for r in mine["organizing"]] == ["Feierabendrunde"]
    assert mine["joined"] == [] and mine["invited"] == []


def test_termin_in_vergangenheit_wird_abgelehnt(app):
    nils = _register(app, "nils")
    assert _create(nils, hours=-2).status_code == 422


def test_ungueltige_sichtbarkeit_abgelehnt(app):
    nils = _register(app, "nils")
    body = {
        "title": "X",
        "meetup_lat": 52.4,
        "meetup_lon": 13.06,
        "meetup_name": "Y",
        "start_time": _future(),
        "visibility": "secret",
    }
    assert nils.post("/me/planned-rides", json=body).status_code == 422


# --- Öffentliche Discovery ----------------------------------------------------


def test_oeffentliche_ausfahrt_in_der_region_gefunden(app):
    nils = _register(app, "nils")
    kai = _register(app, "kai")  # KEIN Freund — öffentlich ist ohne Freundschaft sichtbar
    _create(nils, at=POTSDAM)
    # Kai sucht in der Nähe → findet sie.
    near = kai.get(f"/me/planned-rides/discover?lat={POTSDAM_NAH[0]}&lon={POTSDAM_NAH[1]}").json()
    assert [r["title"] for r in near] == ["Feierabendrunde"]
    assert near[0]["my_role"] == "none"
    # Weit weg (München) → nichts.
    far = kai.get(f"/me/planned-rides/discover?lat={MUENCHEN[0]}&lon={MUENCHEN[1]}").json()
    assert far == []


def test_eigene_ausfahrt_nicht_in_discovery(app):
    nils = _register(app, "nils")
    _create(nils, at=POTSDAM)
    # Der Organisator sieht die eigene Ausfahrt NICHT in der Discovery (die steht
    # unter „organisiert").
    near = nils.get(f"/me/planned-rides/discover?lat={POTSDAM[0]}&lon={POTSDAM[1]}").json()
    assert near == []


def test_private_ausfahrt_nicht_in_discovery(app):
    nils = _register(app, "nils")
    kai = _register(app, "kai")
    _create(nils, at=POTSDAM, visibility="private")
    near = kai.get(f"/me/planned-rides/discover?lat={POTSDAM[0]}&lon={POTSDAM[1]}").json()
    assert near == []


# --- Zusagen / Austreten ------------------------------------------------------


def test_oeffentliche_ausfahrt_beitreten_und_austreten(app):
    nils = _register(app, "nils")
    kai = _register(app, "kai")
    ride_id = _create(nils, at=POTSDAM).json()["id"]

    joined = kai.post(f"/me/planned-rides/{ride_id}/join")
    assert joined.status_code == 200
    assert joined.json()["my_role"] == "joined"
    assert joined.json()["attendee_count"] == 2  # Organisator + Kai
    # Steht jetzt bei Kai unter „zugesagt" und nicht mehr in der Discovery.
    assert [r["title"] for r in kai.get("/me/planned-rides").json()["joined"]] == ["Feierabendrunde"]
    assert kai.get(f"/me/planned-rides/discover?lat={POTSDAM[0]}&lon={POTSDAM[1]}").json() == []
    # Zweite Zusage → 409.
    assert kai.post(f"/me/planned-rides/{ride_id}/join").status_code == 409

    # Austreten.
    assert kai.post(f"/me/planned-rides/{ride_id}/leave").status_code == 204
    assert kai.get("/me/planned-rides").json()["joined"] == []
    assert nils.get(f"/me/planned-rides/{ride_id}").json()["attendee_count"] == 1


def test_organisator_kann_nicht_beitreten_oder_austreten(app):
    nils = _register(app, "nils")
    ride_id = _create(nils).json()["id"]
    assert nils.post(f"/me/planned-rides/{ride_id}/join").status_code == 409
    assert nils.post(f"/me/planned-rides/{ride_id}/leave").status_code == 409


# --- Private Ausfahrten + Einladungen -----------------------------------------


def test_private_nur_fuer_eingeladene_freunde_sichtbar(app):
    nils = _register(app, "nils")
    kai = _register(app, "kai")
    mara = _register(app, "mara")
    _befreundet(nils, kai)
    ride_id = _create(nils, visibility="private", invite=[_uid(kai)]).json()["id"]

    # Kai (eingeladen) sieht die Einladung; Mara (nicht eingeladen) → 404.
    assert [r["title"] for r in kai.get("/me/planned-rides").json()["invited"]] == ["Feierabendrunde"]
    assert kai.get(f"/me/planned-rides/{ride_id}").status_code == 200
    assert mara.get(f"/me/planned-rides/{ride_id}").status_code == 404
    # Mara kann auch nicht beitreten (unsichtbar → 404).
    assert mara.post(f"/me/planned-rides/{ride_id}/join").status_code == 404

    # Kai nimmt die Einladung an → zugesagt.
    kai.post(f"/me/planned-rides/{ride_id}/join")
    assert [r["title"] for r in kai.get("/me/planned-rides").json()["joined"]] == ["Feierabendrunde"]
    assert kai.get("/me/planned-rides").json()["invited"] == []


def test_nur_freunde_koennen_eingeladen_werden(app):
    nils = _register(app, "nils")
    fremd = _register(app, "fremd")  # kein Freund
    # Einladung an einen Nicht-Freund wird still verworfen.
    ride_id = _create(nils, visibility="private", invite=[_uid(fremd)]).json()["id"]
    assert fremd.get(f"/me/planned-rides/{ride_id}").status_code == 404
    assert nils.get(f"/me/planned-rides/{ride_id}").json()["invited_count"] == 0


def test_einladung_ablehnen(app):
    nils = _register(app, "nils")
    kai = _register(app, "kai")
    _befreundet(nils, kai)
    ride_id = _create(nils, visibility="private", invite=[_uid(kai)]).json()["id"]
    # Ablehnen = leave auf die invited-Zeile.
    assert kai.post(f"/me/planned-rides/{ride_id}/leave").status_code == 204
    assert kai.get("/me/planned-rides").json()["invited"] == []
    assert kai.get(f"/me/planned-rides/{ride_id}").status_code == 404  # wieder unsichtbar


# --- Löschen ------------------------------------------------------------------


def test_nur_organisator_kann_loeschen(app):
    nils = _register(app, "nils")
    kai = _register(app, "kai")
    ride_id = _create(nils, at=POTSDAM).json()["id"]
    kai.post(f"/me/planned-rides/{ride_id}/join")
    # Kai (Teilnehmer) darf nicht löschen → 404.
    assert kai.delete(f"/me/planned-rides/{ride_id}").status_code == 404
    # Nils (Organisator) löscht → weg für alle.
    assert nils.delete(f"/me/planned-rides/{ride_id}").status_code == 204
    assert kai.get("/me/planned-rides").json()["joined"] == []
    assert kai.get(f"/me/planned-rides/{ride_id}").status_code == 404


def test_konto_loeschen_raeumt_ausfahrten_ab(app):
    nils = _register(app, "nils")
    kai = _register(app, "kai")
    ride_id = _create(nils, at=POTSDAM).json()["id"]
    kai.post(f"/me/planned-rides/{ride_id}/join")
    # Nils löscht sein Konto → seine organisierte Ausfahrt verschwindet für Kai.
    assert nils.delete("/auth/me").status_code == 204
    assert kai.get("/me/planned-rides").json()["joined"] == []
    assert kai.get(f"/me/planned-rides/{ride_id}").status_code == 404
