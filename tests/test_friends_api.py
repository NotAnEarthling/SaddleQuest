"""Tests für die Community-Freundes-API (§20 Social-Layer, /me/friends, /me/friend-code).

Privacy-first: man findet einander nur über den teilbaren Freundes-Code (kein
Verzeichnis), und Freundschaft ist immer beidseitig gewollt (Anfrage →
Bestätigung). Diese Tests decken die Zustandsmaschine + die freundlichen Fehler ab.
"""

import pytest
from fastapi.testclient import TestClient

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


@pytest.fixture()
def app(tmp_path):
    database_url = f"sqlite:///{tmp_path / 'test.db'}"
    upgrade_head(database_url)
    return create_app(database_url=database_url, osm_cache_dir=tmp_path / "cache")


def _register(app, who: str) -> TestClient:
    """Ein frischer Client (eigener Cookie-Jar) mit registriertem, angemeldetem Nutzer."""
    client = TestClient(app)
    resp = client.post(
        "/auth/register",
        json={**_BASE, "email": f"{who}@example.com", "username": who, "name": who.capitalize()},
    )
    assert resp.status_code == 201, resp.text
    return client


def _code(client: TestClient) -> str:
    resp = client.get("/me/friend-code")
    assert resp.status_code == 200, resp.text
    return resp.json()["code"]


# --- Freundes-Code ------------------------------------------------------------


def test_code_ist_stabil_und_lazy(app):
    nils = _register(app, "nils")
    first = _code(nils)
    assert first.startswith("SQ-")
    # Wiederholter Abruf gibt DENSELBEN Code (einmal erzeugt, dann fest).
    assert _code(nils) == first


def test_rotate_gibt_neuen_code_und_alter_greift_nicht_mehr(app):
    nils = _register(app, "nils")
    kai = _register(app, "kai")
    alt = _code(nils)
    neu = nils.post("/me/friend-code/rotate").json()["code"]
    assert neu != alt
    # Der alte Code löst niemanden mehr auf → 404.
    assert kai.post("/me/friends/requests", json={"code": alt}).status_code == 404
    # Der neue funktioniert.
    assert kai.post("/me/friends/requests", json={"code": neu}).status_code == 200


def test_code_braucht_anmeldung(app):
    anon = TestClient(app)
    assert anon.get("/me/friend-code").status_code == 401


# --- Anfrage → Bestätigung ----------------------------------------------------


def test_anfrage_und_bestaetigung_macht_beidseitig_freunde(app):
    nils = _register(app, "nils")
    kai = _register(app, "kai")
    kai_code = _code(kai)

    sent = nils.post("/me/friends/requests", json={"code": kai_code})
    assert sent.status_code == 200
    assert sent.json() == {"status": "requested", "name": "Kai"}

    # Nils hat eine ausgehende, Kai eine eingehende Anfrage — noch keine Freunde.
    assert nils.get("/me/friends").json()["outgoing"][0]["name"] == "Kai"
    incoming = kai.get("/me/friends").json()["incoming"]
    assert len(incoming) == 1 and incoming[0]["name"] == "Nils"
    assert nils.get("/me/friends").json()["friends"] == []

    fid = incoming[0]["friendship_id"]
    after = kai.post(f"/me/friends/requests/{fid}/accept")
    assert after.status_code == 200
    # Jetzt sind beide befreundet und die Anfragen sind weg.
    assert [f["name"] for f in after.json()["friends"]] == ["Nils"]
    assert after.json()["incoming"] == []
    nils_view = nils.get("/me/friends").json()
    assert [f["name"] for f in nils_view["friends"]] == ["Kai"]
    assert nils_view["outgoing"] == []


