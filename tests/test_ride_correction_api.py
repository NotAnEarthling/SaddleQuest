"""Fahrten nachträglich korrigieren: Höhe neu berechnen + Fahrt löschen (API)."""

from datetime import datetime, timedelta, timezone

import pytest
from test_api import (  # noqa: F401  (Fixtures werden über den Namen gefunden)
    _hermetic_network,
    _pass_onboarding,
    _hr_gpx_bytes,
    _long_gpx_bytes,
    _power_gpx_bytes,
    _register,
    _upload,
    app,
    client,
)

from saddlequest.db.models import Poi, PoiDiscovery, RideTrack


def _jumpy_gpx_bytes(duration_s: int = 1500, start: datetime | None = None) -> bytes:
    """Flache 1-Hz-Fahrt (~20 km/h), aber die GPS-Höhe springt alle 20 s für
    4 s um 20 m nach oben, dazu ±2 m Zittern — Phantom-Höhenmeter wie bei der
    Fahrt vom 19.12.2026."""
    t0 = start or datetime(2026, 7, 1, 10, 0, 0, tzinfo=timezone.utc)
    trkpts = []
    for i in range(duration_s + 1):
        lat = 52.0 + i * 0.00005
        ele = (50.0 if i % 20 < 4 else 30.0) + (2.0 if i % 3 == 0 else -1.0)
        stamp = (t0 + timedelta(seconds=i)).strftime("%Y-%m-%dT%H:%M:%SZ")
        trkpts.append(
            f'<trkpt lat="{lat:.6f}" lon="13.0"><ele>{ele:.1f}</ele><time>{stamp}</time></trkpt>'
        )
    gpx = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<gpx version="1.1" creator="test" xmlns="http://www.topografix.com/GPX/1/1">'
        f"<trk><name>Sprunghaft</name><trkseg>{''.join(trkpts)}</trkseg></trk></gpx>"
    )
    return gpx.encode("utf-8")


def test_hoehe_neu_berechnen_glaettet_und_senkt_effort(client):
    user = _register(client)
    _pass_onboarding(client, user["id"])  # FTP steht aus sauberen Fahrten
    vorher = _upload(client, user["id"], "sprung.gpx", _jumpy_gpx_bytes())
    assert vorher.status_code == 201, vorher.text
    vorher = vorher.json()
    assert vorher["score_source"] == "gps"
    assert vorher["ascent_m"] > 1000  # Phantom-Höhenmeter
    assert vorher["effort_score"] is not None

    r = client.post(f"/me/rides/{vorher['id']}/elevation/recompute")
    assert r.status_code == 200, r.text
    nachher = r.json()
    assert nachher["ascent_m"] < 10
    # Die Phantom-Kletterarbeit ist raus: weniger Watt. (Den Effort selbst
    # vergleicht der Test nicht — hier setzt diese Fahrt zugleich die FTP.)
    assert nachher["normalized_power_w"] < vorher["normalized_power_w"]
    assert nachher["best_20min_w"] < vorher["best_20min_w"]
    assert nachher["effort_score"] is not None

    track = client.get(f"/me/rides/{vorher['id']}/track").json()
    assert max(track["ele"]) - min(track["ele"]) < 10
    assert len(track["power"]) == track["point_count"]

    # Wiederholbar: geht von der Rohhöhe aus, nicht vom schon geglätteten Profil.
    nochmal = client.post(f"/me/rides/{vorher['id']}/elevation/recompute").json()
    assert nochmal["ascent_m"] == nachher["ascent_m"]
    assert nochmal["effort_score"] == nachher["effort_score"]


def test_saubere_fahrt_bleibt_beim_neu_berechnen_fast_gleich(client):
    """Die Neuberechnung läuft auf der verdichteten Serie statt der Rohdatei —
    bei einer Fahrt ohne Höhenfehler darf das den Effort kaum bewegen."""
    user = _register(client)
    _pass_onboarding(client, user["id"])
    vorher = _upload(
        client, user["id"], "sauber.gpx", _long_gpx_bytes(climb_m_per_step=0.2)
    ).json()
    nachher = client.post(f"/me/rides/{vorher['id']}/elevation/recompute").json()
    assert nachher["effort_score"] == pytest.approx(vorher["effort_score"], rel=0.1)
    assert nachher["ascent_m"] == pytest.approx(vorher["ascent_m"], rel=0.1)


def test_hoehe_neu_berechnen_laesst_powermeter_score_stehen(client, app):
    user = _register(client)
    ride = _upload(client, user["id"], "pm.gpx", _power_gpx_bytes()).json()
    assert ride["score_source"] == "power"
    r = client.post(f"/me/rides/{ride['id']}/elevation/recompute")
    assert r.status_code == 200, r.text
    assert r.json()["effort_score"] == ride["effort_score"]
    assert r.json()["best_20min_w"] == ride["best_20min_w"]
    with app.state.session_factory() as session:
        data = session.get(RideTrack, ride["id"]).data
        assert data["ele_raw"] and data["ele_corrected"] is True


def test_hoehe_neu_berechnen_fremde_fahrt_404(app, client):
    from fastapi.testclient import TestClient

    owner = _register(client)
    ride = _upload(client, owner["id"], "a.gpx", _long_gpx_bytes()).json()
    with TestClient(app) as other:
        _register(other)
        assert other.post(f"/me/rides/{ride['id']}/elevation/recompute").status_code == 404
        assert other.delete(f"/me/rides/{ride['id']}").status_code == 404
    assert client.get("/me/rides").json()[0]["id"] == ride["id"]


def test_hoehe_neu_berechnen_ohne_hoehendaten_422(client, app):
    user = _register(client)
    ride = _upload(client, user["id"], "hr.gpx", _hr_gpx_bytes()).json()
    with app.state.session_factory() as session:
        row = session.get(RideTrack, ride["id"])
        data = dict(row.data)
        data.pop("ele", None)
        row.data = data
        session.commit()
    r = client.post(f"/me/rides/{ride['id']}/elevation/recompute")
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "no_elevation"


def test_fahrt_loeschen(client, app):
    user = _register(client)
    ride = _upload(client, user["id"], "a.gpx", _long_gpx_bytes()).json()
    with app.state.session_factory() as session:
        poi = Poi(source="osm", category="viewpoint", latitude_deg=52.0, longitude_deg=13.0)
        session.add(poi)
        session.flush()
        session.add(
            PoiDiscovery(
                user_id=user["id"],
                poi_id=poi.id,
                ride_id=ride["id"],
                method="ride_track",
                discovered_at=datetime(2026, 7, 1, 10, 30),
            )
        )
        session.commit()
    r = client.delete(f"/me/rides/{ride['id']}")
    assert r.status_code == 204
    assert client.get("/me/rides").json() == []
    assert client.get(f"/me/rides/{ride['id']}/track").status_code == 404
    with app.state.session_factory() as session:
        assert session.get(RideTrack, ride["id"]) is None
        fund = session.query(PoiDiscovery).one()  # der Fund bleibt, nur ohne Fahrt
        assert fund.ride_id is None
    # Dieselbe Datei darf danach wieder hochgeladen werden (Dubletten-Schutz
    # hängt an den Fahrten selbst).
    assert _upload(client, user["id"], "a.gpx", _long_gpx_bytes()).status_code == 201
    assert client.delete("/me/rides/999999").status_code == 404
