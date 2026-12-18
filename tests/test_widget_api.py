"""Tests für den Home-Bildschirm-Widget-Feed (17.12.2026).

Der Feed ist öffentlich, aber NUR nach Opt-in, und er zeigt nur Level, Quests und
das Porträt. Ausgeschaltet oder unbekannt antworten beide Wege gleich (404), damit
der Feed nicht verrät, welche Nutzernamen es gibt.
"""

import struct
import zlib

import pytest
from fastapi.testclient import TestClient

from conftest import mark_verified
from saddlequest.api import create_app, services
from saddlequest.db.migrate import upgrade_head

_BASE = {
    "password": "geheim-passwort",
    "rider_weight_kg": 70.0,
    "bike_weight_kg": 10.0,
    "bike_type": "road",
    "sex": "male",
    "birth_year": 1990,
}


def _png(width: int = 128, height: int = 128) -> bytes:
    """Ein kleines, gültiges PNG (graue Fläche)."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    raw = b"".join(b"\x00" + b"\x80" * width for _ in range(height))
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


@pytest.fixture()
def app(tmp_path):
    services.clear_widget_cache()
    database_url = f"sqlite:///{tmp_path / 'test.db'}"
    upgrade_head(database_url)
    return create_app(database_url=database_url, osm_cache_dir=tmp_path / "cache")


def _register(app, who: str) -> TestClient:
    client = TestClient(app)
    resp = client.post(
        "/auth/register",
        json={**_BASE, "email": f"{who}@example.com", "username": who.capitalize()},
    )
    assert resp.status_code == 201, resp.text
    mark_verified(app, resp.json()["id"])
    return client


def test_widget_ist_standardmaessig_aus(app):
    nils = _register(app, "nils")
    settings = nils.get("/me/widget").json()
    assert settings == {"enabled": False, "username": "Nils", "has_portrait": False}
    anon = TestClient(app)
    assert anon.get("/widget/Nils").status_code == 404


def test_aus_und_unbekannt_antworten_gleich(app):
    _register(app, "nils")
    anon = TestClient(app)
    aus = anon.get("/widget/nils")
    unbekannt = anon.get("/widget/gibtsnicht")
    assert aus.status_code == unbekannt.status_code == 404
    assert aus.json() == unbekannt.json()


def test_eingeschaltet_liefert_level_und_quests(app):
    nils = _register(app, "nils")
    assert nils.put("/me/widget", json={"enabled": True}).json()["enabled"] is True
    anon = TestClient(app)
    # Groß-/Kleinschreibung egal (Nutzernamen sind case-insensitiv eindeutig).
    resp = anon.get("/widget/NILS")
    assert resp.status_code == 200, resp.text
    feed = resp.json()
    assert feed["username"] == "Nils"
    assert feed["level"] >= 1
    assert feed["portrait_version"] is None
    assert feed["quests"][0]["kind"] == "daily"
    assert feed["quests"][0]["title"]
    # Nur das Nötige: keine Orte, Watt oder Gesundheitswerte im Feed.
    text = resp.text.lower()
    for verboten in ("ftp", "mana", "weight", "lat", "lon", "email", "hr"):
        assert f'"{verboten}' not in text
    assert resp.headers["cache-control"] == "no-store"


def test_feed_schreibt_keine_tagesquest_fest(app):
    """Der öffentliche Feed ist rein lesend: kein Einfrieren, kein Gold."""
    nils = _register(app, "nils")
    nils.put("/me/widget", json={"enabled": True})
    TestClient(app).get("/widget/nils")
    from sqlalchemy import func, select

    from saddlequest.db.models import DailyQuest

    with app.state.session_factory() as session:
        assert session.scalar(select(func.count()).select_from(DailyQuest)) == 0


def test_portraet_hochladen_und_ausliefern(app):
    nils = _register(app, "nils")
    png = _png()
    nils.put("/me/widget", json={"enabled": True})
    resp = nils.put("/me/widget/portrait", content=png, headers={"content-type": "image/png"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["has_portrait"] is True

    anon = TestClient(app)
    img = anon.get("/widget/nils/portrait.png")
    assert img.status_code == 200
    assert img.content == png
    assert img.headers["content-type"] == "image/png"
    assert img.headers["x-content-type-options"] == "nosniff"
    assert anon.get("/widget/nils").json()["portrait_version"] is not None


def test_ausschalten_sperrt_feed_porträt_bleibt_fuer_die_app(app):
    nils = _register(app, "nils")
    nils.put("/me/widget", json={"enabled": True})
    nils.put("/me/widget/portrait", content=_png())
    nils.put("/me/widget", json={"enabled": False})
    anon = TestClient(app)
    assert anon.get("/widget/nils").status_code == 404
    assert anon.get("/widget/nils/portrait.png").status_code == 404
    # Die App-Widgets holen es weiter mit Login.
    assert nils.get("/me/widget/portrait.png").status_code == 200
    assert nils.get("/me/widget").json()["has_portrait"] is True


def test_portraet_ohne_feed_nur_mit_login(app):
    """Jedes Konto hat sein Porträt für die App-Widgets, auch ohne öffentlichen Feed."""
    nils = _register(app, "nils")
    kai = _register(app, "kai")
    png = _png()
    assert nils.get("/me/widget/portrait.png").status_code == 404
    assert nils.put("/me/widget/portrait", content=png).status_code == 200
    own = nils.get("/me/widget/portrait.png")
    assert own.status_code == 200 and own.content == png
    assert own.headers["cache-control"].startswith("private")
    # Andere sehen es weder angemeldet (eigener Endpunkt = eigenes Bild) noch öffentlich.
    assert kai.get("/me/widget/portrait.png").status_code == 404
    assert TestClient(app).get("/widget/nils/portrait.png").status_code == 404
    assert TestClient(app).get("/me/widget/portrait.png").status_code == 401


@pytest.mark.parametrize(
    "data",
    [
        b"kein bild",
        b"GIF89a" + b"\x00" * 100,
        _png(16, 16),  # zu klein
        _png(2048, 64),  # zu breit
    ],
)
def test_ungueltige_portraets_werden_abgelehnt(app, data):
    nils = _register(app, "nils")
    assert nils.put("/me/widget/portrait", content=data).status_code == 422


def test_zu_grosses_portraet(app):
    nils = _register(app, "nils")
    nils.put("/me/widget", json={"enabled": True})
    big = _png() + b"\x00" * (services.PORTRAIT_MAX_BYTES + 1)
    assert nils.put("/me/widget/portrait", content=big).status_code == 413


def test_einstellung_braucht_anmeldung(app):
    anon = TestClient(app)
    assert anon.get("/me/widget").status_code == 401
    assert anon.put("/me/widget", json={"enabled": True}).status_code == 401
    assert anon.put("/me/widget/portrait", content=_png()).status_code == 401
    assert anon.get("/me/widget/portrait.png").status_code == 401


def test_konto_loeschen_entfernt_portraet(app):
    nils = _register(app, "nils")
    nils.put("/me/widget", json={"enabled": True})
    nils.put("/me/widget/portrait", content=_png())
    resp = nils.request("DELETE", "/auth/me", json={"password": _BASE["password"]})
    assert resp.status_code == 204, resp.text
    from sqlalchemy import func, select

    from saddlequest.db.models import WidgetPortrait

    with app.state.session_factory() as session:
        assert session.scalar(select(func.count()).select_from(WidgetPortrait)) == 0