def test_gegenanfrage_wird_sofort_bestaetigt(app):
    nils = _register(app, "nils")
    kai = _register(app, "kai")
    # Nils fragt Kai; Kai fragt (ohne zu bestätigen) mit Nils' Code zurück.
    nils.post("/me/friends/requests", json={"code": _code(kai)})
    back = kai.post("/me/friends/requests", json={"code": _code(nils)})
    assert back.status_code == 200
    assert back.json()["status"] == "accepted"
    # Keine zweite Zeile — beide sind einfach befreundet.
    assert [f["name"] for f in nils.get("/me/friends").json()["friends"]] == ["Kai"]
    assert kai.get("/me/friends").json()["outgoing"] == []


# --- Freundliche Fehler -------------------------------------------------------


def test_eigener_code_wird_abgelehnt(app):
    nils = _register(app, "nils")
    resp = nils.post("/me/friends/requests", json={"code": _code(nils)})
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "friend_self"


def test_ungueltiger_und_unbekannter_code(app):
    nils = _register(app, "nils")
    assert nils.post("/me/friends/requests", json={"code": "quatsch"}).status_code == 422
    # Wohlgeformt, aber niemand trägt ihn → 404.
    assert nils.post("/me/friends/requests", json={"code": "SQ-AAAA-BBBB"}).status_code == 404


def test_doppelte_anfrage_und_schon_befreundet(app):
    nils = _register(app, "nils")
    kai = _register(app, "kai")
    kai_code = _code(kai)
    assert nils.post("/me/friends/requests", json={"code": kai_code}).status_code == 200
    # Zweite gleiche Anfrage, solange offen → 409 friend_request_exists.
    dup = nils.post("/me/friends/requests", json={"code": kai_code})
    assert dup.status_code == 409 and dup.json()["detail"]["code"] == "friend_request_exists"
    # Nach Bestätigung: erneute Anfrage → 409 already_friends.
    fid = kai.get("/me/friends").json()["incoming"][0]["friendship_id"]
    kai.post(f"/me/friends/requests/{fid}/accept")
    again = nils.post("/me/friends/requests", json={"code": kai_code})
    assert again.status_code == 409 and again.json()["detail"]["code"] == "already_friends"


# --- Entfernen: ablehnen / zurückziehen / entfreunden -------------------------


def test_eingehende_anfrage_ablehnen(app):
    nils = _register(app, "nils")
    kai = _register(app, "kai")
    nils.post("/me/friends/requests", json={"code": _code(kai)})
    fid = kai.get("/me/friends").json()["incoming"][0]["friendship_id"]
    resp = kai.delete(f"/me/friends/{fid}")
    assert resp.status_code == 200 and resp.json()["incoming"] == []
    # Auch bei Nils ist die ausgehende Anfrage weg.
    assert nils.get("/me/friends").json()["outgoing"] == []


def test_freundschaft_beenden(app):
    nils = _register(app, "nils")
    kai = _register(app, "kai")
    nils.post("/me/friends/requests", json={"code": _code(kai)})
    fid = kai.get("/me/friends").json()["incoming"][0]["friendship_id"]
    kai.post(f"/me/friends/requests/{fid}/accept")
    # Nils entfernt Kai — bei beiden ist die Freundschaft danach weg.
    remove = nils.delete(f"/me/friends/{fid}")
    assert remove.status_code == 200 and remove.json()["friends"] == []
    assert kai.get("/me/friends").json()["friends"] == []


def test_fremde_beziehung_kann_man_nicht_entfernen(app):
    nils = _register(app, "nils")
    kai = _register(app, "kai")
    mara = _register(app, "mara")
    nils.post("/me/friends/requests", json={"code": _code(kai)})
    fid = kai.get("/me/friends").json()["incoming"][0]["friendship_id"]
    # Mara ist nicht beteiligt → 404 (verrät nicht, dass die Anfrage existiert).
    assert mara.delete(f"/me/friends/{fid}").status_code == 404
    assert mara.post(f"/me/friends/requests/{fid}/accept").status_code == 404


def test_nur_empfaenger_kann_bestaetigen(app):
    nils = _register(app, "nils")
    kai = _register(app, "kai")
    nils.post("/me/friends/requests", json={"code": _code(kai)})
    fid = kai.get("/me/friends").json()["incoming"][0]["friendship_id"]
    # Nils (der Absender) darf seine eigene Anfrage nicht bestätigen.
    assert nils.post(f"/me/friends/requests/{fid}/accept").status_code == 404


def test_konto_loeschen_raeumt_freundschaften_ab(app):
    nils = _register(app, "nils")
    kai = _register(app, "kai")
    nils.post("/me/friends/requests", json={"code": _code(kai)})
    fid = kai.get("/me/friends").json()["incoming"][0]["friendship_id"]
    kai.post(f"/me/friends/requests/{fid}/accept")
    # Nils löscht sein Konto → Kais Freundesliste ist danach leer.
    assert nils.delete("/auth/me").status_code == 204
    assert kai.get("/me/friends").json()["friends"] == []


# --- Schritt 2: Statistik-Sichtbarkeit + Freund-Statistiken -------------------


def _befreundet(a: TestClient, b: TestClient) -> None:
    """Macht a und b zu bestätigten Freunden (a fragt, b bestätigt)."""
    a.post("/me/friends/requests", json={"code": _code(b)})
    fid = b.get("/me/friends").json()["incoming"][0]["friendship_id"]
    b.post(f"/me/friends/requests/{fid}/accept")


def test_default_sichtbarkeit_endpoint(app):
    nils = _register(app, "nils")
    v = nils.get("/me/stats-visibility").json()["visibility"]
    assert v == {
        "profile": True,
        "activity": True,
        "exploration": True,
        "badges": True,
        "capacity": False,
    }


def test_sichtbarkeit_teil_update_und_persistenz(app):
    nils = _register(app, "nils")
    resp = nils.put("/me/stats-visibility", json={"visibility": {"capacity": True, "profile": False}})
    v = resp.json()["visibility"]
    assert v["capacity"] is True and v["profile"] is False
    # Unberührte Kategorien bleiben auf Default.
    assert v["activity"] is True
    # Persistent über einen frischen Abruf.
    assert nils.get("/me/stats-visibility").json()["visibility"] == v
    # Unbekannte Schlüssel werden verworfen.
    v2 = nils.put("/me/stats-visibility", json={"visibility": {"hack": True}}).json()["visibility"]
    assert "hack" not in v2


def test_freund_sieht_nur_freigegebene_kategorien(app):
    nils = _register(app, "nils")
    kai = _register(app, "kai")
    _befreundet(nils, kai)

    # Kais Default: Spiel-Ich an, Watt (capacity) aus.
    kai_id = nils.get("/me/friends").json()["friends"][0]["id"]
    stats = nils.get(f"/me/friends/{kai_id}/stats").json()
    assert stats["name"] == "Kai"
    assert stats["profile"] is not None
    assert stats["activity"] is not None
    assert stats["exploration"] is not None
    assert stats["badges"] is not None
    assert stats["capacity"] is None  # nicht freigegeben

    # Kai gibt Watt frei, verbirgt aber sein Profil.
    kai.put("/me/stats-visibility", json={"visibility": {"capacity": True, "profile": False}})
    stats2 = nils.get(f"/me/friends/{kai_id}/stats").json()
    assert stats2["capacity"] is not None
    assert stats2["profile"] is None
    # Aktivität hat die erwartete Form.
    assert set(stats2["activity"]) == {
        "week_distance_km",
        "week_ascent_m",
        "week_ride_count",
        "streak_days",
    }


def test_statistik_nur_fuer_bestaetigte_freunde(app):
    nils = _register(app, "nils")
    kai = _register(app, "kai")
    kai_uid = kai.get("/auth/me").json()["id"]
    # Kein Freund → 404.
    assert nils.get(f"/me/friends/{kai_uid}/stats").status_code == 404
    # Offene Anfrage (noch nicht bestätigt) → weiterhin 404.
    nils.post("/me/friends/requests", json={"code": _code(kai)})
    assert nils.get(f"/me/friends/{kai_uid}/stats").status_code == 404
    # Unbekannte Nutzer-ID → 404.
    assert nils.get("/me/friends/999999/stats").status_code == 404
