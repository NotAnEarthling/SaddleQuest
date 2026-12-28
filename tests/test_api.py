"""End-zu-End-Tests der API: Nutzer -> Upload -> Kennzahlen -> Status.

Läuft komplett offline: SQLite-Datei pro Test, Uploads mit use_osm=false
(der OSM-Abgleich hat eigene Tests; hier zählt die Verdrahtung der Schicht).
"""

import itertools
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from saddlequest.api import create_app, routes, services
from saddlequest.api.routes.rides import MAX_UPLOAD_BYTES
from saddlequest.api.security import hash_token
from conftest import raw_token
from saddlequest.core.constants import ONBOARDING_RIDES, Surface
from saddlequest.core.pois import PoiCandidate
from saddlequest.core.surfaces import SurfaceWay
from saddlequest.db.migrate import upgrade_head

SAMPLE_GPX = Path(__file__).parent / "data" / "sample.gpx"

NILS = {
    "name": "Nils",
    "rider_weight_kg": 66.4,
    "bike_weight_kg": 14.2,
    "bike_type": "road",
    "sex": "male",
    "birth_year": 1995,
}


@pytest.fixture()
def app(tmp_path):
    # Das Schema kommt aus den Migrationen, nicht mehr aus create_all: derselbe
    # Weg wie produktiv auf dem Pi (Compose-Service `migrate`). Damit faehrt
    # jeder Testlauf die Migrationen einmal echt durch. Die App wird separat vom
    # Client bereitgestellt, damit Mehr-Nutzer-Tests einen ZWEITEN TestClient
    # (eigener Cookie-Jar = eigene Sitzung) gegen dieselbe DB aufmachen koennen.
    database_url = f"sqlite:///{tmp_path / 'test.db'}"
    upgrade_head(database_url)
    return create_app(
        database_url=database_url,
        osm_cache_dir=tmp_path / "cache",
        photos_dir=tmp_path / "photos",
    )


@pytest.fixture()
def client(app):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def _hermetic_network(monkeypatch):
    """Kein Test greift UNGEWOLLT aufs echte Netz (OSM-Relief/-Ways, Wetter).

    Sonst hängen Ergebnisse an externen Diensten — in CI etwa als SSL-Timeout,
    der z. B. den Gelände-Boss-Test kippte (echtes Berlin-Relief ist flach,
    statt aus den hügeligen Fahrten abzuleiten). Standard darum: offline. Gelände
    kommt dann aus der Fahrten-Historie, es weht kein Wind, kein Schotter-Abgleich.
    Tests, die den Standort-/OSM-Pfad prüfen, überschreiben das gezielt (ihr
    eigener monkeypatch greift NACH diesem und schlägt ihn)."""

    def _kein_netz(*args, **kwargs):
        raise OSError("Test: kein Netz (hermetisch)")

    monkeypatch.setattr(services.extern, "fetch_relief", _kein_netz)
    monkeypatch.setattr(services.extern, "fetch_ways", _kein_netz)
    monkeypatch.setattr(services.extern, "fetch_forecast", lambda *a, **k: [])
    monkeypatch.setattr(services.extern, "intervals_check_key", _kein_netz)
    monkeypatch.setattr(services.extern, "intervals_push_workout", _kein_netz)
    # Mail-Versand (Registrierung/Verifizierung/Passwort-Reset, §17): ohne
    # RESEND_API_KEY würde send_mail ohnehin sofort mit MailError abbrechen
    # (abgefangen, nur geloggt) — dieser Patch macht das explizit und lässt
    # einzelne Tests gezielt mitschneiden, was "verschickt" worden wäre.
    monkeypatch.setattr(routes.mails, "send_mail", lambda *a, **k: "test-message-id")


#: Fortlaufende Nummer -> eindeutige E-Mail/Nutzername je Registrierung. Nur die
#: Kennungen muessen eindeutig sein; die id vergibt die (pro Test frische) DB.
_user_seq = itertools.count(1)


def _mark_verified(client, user_id: int) -> None:
    """Testkonto sofort als bestätigt markieren (§17 Pflicht-Verifizierung) —
    per Direktzugriff auf die DB, OHNE den echten Token zu verbrauchen. Tests,
    die genau den Token-Flow prüfen wollen, rufen `_register(…, verify=False)`
    und lösen den echten Token selbst ein (s. _letzter_verify_token)."""
    from saddlequest.db.models import User as UserRow

    with client.app.state.session_factory() as session:
        row = session.get(UserRow, user_id)
        row.email_verified_at = datetime.now(timezone.utc).replace(tzinfo=None)
        session.commit()


def _register(client, *, verify: bool = True, **overrides) -> dict:
    """Legt ein Konto an UND meldet den Client an (Cookie im Jar).

    Ersetzt das alte credential-lose POST /users: seit dem Ownership-Enforcement
    (b) gibt es Nutzer nur noch mit Login, und die /users/{id}-Routen verlangen
    die passende Sitzung. Der TestClient traegt das gesetzte Session-Cookie
    automatisch bei allen folgenden Requests mit.

    `verify=True` (Default): markiert das frische Konto sofort als bestätigt,
    damit die ganz überwiegende Mehrheit der Tests (die mit geschützten Routen
    arbeiten, nicht mit der Verifizierung selbst) vom Pflicht-Gate (§17,
    api/routes/common.get_current_user) unberührt bleibt. `verify=False` für Tests, die
    genau den unbestätigten Zustand oder den echten Token-Flow prüfen wollen."""
    n = next(_user_seq)
    payload = {
        **NILS,
        "email": f"nils{n}@example.com",
        "username": f"nils{n}",
        "password": "geheim-passwort",
        **overrides,
    }
    response = client.post("/auth/register", json=payload)
    assert response.status_code == 201, response.text
    user = response.json()
    if verify:
        _mark_verified(client, user["id"])
        user = client.get("/auth/me").json()
    return user


def _create_user(client, *, verify: bool = True) -> dict:
    return _register(client, verify=verify)


def _long_gpx_bytes(
    duration_s: int = 1500,
    step_s: int = 10,
    start: datetime | None = None,
    climb_m_per_step: float = 0.0,
    sport: str | None = None,
) -> bytes:
    """Synthetische Fahrt: konstant ~5,57 m/s (20 km/h) nach Norden, flach.

    `start` erlaubt eine Fahrt in definiertem Abstand zu heute — noetig fuer
    alles, was mit dem PMC-Zerfall zu tun hat (der misst gegen date.today()).
    `climb_m_per_step` macht die Fahrt huegelig (stetig steigende Hoehe) —
    fuer die Revier-Ableitung (§9 Gelaende-Boss); 0.0 = flach wie bisher.
    `sport` setzt den GPX-<type>-Tag (Komoot-Stil, z. B. "e_racebike").
    """
    t0 = start or datetime(2026, 7, 1, 10, 0, 0, tzinfo=timezone.utc)
    trkpts = []
    for i in range(duration_s // step_s + 1):
        lat = 52.0 + i * 0.0005
        ele = 30.0 + i * climb_m_per_step
        stamp = (t0 + timedelta(seconds=i * step_s)).strftime("%Y-%m-%dT%H:%M:%SZ")
        trkpts.append(
            f'<trkpt lat="{lat:.6f}" lon="13.0"><ele>{ele:.1f}</ele><time>{stamp}</time></trkpt>'
        )
    type_tag = f"<type>{sport}</type>" if sport else ""
    gpx = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<gpx version="1.1" creator="test" xmlns="http://www.topografix.com/GPX/1/1">'
        f"<trk><name>Synthetik</name>{type_tag}<trkseg>{''.join(trkpts)}</trkseg></trk></gpx>"
    )
    return gpx.encode("utf-8")


def _power_gpx_bytes(
    duration_s: int = 1500,
    step_s: int = 10,
    watts: float = 200.0,
    start: datetime | None = None,
) -> bytes:
    """Synthetische Fahrt MIT Powermeter: konstante Watt in den GPX-Extensions."""
    t0 = start or datetime(2026, 7, 1, 10, 0, 0, tzinfo=timezone.utc)
    trkpts = []
    for i in range(duration_s // step_s + 1):
        lat = 52.0 + i * 0.0005
        stamp = (t0 + timedelta(seconds=i * step_s)).strftime("%Y-%m-%dT%H:%M:%SZ")
        trkpts.append(
            f'<trkpt lat="{lat:.6f}" lon="13.0"><ele>30.0</ele><time>{stamp}</time>'
            f"<extensions><power>{watts:.0f}</power></extensions></trkpt>"
        )
    gpx = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<gpx version="1.1" creator="test" xmlns="http://www.topografix.com/GPX/1/1">'
        f"<trk><name>Powermeter</name><trkseg>{''.join(trkpts)}</trkseg></trk></gpx>"
    )
    return gpx.encode("utf-8")


def _hr_gpx_bytes(
    duration_s: int = 1500,
    step_s: int = 10,
    bpm: int = 150,
    start: datetime | None = None,
) -> bytes:
    """Synthetische Fahrt MIT Herzfrequenz (Brustgurt), aber OHNE Powermeter."""
    t0 = start or datetime(2026, 7, 1, 10, 0, 0, tzinfo=timezone.utc)
    trkpts = []
    for i in range(duration_s // step_s + 1):
        lat = 52.0 + i * 0.0005
        stamp = (t0 + timedelta(seconds=i * step_s)).strftime("%Y-%m-%dT%H:%M:%SZ")
        trkpts.append(
            f'<trkpt lat="{lat:.6f}" lon="13.0"><ele>30.0</ele><time>{stamp}</time>'
            f"<extensions><hr>{bpm}</hr></extensions></trkpt>"
        )
    gpx = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<gpx version="1.1" creator="test" xmlns="http://www.topografix.com/GPX/1/1">'
        f"<trk><name>Brustgurt</name><trkseg>{''.join(trkpts)}</trkseg></trk></gpx>"
    )
    return gpx.encode("utf-8")


def _upload(client, user_id: int, filename: str, data: bytes, bike_id: int | None = None):
    params: dict = {"use_osm": "false"}
    if bike_id is not None:
        params["bike_id"] = bike_id
    return client.post(
        "/me/rides",
        params=params,
        files={"file": (filename, data, "application/octet-stream")},
    )


#: Startpunkt der Pruefungs-Fahrten — weit genug vor „heute", dass sie die
#: Frische-Aussagen der Tests nicht stoeren, aber ohne Bezug zu date.today().
PRUEFUNG_START = datetime(2026, 6, 1, 10, 0, 0, tzinfo=timezone.utc)


def _pass_onboarding(client, user_id: int, count: int = ONBOARDING_RIDES) -> list[dict]:
    """Die Aufnahmepruefung bestehen (§7: die ersten 3 Fahrten).

    Vorbedingung fuer ALLES, was eine Form-Stufe braucht — Einstufung,
    Wochen-Quest, Trainings-Quests, Terra incognita. Vorher gibt es nur die
    Aufnahmepruefung selbst. Jede Fahrt an einem eigenen Tag, sonst greift der
    Dubletten-Schutz (§15.1).
    """
    rides = []
    for i in range(count):
        response = _upload(
            client,
            user_id,
            f"pruefung{i}.gpx",
            _long_gpx_bytes(start=PRUEFUNG_START + timedelta(days=i)),
        )
        assert response.status_code == 201
        rides.append(response.json())
    return rides


# --- Nutzer ---------------------------------------------------------------------


def test_version_endpoint_ist_oeffentlich(client, monkeypatch):
    """/version braucht keine Anmeldung und liefert die Build-Metadaten (§21)."""
    monkeypatch.setenv("SADDLEQUEST_GIT_COMMIT", "abc1234def5678")
    monkeypatch.setenv("SADDLEQUEST_BUILD_TIME", "2026-08-06T13:00:00Z")
    resp = client.get("/version")
    assert resp.status_code == 200
    body = resp.json()
    assert body["commit"] == "abc1234def5678"
    assert body["commit_short"] == "abc1234"
    assert body["build_time"] == "2026-08-06T13:00:00Z"
    assert body["version"]  # aus pyproject, nicht leer


def test_version_ohne_build_env_ist_ehrlich_unknown(client, monkeypatch):
    """Ohne Build-Env fällt build_time auf „unknown" — nie etwas Erfundenes (§3)."""
    monkeypatch.delenv("SADDLEQUEST_GIT_COMMIT", raising=False)
    monkeypatch.delenv("SADDLEQUEST_BUILD_TIME", raising=False)
    body = client.get("/version").json()
    assert body["build_time"] == "unknown"


def test_nutzer_anlegen_und_lesen(client):
    user = _create_user(client)
    assert user["id"] == 1
    fetched = client.get("/auth/me").json()  # Identitaet aus der Session
    # Anzeigename = Nutzername (serverseitig erzwungen, Schutz vor Nachahmung).
    assert fetched["name"] == fetched["username"]
    # Der Stall (§13): die Registrierung stellt das erste Rad als Standard hinein.
    assert len(fetched["bikes"]) == 1
    bike = fetched["bikes"][0]
    assert bike["bike_type"] == "road"
    assert bike["is_default"] is True
    assert bike["is_ebike"] is False


def test_ohne_anmeldung_kein_zugriff_401(client):
    # Ownership (c/§15): ohne Sitzung ist jede /me-Route dicht. Mit /me gibt es
    # gar keine fremde id mehr, die man adressieren koennte — staerker als 403.
    assert client.get("/me/status").status_code == 401
    assert client.get("/me/quests/today").status_code == 401
    assert client.get("/me/rides").status_code == 401
    assert _upload(client, 1, "x.gpx", b"<gpx/>").status_code == 401


def test_ungueltiges_profil_422(client):
    payload = {
        **NILS,
        "email": "x@example.com",
        "username": "xuser",
        "password": "geheim-passwort",
        "rider_weight_kg": 0,
    }
    assert client.post("/auth/register", json=payload).status_code == 422


# --- Gewichts-Check-in (§16): sanfte Erinnerung + Gold-Bonus, kein Gate --------


def test_registrierung_setzt_gewichts_zeitstempel(client):
    user = _create_user(client)
    assert user["rider_weight_updated_at"] is not None
    assert user["weight_checkin_due"] is False
    assert user["gold"] == 0


def test_profil_update_ohne_faellige_bestaetigung_kein_bonus(client):
    # Direkt nach der Registrierung ist noch nichts faellig -> kein Bonus.
    user = _create_user(client)
    resp = client.patch(
        "/me/profile",
        json={"rider_weight_kg": 70.0, "sex": "male", "birth_year": 1995},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["gold"] == user["gold"]
    assert body["weight_checkin_due"] is False
    assert body["rider_weight_kg"] == 70.0


def test_profil_update_mit_faelliger_bestaetigung_gibt_bonus(app):
    from saddlequest.core.constants import WEIGHT_CHECKIN_BONUS_GOLD, WEIGHT_CHECKIN_INTERVAL_DAYS
    from saddlequest.db.models import User as UserRow

    with TestClient(app) as client:
        user = _create_user(client)
        # Zeitstempel von Hand ueberfaellig machen (ohne echte Zeit verstreichen
        # zu lassen) -> dieselbe Technik wie bei anderen Zeit-abhaengigen Tests.
        with app.state.session_factory() as session:
            row = session.get(UserRow, user["id"])
            row.rider_weight_updated_at = datetime.now(timezone.utc).replace(
                tzinfo=None
            ) - timedelta(days=WEIGHT_CHECKIN_INTERVAL_DAYS + 1)
            session.commit()

        resp = client.patch(
            "/me/profile",
            json={"rider_weight_kg": 70.0, "sex": "male", "birth_year": 1995},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["gold"] == WEIGHT_CHECKIN_BONUS_GOLD
        assert body["weight_checkin_due"] is False  # eben erst wieder bestaetigt


def test_profil_update_spam_gibt_bonus_nur_einmal(app):
    from saddlequest.core.constants import WEIGHT_CHECKIN_INTERVAL_DAYS
    from saddlequest.db.models import User as UserRow

    with TestClient(app) as client:
        user = _create_user(client)
        with app.state.session_factory() as session:
            row = session.get(UserRow, user["id"])
            row.rider_weight_updated_at = datetime.now(timezone.utc).replace(
                tzinfo=None
            ) - timedelta(days=WEIGHT_CHECKIN_INTERVAL_DAYS + 1)
            session.commit()

        payload = {"rider_weight_kg": 70.0, "sex": "male", "birth_year": 1995}
        first = client.patch("/me/profile", json=payload).json()
        second = client.patch("/me/profile", json=payload).json()
        assert second["gold"] == first["gold"]  # kein zweiter Bonus direkt danach


# --- E-Mail-Verifizierung & Passwort-Reset per Mail (§17) -------------------------


def _letzter_verify_token(app, user_id: int) -> str:
    from saddlequest.db.models import EmailVerificationToken

    with app.state.session_factory() as session:
        row = (
            session.execute(
                select(EmailVerificationToken)
                .where(EmailVerificationToken.user_id == user_id)
                .order_by(EmailVerificationToken.created_at.desc())
            )
            .scalars()
            .first()
        )
        assert row is not None, "kein Verifizierungs-Token angelegt"
        return raw_token(row.token)


def _letzter_reset_token(app, user_id: int) -> str:
    from saddlequest.db.models import PasswordResetToken

    with app.state.session_factory() as session:
        row = (
            session.execute(
                select(PasswordResetToken)
                .where(PasswordResetToken.user_id == user_id)
                .order_by(PasswordResetToken.created_at.desc())
            )
            .scalars()
            .first()
        )
        assert row is not None, "kein Reset-Token angelegt"
        return raw_token(row.token)


def test_registrierung_legt_verifizierungs_token_an_und_versendet(app, monkeypatch):
    versendet = []
    monkeypatch.setattr(
        routes.mails,
        "send_mail",
        lambda **kw: versendet.append(kw) and "msg-id",
    )
    with TestClient(app) as client:
        user = _create_user(client, verify=False)
        assert user["email_verified"] is False
        assert len(versendet) == 1
        assert versendet[0]["to"] == user["email"]
        assert "email-bestaetigen" in versendet[0]["html"]
        _letzter_verify_token(app, user["id"])  # Zeile existiert wirklich


def test_email_verifizieren_mit_gueltigem_token(app):
    with TestClient(app) as client:
        user = _create_user(client, verify=False)
        token = _letzter_verify_token(app, user["id"])
        resp = client.post("/auth/verify-email", json={"token": token})
        assert resp.status_code == 204
        assert client.get("/auth/me").json()["email_verified"] is True


def test_email_verifizieren_token_nur_einmal_nutzbar(app):
    with TestClient(app) as client:
        user = _create_user(client, verify=False)
        token = _letzter_verify_token(app, user["id"])
        assert client.post("/auth/verify-email", json={"token": token}).status_code == 204
        zweiter = client.post("/auth/verify-email", json={"token": token})
        assert zweiter.status_code == 400


def test_email_verifizieren_mit_unbekanntem_token_422_oder_400(client):
    resp = client.post("/auth/verify-email", json={"token": "nicht-existent"})
    assert resp.status_code == 400


def test_email_verifizieren_abgelaufenes_token(app):
    from saddlequest.db.models import EmailVerificationToken

    with TestClient(app) as client:
        user = _create_user(client, verify=False)
        token = _letzter_verify_token(app, user["id"])
        with app.state.session_factory() as session:
            row = session.get(EmailVerificationToken, hash_token(token))
            row.expires_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=1)
            session.commit()
        resp = client.post("/auth/verify-email", json={"token": token})
        assert resp.status_code == 400


def test_email_aendern_setzt_bestaetigung_zurueck_und_versendet_neu(app, monkeypatch):
    versendet = []
    monkeypatch.setattr(
        routes.mails, "send_mail", lambda **kw: versendet.append(kw) and "msg-id"
    )
    with TestClient(app) as client:
        user = _create_user(client)
        token = _letzter_verify_token(app, user["id"])
        client.post("/auth/verify-email", json={"token": token})
        assert client.get("/auth/me").json()["email_verified"] is True

        versendet.clear()
        neu = client.patch("/me/email", json={"email": "neue-adresse@example.com", "current_password": "geheim-passwort"}).json()
        assert neu["email_verified"] is False
        assert len(versendet) == 1  # neue Mail an die NEUE Adresse
        assert versendet[0]["to"] == "neue-adresse@example.com"


def test_email_aendern_auf_dieselbe_adresse_bleibt_bestaetigt(app, monkeypatch):
    versendet = []
    monkeypatch.setattr(
        routes.mails, "send_mail", lambda **kw: versendet.append(kw) and "msg-id"
    )
    with TestClient(app) as client:
        user = _create_user(client)
        token = _letzter_verify_token(app, user["id"])
        client.post("/auth/verify-email", json={"token": token})

        versendet.clear()
        neu = client.patch("/me/email", json={"email": user["email"], "current_password": "geheim-passwort"}).json()
        assert neu["email_verified"] is True  # unveraendert: dieselbe Adresse
        assert len(versendet) == 0  # keine unnoetige Mail


def test_resend_verification_bei_unbestaetigter_adresse(app, monkeypatch):
    versendet = []
    monkeypatch.setattr(
        routes.mails, "send_mail", lambda **kw: versendet.append(kw) and "msg-id"
    )
    with TestClient(app) as client:
        _create_user(client, verify=False)
        versendet.clear()
        resp = client.post("/auth/resend-verification")
        assert resp.status_code == 204
        assert len(versendet) == 1


def test_resend_verification_bei_bestaetigter_adresse_tut_nichts(app, monkeypatch):
    versendet = []
    monkeypatch.setattr(
        routes.mails, "send_mail", lambda **kw: versendet.append(kw) and "msg-id"
    )
    with TestClient(app) as client:
        user = _create_user(client)
        token = _letzter_verify_token(app, user["id"])
        client.post("/auth/verify-email", json={"token": token})

        versendet.clear()
        resp = client.post("/auth/resend-verification")
        assert resp.status_code == 204
        assert len(versendet) == 0


def test_passwort_reset_anfrage_fuer_unbekannte_adresse_bleibt_neutral(client):
    resp = client.post("/auth/password-reset", json={"email": "niemand@example.com"})
    assert resp.status_code == 204


def test_passwort_reset_anfrage_legt_token_an_und_versendet(app, monkeypatch):
    versendet = []
    monkeypatch.setattr(
        routes.mails, "send_mail", lambda **kw: versendet.append(kw) and "msg-id"
    )
    with TestClient(app) as client:
        user = _create_user(client)
        versendet.clear()
        resp = client.post("/auth/password-reset", json={"email": user["email"]})
        assert resp.status_code == 204
        assert len(versendet) == 1
        assert versendet[0]["to"] == user["email"]
        assert "passwort-zuruecksetzen" in versendet[0]["html"]
        _letzter_reset_token(app, user["id"])


def test_passwort_reset_anfrage_wiederholt_spammt_nicht(app, monkeypatch):
    versendet = []
    monkeypatch.setattr(
        routes.mails, "send_mail", lambda **kw: versendet.append(kw) and "msg-id"
    )
    with TestClient(app) as client:
        user = _create_user(client)
        versendet.clear()
        client.post("/auth/password-reset", json={"email": user["email"]})
        client.post("/auth/password-reset", json={"email": user["email"]})
        assert len(versendet) == 1  # zweiter Aufruf erzeugt KEINE zweite Mail


def test_passwort_reset_confirm_setzt_neues_passwort_und_meldet_an(app):
    with TestClient(app) as client:
        user = _create_user(client)
        client.post("/auth/logout")
        client.post("/auth/password-reset", json={"email": user["email"]})
        token = _letzter_reset_token(app, user["id"])

        resp = client.post(
            "/auth/password-reset/confirm",
            json={"token": token, "new_password": "ein-neues-passwort"},
        )
        assert resp.status_code == 200
        # Sofort angemeldet (Cookie gesetzt) — kein zweiter Login nötig.
        assert client.get("/auth/me").status_code == 200

        client.post("/auth/logout")
        login = client.post(
            "/auth/login",
            json={"identifier": user["email"], "password": "ein-neues-passwort"},
        )
        assert login.status_code == 200


def test_passwort_reset_confirm_token_nur_einmal_nutzbar(app):
    with TestClient(app) as client:
        user = _create_user(client)
        client.post("/auth/password-reset", json={"email": user["email"]})
        token = _letzter_reset_token(app, user["id"])

        erster = client.post(
            "/auth/password-reset/confirm",
            json={"token": token, "new_password": "ein-neues-passwort"},
        )
        assert erster.status_code == 200
        zweiter = client.post(
            "/auth/password-reset/confirm",
            json={"token": token, "new_password": "noch-ein-passwort"},
        )
        assert zweiter.status_code == 400


def test_passwort_reset_confirm_mit_ungueltigem_token(client):
    resp = client.post(
        "/auth/password-reset/confirm",
        json={"token": "nicht-existent", "new_password": "ein-neues-passwort"},
    )
    assert resp.status_code == 400


def test_passwort_reset_mail_nennt_den_nutzernamen(app, monkeypatch):
    versendet = []
    monkeypatch.setattr(
        routes.mails, "send_mail", lambda **kw: versendet.append(kw) and "msg-id"
    )
    with TestClient(app) as client:
        user = _create_user(client)
        versendet.clear()
        client.post("/auth/password-reset", json={"email": user["email"]})
        assert len(versendet) == 1
        assert user["username"] in versendet[0]["html"]


# --- Pflicht-Verifizierung (§17): Gate + Ausnahme für Bestandskonten --------------


def test_unbestaetigtes_konto_wird_bei_geschuetzten_routen_gesperrt(client):
    _create_user(client, verify=False)
    resp = client.get("/me/status")
    assert resp.status_code == 403
    assert resp.json()["detail"]["code"] == "email_verification_required"


def test_unbestaetigtes_konto_erreicht_die_ausnahmepfade(client):
    user = _create_user(client, verify=False)
    assert client.get("/auth/me").status_code == 200
    assert client.post("/auth/resend-verification").status_code == 204
    assert client.patch("/me/email", json={"email": user["email"], "current_password": "geheim-passwort"}).status_code == 200


def test_bestaetigtes_konto_ist_nicht_gesperrt(client):
    _create_user(client)  # Default verify=True
    assert client.get("/me/status").status_code == 200


def test_bestandskonto_bleibt_nach_email_wechsel_nutzbar(app):
    """Ein ECHTES Bestandskonto (verification_exempt, wie die Migration es für
    alle vor dem Rollout bestehenden Konten setzt) — nicht nur ein im Test
    vorab bestätigtes neues Konto. Muss trotz leerem email_verified_at (z. B.
    nach einem E-Mail-Wechsel) nutzbar bleiben — das ist der ganze Sinn von
    "Alte haben Glück"."""
    from saddlequest.db.models import User as UserRow

    with TestClient(app) as client:
        user = _create_user(client, verify=False)
        with app.state.session_factory() as session:
            row = session.get(UserRow, user["id"])
            row.verification_exempt = True
            session.commit()

        assert client.get("/me/status").status_code == 200

        # E-Mail-Wechsel setzt email_verified_at zurück — darf das
        # Bestandskonto trotzdem NICHT sperren.
        client.patch("/me/email", json={"email": "neu@example.com", "current_password": "geheim-passwort"})
        assert client.get("/me/status").status_code == 200


def test_neues_konto_bleibt_nach_email_wechsel_weiter_gesperrt(client):
    """Gegenprobe: ein NICHT ausgenommenes (normales neues) Konto bleibt auch
    nach einem E-Mail-Wechsel gesperrt — der Wechsel "befreit" niemanden."""
    _create_user(client, verify=False)
    assert client.get("/me/status").status_code == 403
    client.patch("/me/email", json={"email": "neu@example.com", "current_password": "geheim-passwort"})
    assert client.get("/me/status").status_code == 403


# --- Nutzername vergessen (§17) ---------------------------------------------------


def test_nutzername_vergessen_fuer_unbekannte_adresse_bleibt_neutral(client):
    resp = client.post("/auth/username-recovery", json={"email": "niemand@example.com"})
    assert resp.status_code == 204


def test_nutzername_vergessen_versendet_den_nutzernamen(app, monkeypatch):
    versendet = []
    monkeypatch.setattr(
        routes.mails, "send_mail", lambda **kw: versendet.append(kw) and "msg-id"
    )
    with TestClient(app) as client:
        user = _create_user(client)
        versendet.clear()
        resp = client.post("/auth/username-recovery", json={"email": user["email"]})
        assert resp.status_code == 204
        assert len(versendet) == 1
        assert versendet[0]["to"] == user["email"]
        assert user["username"] in versendet[0]["html"]


def test_nutzername_vergessen_wiederholt_spammt_nicht(app, monkeypatch):
    versendet = []
    monkeypatch.setattr(
        routes.mails, "send_mail", lambda **kw: versendet.append(kw) and "msg-id"
    )
    with TestClient(app) as client:
        user = _create_user(client)
        versendet.clear()
        client.post("/auth/username-recovery", json={"email": user["email"]})
        client.post("/auth/username-recovery", json={"email": user["email"]})
        assert len(versendet) == 1  # zweiter Aufruf innerhalb der Abkühlzeit: nichts


def test_nutzername_vergessen_nach_abkuehlzeit_erneut(app, monkeypatch):
    from saddlequest.db.models import User as UserRow

    versendet = []
    monkeypatch.setattr(
        routes.mails, "send_mail", lambda **kw: versendet.append(kw) and "msg-id"
    )
    with TestClient(app) as client:
        user = _create_user(client)
        versendet.clear()
        client.post("/auth/username-recovery", json={"email": user["email"]})
        assert len(versendet) == 1

        with app.state.session_factory() as session:
            row = session.get(UserRow, user["id"])
            row.username_recovery_sent_at = datetime.now(timezone.utc).replace(
                tzinfo=None
            ) - timedelta(hours=2)
            session.commit()

        client.post("/auth/username-recovery", json={"email": user["email"]})
        assert len(versendet) == 2


# --- Fahrten-Upload ----------------------------------------------------------------


def test_monatsrueckblick_zaehlt_echte_fahrten(client):
    """Der Rückblick summiert die Fahrten des gewählten Monats und liefert die
    wählbaren Monate mit (§11)."""
    user = _create_user(client)
    # Zwei Fahrten im Juni, eine im Mai (Vormonat) — feste Vergangenheit.
    _upload(client, user["id"], "a.gpx", _long_gpx_bytes(start=datetime(2026, 6, 3, 9, 0, tzinfo=timezone.utc)))
    _upload(client, user["id"], "b.gpx", _long_gpx_bytes(start=datetime(2026, 6, 20, 9, 0, tzinfo=timezone.utc)))
    _upload(client, user["id"], "c.gpx", _long_gpx_bytes(start=datetime(2026, 5, 10, 9, 0, tzinfo=timezone.utc)))

    recap = client.get("/me/recap", params={"year": 2026, "month": 6}).json()
    assert recap["year"] == 2026 and recap["month"] == 6
    assert recap["has_rides"] is True
    assert recap["metrics"]["ride_count"] == 2
    assert recap["previous"]["ride_count"] == 1  # Mai
    assert recap["best"]["longest_ride_km"] > 0
    # Wählbare Monate, neueste zuerst.
    monate = [(m["year"], m["month"]) for m in recap["available_months"]]
    assert monate == [(2026, 6), (2026, 5)]


def test_monatsrueckblick_default_ist_juengster_monat(client):
    user = _create_user(client)
    _upload(client, user["id"], "a.gpx", _long_gpx_bytes(start=datetime(2026, 6, 3, 9, 0, tzinfo=timezone.utc)))
    recap = client.get("/me/recap").json()
    assert (recap["year"], recap["month"]) == (2026, 6)


def test_monatsrueckblick_ohne_fahrten_ist_leer_aber_gueltig(client):
    _create_user(client)
    recap = client.get("/me/recap").json()
    assert recap["has_rides"] is False
    assert recap["metrics"]["ride_count"] == 0
    assert recap["best"]["longest_ride_km"] is None
    assert recap["available_months"] == []


def test_kurze_fahrt_ohne_ftp(client):
    user = _create_user(client)
    response = _upload(client, user["id"], SAMPLE_GPX.name, SAMPLE_GPX.read_bytes())
    assert response.status_code == 201
    ride = response.json()
    # 40 s Fahrt: keine 5-Min-Anstrengung -> keine FTP -> kein Score (ehrlich statt geraten).
    assert ride["best_5min_w"] is None
    assert ride["effort_score"] is None
    assert ride["duration_s"] == pytest.approx(40.0)
    assert ride["distance_m"] == pytest.approx(200, rel=0.05)

    status = client.get("/me/status").json()
    assert status["ride_count"] == 1
    assert status["ftp_w"] is None
    assert status["form_stufe"] is None
    # Ohne Score keine XP — aber die permanente Achse startet sichtbar bei Level 1 (§5).
    assert status["level"] == 1
    assert status["total_xp"] == 0.0


def test_lange_fahrt_liefert_score_und_xp_ab_der_ersten(client):
    """Score, XP und Level laufen ab Fahrt 1 — nur der RANG wartet auf §7."""
    user = _create_user(client)
    # Fahrt von HEUTE: die Formkurve-Behauptung unten ("aus dem Stand") gilt nur
    # ohne Zerfall. Mit fester Fixture-Vergangenheit war der Test zeitblind — er
    # bestand nur, solange current_fitness faelschlich am Fahrttag einfror.
    heute = datetime.now(timezone.utc) - timedelta(hours=1)
    response = _upload(client, user["id"], "training.gpx", _long_gpx_bytes(start=heute))
    assert response.status_code == 201
    ride = response.json()
    assert ride["best_20min_w"] > 0
    assert ride["effort_score"] > 0
    assert ride["normalized_power_w"] > 0
    assert ride["score_source"] == "gps"  # ohne Sensor: Physik-Schätzung (§15)

    status = client.get("/me/status").json()
    # Die gemessene Schwelle ist sofort da — sie ist eine Messung, kein Rang.
    assert status["ftp_w"] == pytest.approx(0.95 * ride["best_20min_w"], rel=1e-6)
    # Aber noch KEINE Einstufung: §7 verlangt drei Fahrten.
    assert status["form_stufe"] is None
    assert status["wkg_age_graded"] is None
    # Zweite Achse laeuft trotzdem (§5 „Level startet fuer ALLE bei 1"):
    assert status["total_xp"] == pytest.approx(ride["effort_score"])
    assert status["level"] >= 1
    assert 0.0 <= status["xp_into_level"] < status["xp_for_next_level"]
    # Erste harte Einheit aus dem Stand: Ermüdung > Form -> Mana negativ (§9).
    assert status["fatigue"] > status["fitness"] > 0
    assert status["freshness"] < 0
    # Sichtbar wird die Frische nur als Anteil 0..1 (§9: nie als Roh-Zahl).
    assert status["mana"] == pytest.approx(0.0, abs=1e-9)  # verausgabt

    rides = client.get("/me/rides").json()
    assert len(rides) == 1


def test_startzeit_traegt_utc_offset(client):
    """Die Startzeit muss als UTC markiert sein, sonst deutet der Browser das
    naive Datum als Lokalzeit und zeigt die Fahrt Stunden zu früh an."""
    user = _create_user(client)
    start = datetime(2026, 8, 6, 9, 34, tzinfo=timezone.utc)
    response = _upload(client, user["id"], "tour.gpx", _long_gpx_bytes(start=start))
    assert response.status_code == 201
    roh = response.json()["start_time"]
    # Zonen-Kennung vorhanden (nicht das nackte „...T09:34:00")
    assert roh.endswith("+00:00") or roh.endswith("Z")
    # Und derselbe Moment wie hochgeladen (auf UTC normalisiert).
    assert datetime.fromisoformat(roh).astimezone(timezone.utc) == start


def test_einstufung_erst_nach_drei_fahrten(client):
    """§7 wörtlich: „Die Aufnahmeprüfung = die ersten 3 Fahrten."

    Der Code stufte bis zum 16.07.2026 schon nach der ERSTEN Fahrt ein — Drift
    zur Spec, aufgefallen beim Anlegen eines echten Neu-Accounts. Eine einzelne
    Fahrt liest das Tagestempo, nicht die Kapazität (§7: „konservativ einstufen,
    schnell befördern").
    """
    user = _create_user(client)

    for i in range(ONBOARDING_RIDES - 1):
        _upload(
            client,
            user["id"],
            f"p{i}.gpx",
            _long_gpx_bytes(start=PRUEFUNG_START + timedelta(days=i)),
        )
        status = client.get("/me/status").json()
        assert status["form_stufe"] is None, f"nach {i + 1} Fahrt(en) noch kein Rang"
        quests = client.get("/me/quests/today").json()
        assert quests["daily"]["quest_type"] == "onboarding"

    # Die dritte Fahrt schliesst die Pruefung ab.
    _upload(
        client,
        user["id"],
        "p2.gpx",
        _long_gpx_bytes(start=PRUEFUNG_START + timedelta(days=2)),
    )
    status = client.get("/me/status").json()
    assert status["ride_count"] == ONBOARDING_RIDES
    assert status["form_stufe"] is not None
    # 18 Unterstufen (§6): Division III–I plus Form-XP-Balken innerhalb der Stufe.
    assert status["form_division"] in (1, 2, 3)
    assert 0.0 <= status["form_progress"] <= 1.0
    assert status["wkg_age_graded"] > 0

    quests = client.get("/me/quests/today").json()
    assert quests["daily"]["quest_type"] != "onboarding"


def test_kurze_fahrten_bestehen_die_aufnahmepruefung_nicht(client):
    """Der Quest-Text verspricht 20 Minuten — dann muss er sie auch verlangen.

    Nils lud am 16.07.2026 eine 4-Minuten-Fahrt hoch und sie wurde als
    Pruefungs-Fahrt gezaehlt: Die erste Fassung zaehlte stumpf Fahrten, egal wie
    lang. Drei Vier-Minuten-Runden haetten eingestuft — ohne jede
    20-Min-Anstrengung, aus der §7 die Kapazitaet liest.
    """
    user = _create_user(client)
    for i in range(ONBOARDING_RIDES + 1):
        kurz = _upload(
            client,
            user["id"],
            f"kurz{i}.gpx",
            _long_gpx_bytes(duration_s=240, start=PRUEFUNG_START + timedelta(days=i)),
        )
        assert kurz.status_code == 201  # verbucht wird sie: echtes Fahren (§5)
        assert kurz.json()["best_20min_w"] is None  # aber ohne 20-Min-Fenster

    status = client.get("/me/status").json()
    assert status["ride_count"] == ONBOARDING_RIDES + 1
    assert status["form_stufe"] is None, "4-Minuten-Runden stufen niemanden ein"

    quests = client.get("/me/quests/today").json()
    assert quests["daily"]["quest_type"] == "onboarding"
    assert "0 von 3" in quests["daily"]["narrative"]  # keine zaehlt mit


def test_tagesquest_bleibt_am_selben_tag_eingefroren(client):
    """§9 Gedächtnis: Einmal abgerufen, bleibt die Tages-Quest den Tag über
    stabil. Ein Fokuswechsel (der eine FRISCHE Quest verändern würde — Sprinter
    bekäme den Sprint-Hinterhalt) ändert sie NICHT mehr; er wirkt erst morgen."""
    user = _create_user(client)
    _pass_onboarding(client, user["id"])

    erst = client.get("/me/quests/today").json()["daily"]
    assert erst["quest_type"] == "hill_boss"  # jetzt eingefroren

    client.patch("/me/focus", json={"focus": "sprinter"})

    wieder = client.get("/me/quests/today").json()["daily"]
    assert wieder["quest_type"] == "hill_boss"  # unverändert trotz Fokuswechsel
    assert wieder["title"] == erst["title"]


def test_wochenvorschau_vor_einstufung_leer_danach_sieben_tage(client):
    """Die Wochenvorschau (Soll/Ist) kommt erst nach der Aufnahmeprüfung (§7: ein
    Auftrag für Neue), danach mit sieben Tagen und heute = die Tages-Quest."""
    user = _create_user(client)
    assert client.get("/me/quests/today").json()["week"] is None

    _pass_onboarding(client, user["id"])
    quests = client.get("/me/quests/today").json()
    week = quests["week"]
    assert len(week["days"]) == 7
    today = [d for d in week["days"] if d["status"] == "today"]
    assert len(today) == 1
    assert today[0]["quest"]["quest_type"] == quests["daily"]["quest_type"]
    assert week["rides_target"] == quests["weekly"]["rides_target"]
    assert week["planned_min"] >= week["ridden_min"]


def test_quest_tausch_kuerzer_und_zurueck(client):
    """Tausch kürzer → Quest ändert sich und bleibt eingefroren; reset stellt den
    Vorschlag wieder her. Intensität steigt nie."""
    user = _create_user(client)
    assert client.post("/me/quests/today/swap", json={"kind": "shorter"}).status_code == 409

    _pass_onboarding(client, user["id"])
    before = client.get("/me/quests/today").json()
    assert before["swap"]["kind"] is None
    assert "shorter" in before["swap"]["options"]

    swapped = client.post("/me/quests/today/swap", json={"kind": "shorter"})
    assert swapped.status_code == 200, swapped.text
    data = swapped.json()
    assert data["swap"]["kind"] == "shorter"
    assert data["daily"]["reason_key"] == "questContent.reason.swappedShorter"
    assert data["daily"] != before["daily"]
    # Bleibt beim nächsten Abruf so (eingefroren).
    assert client.get("/me/quests/today").json()["daily"] == data["daily"]

    # Varianten beziehen sich immer auf den Vorschlag, nicht auf die Variante.
    longer = client.post("/me/quests/today/swap", json={"kind": "longer"}).json()
    assert longer["swap"]["kind"] == "longer"

    reset = client.post("/me/quests/today/swap", json={"kind": "reset"}).json()
    assert reset["swap"]["kind"] is None
    assert reset["daily"] == before["daily"]

    assert client.post("/me/quests/today/swap", json={"kind": "harder"}).status_code == 422


def test_saisonziel_setzen_tag_x_und_loeschen(client):
    """Saisonziel mit Datum: heute = Tag X → eigene Quest; löschen → normal."""
    from datetime import date as _date

    user = _create_user(client)
    _pass_onboarding(client, user["id"])
    assert client.get("/me/quests/today").json()["goal"] is None

    today = _date.today().isoformat()
    r = client.put("/me/goal", json={"name": "Gravel-Rennen", "date": today, "kind": "race"})
    assert r.status_code == 204, r.text
    # Die Tages-Quest ist schon eingefroren und wechselt erst morgen; geprüft
    # werden hier Zielangabe und Phase (Tag X vor dem Einfrieren: Test darunter).
    quests = client.get("/me/quests/today").json()
    assert quests["goal"]["phase"] == "event"
    assert quests["goal"]["days_left"] == 0

    past = (_date.today() - timedelta(days=1)).isoformat()
    assert client.put("/me/goal", json={"name": "x", "date": past, "kind": "race"}).status_code == 422
    assert client.put("/me/goal", json={"name": "x", "date": today, "kind": "boss"}).status_code == 422

    assert client.delete("/me/goal").status_code == 204
    assert client.get("/me/quests/today").json()["goal"] is None


def test_saisonziel_tag_x_ist_die_tagesquest_vor_dem_einfrieren(client):
    from datetime import date as _date

    user = _create_user(client)
    _pass_onboarding(client, user["id"])
    client.put("/me/goal", json={"name": "Alpenpass", "date": _date.today().isoformat(), "kind": "climb"})
    daily = client.get("/me/quests/today").json()["daily"]
    assert daily["quest_type"] == "goal_event"
    assert daily["params"]["name"] == "Alpenpass"


def test_zeitbudget_setzen_und_loeschen(client):
    user = _create_user(client)
    _pass_onboarding(client, user["id"])
    assert client.put("/me/weekly-hours", json={"hours": 4}).status_code == 204
    assert client.get("/me/quests/today").json()["weekly_hours"] == 4
    assert client.put("/me/weekly-hours", json={"hours": 0.2}).status_code == 422
    assert client.put("/me/weekly-hours", json={"hours": None}).status_code == 204
    assert client.get("/me/quests/today").json()["weekly_hours"] is None


def test_tagesquest_traegt_i18n_schluessel(client):
    """Block B: Der Tages-Quest liefert seine i18n-Schlüssel mit — sonst bliebe
    er in anderen Sprachen deutsch (die *_key-Felder fehlten in _flatten)."""
    user = _create_user(client)
    _pass_onboarding(client, user["id"])
    daily = client.get("/me/quests/today").json()["daily"]
    assert daily["title_key"]
    assert daily["reason_key"]


def test_flaches_revier_verpackt_den_boss_als_gegenwind(client):
    """Gelaende-Boss (§9): flache Fahrten -> Revier FLACH -> Gegenwind-Narrativ.

    Die Pruefungs-Fahrten sind flach (konstante Hoehe, ascent_m = 0.0 gemessen);
    ohne Climber-Fokus darf die harte Quest keinen Anstieg verlangen, den es
    im Revier nicht gibt (§3)."""
    user = _create_user(client)
    _pass_onboarding(client, user["id"])

    quests = client.get("/me/quests/today").json()
    assert quests["daily"]["quest_type"] == "hill_boss"
    assert quests["daily"]["title"] == "Der Gegenwind-Boss"


def test_huegeliges_revier_verpackt_den_boss_als_anstieg(client):
    """Gelaende-Boss (§9): huegelige Fahrten -> ascent_m gespeichert -> Anstieg.

    Beweist die ganze Kette: Upload rechnet ascent_m aus den Trackpunkten
    (1 m je ~56-m-Schritt = ~18 hm/km, klar ueber der Flach-Grenze), die
    Revier-Ableitung liest die gespeicherten Werte, die Quest nennt den Anstieg.
    Ohne gespeicherte Hoehenmeter waere das Revier unbekannt -> Gegenwind."""
    user = _create_user(client)
    for i in range(ONBOARDING_RIDES):
        response = _upload(
            client,
            user["id"],
            f"huegel{i}.gpx",
            _long_gpx_bytes(start=PRUEFUNG_START + timedelta(days=i), climb_m_per_step=1.0),
        )
        assert response.status_code == 201

    quests = client.get("/me/quests/today").json()
    assert quests["daily"]["quest_type"] == "hill_boss"
    assert quests["daily"]["title"] == "Der Hügel-Boss"


def test_ebike_fahrt_zaehlt_ohne_powermeter_keine_watt(client):
    """E-Bike (§6/§8): Motorwatt duerfen nicht als Beinarbeit zaehlen.

    Deklariertes E-Bike ohne Powermeter: Fahrt wird verbucht (gefahren ist
    gefahren), aber ohne Watt-Bestwerte, ohne Score, ohne Skillpunkte — und
    sie besteht die Aufnahmepruefung nicht (die Schwelle waere Motorwerk)."""
    user = _create_user(client)
    for i in range(ONBOARDING_RIDES):
        response = _upload(
            client,
            user["id"],
            f"ebike{i}.gpx",
            _long_gpx_bytes(start=PRUEFUNG_START + timedelta(days=i), sport="e_racebike"),
        )
        assert response.status_code == 201
        ride = response.json()
        assert ride["is_ebike"] is True
        assert ride["sport"] == "e_racebike"
        assert ride["best_20min_w"] is None  # kein Watt-Bestwert (Motor)
        # Aktivitäts-Score aus der Fahrzeit (§13): echtes Tun, kein Watt-Rang.
        assert ride["effort_score"] > 0
        assert ride["skill_points"] == {}  # ohne Watt nichts zu verteilen
        # Distanz und Tempo bleiben: gefahren ist gefahren.
        assert ride["distance_m"] > 0
        assert ride["top_speed_mps"] is not None

    status = client.get("/me/status").json()
    assert status["ftp_w"] is None, "Motorwatt setzen keine Schwelle"
    assert status["form_stufe"] is None, "E-Bike-Fahrten stufen nicht ein"

    # Ein Muskelrad bleibt unmarkiert.
    normal = _upload(
        client,
        user["id"],
        "muskel.gpx",
        _long_gpx_bytes(start=PRUEFUNG_START + timedelta(days=10), sport="racebike"),
    )
    assert normal.json()["is_ebike"] is False


def test_ebike_rad_unterdrueckt_watt_rang(client):
    """§8/§13: Ein E-Bike im Stall unterdrückt den Watt-Rang SEINER Fahrten — auch
    wenn die DATEI nichts sagt (viele Radcomputer schreiben es nicht). Über das Rad
    wieder abschaltbar (wirkt ab der nächsten Fahrt)."""
    user = _register(client, is_ebike=True)
    # Registrierung mit is_ebike=True → das Standard-Rad im Stall ist ein E-Bike.
    bike = user["bikes"][0]
    assert bike["is_ebike"] is True
    # Reiner E-Bike-Stall → Explorer-Liga im Status.
    assert client.get("/me/status").json()["is_ebike"] is True

    # Datei sagt „racebike" (Muskelrad), aber das gewählte Rad ist ein E-Bike.
    ride = _upload(
        client, user["id"], "tour.gpx",
        _long_gpx_bytes(start=PRUEFUNG_START, sport="racebike"),
    ).json()
    assert ride["is_ebike"] is True
    assert ride["bike_id"] == bike["id"]
    assert ride["best_20min_w"] is None  # kein Watt-Rang (Motor)
    assert ride["effort_score"] > 0  # aber Aktivitäts-Score aus der Fahrzeit (§13)
    assert ride["distance_m"] > 0  # gefahren ist gefahren

    # Das Rad umstellen (kein E-Bike mehr) → die nächste Fahrt trägt wieder Watt.
    upd = client.patch(
        f"/me/bikes/{bike['id']}",
        json={
            "name": "Rennrad",
            "bike_type": "road",
            "bike_weight_kg": 9.0,
            "is_ebike": False,
            "is_default": True,
        },
    )
    assert upd.status_code == 200
    assert upd.json()["is_ebike"] is False
    ride2 = _upload(
        client, user["id"], "tour2.gpx",
        _long_gpx_bytes(start=PRUEFUNG_START + timedelta(days=1), sport="racebike"),
    ).json()
    assert ride2["is_ebike"] is False
    assert ride2["best_20min_w"] is not None  # jetzt wieder ein Watt-Bestwert


def test_ebike_liga_progression_ohne_watt(client):
    """§13 E-Bike-Liga: Ein E-Bike-Explorer besteht die Prüfung über die DAUER,
    sammelt XP/Level aus der Fahrzeit — aber OHNE Watt-Fitness-Rang, und die
    Tages-Quest bleibt Volumen (nie ein Boss, nie ewig Aufnahmeprüfung)."""
    user = _register(client, is_ebike=True)
    for i in range(ONBOARDING_RIDES):
        r = _upload(
            client, user["id"], f"e{i}.gpx",
            _long_gpx_bytes(start=PRUEFUNG_START + timedelta(days=i), sport="racebike"),
        )
        assert r.json()["effort_score"] > 0  # Aktivitäts-Score aus der Fahrzeit

    status = client.get("/me/status").json()
    assert status["is_ebike"] is True
    assert status["onboarding_done"] is True  # über die Dauer bestanden
    assert status["form_stufe"] is None  # kein Watt-Rang (Entdecker)
    assert status["ftp_w"] is None
    assert status["total_xp"] > 0  # XP aus Fahrzeit → Level läuft

    daily = client.get("/me/quests/today").json()["daily"]
    # Volumen, kein Boss, kein Onboarding. Am Wochenende ist der lockere Slot der
    # Fernritt (core/quests.LONG_RIDE_WEEKDAYS) — sonst kippt der Test samstags.
    assert daily["quest_type"] in ("zone2_patrol", "long_ride")


def test_ebike_aufnahme_zaehlt_gesamtdauer_nicht_bewegungszeit():
    """§13/§7: Eine echte >20-Min-E-Bike-Runde mit vielen Ampel-Stopps zählt für
    die Aufnahme — die Bewegungszeit kann durch die Stopps unter 20 Min liegen,
    die Gesamt-Dauer entscheidet (wie beim Muskelrad das Elapsed-Fenster)."""
    from types import SimpleNamespace

    mit_stopps = SimpleNamespace(duration_s=25 * 60, moving_time_s=18 * 60)  # 25 Min unterwegs
    zu_kurz = SimpleNamespace(duration_s=12 * 60, moving_time_s=12 * 60)  # echte 12-Min-Runde
    qualifiziert = services.qualifying_ebike_rides([mit_stopps, zu_kurz])
    assert mit_stopps in qualifiziert  # zählt jetzt trotz <20 Min Bewegung
    assert zu_kurz not in qualifiziert


def test_stall_crud_und_letztes_rad_bleibt(client):
    """Der Stall (§13): Räder anlegen, Standard umstellen, archivieren — das letzte
    aktive Rad lässt sich nicht entfernen (sonst keine Upload-Vorbelegung)."""
    _create_user(client)
    bikes = client.get("/me/bikes").json()
    assert len(bikes) == 1
    rennrad = bikes[0]
    assert rennrad["is_default"] is True

    # Ein E-Bike dazustellen — nicht automatisch Standard (es gibt schon eins).
    created = client.post(
        "/me/bikes",
        json={"name": "Mein E-Bike", "bike_type": "gravel", "bike_weight_kg": 24.0, "is_ebike": True},
    )
    assert created.status_code == 201
    ebike = created.json()
    assert ebike["is_ebike"] is True
    assert ebike["is_default"] is False

    # Standard aufs E-Bike umstellen → das Rennrad verliert den Standard.
    upd = client.patch(
        f"/me/bikes/{ebike['id']}",
        json={"name": "Mein E-Bike", "bike_type": "gravel", "bike_weight_kg": 24.0,
              "is_ebike": True, "is_default": True},
    ).json()
    assert upd["is_default"] is True
    listed = {b["id"]: b for b in client.get("/me/bikes").json()}
    assert listed[rennrad["id"]]["is_default"] is False
    assert listed[ebike["id"]]["is_default"] is True

    # Rennrad archivieren (löschen) → verschwindet aus dem Stall, E-Bike bleibt Standard.
    assert client.delete(f"/me/bikes/{rennrad['id']}").status_code == 204
    aktive = [b for b in client.get("/me/bikes").json() if not b["archived"]]
    assert [b["id"] for b in aktive] == [ebike["id"]]

    # Das letzte aktive Rad lässt sich nicht entfernen (409).
    assert client.delete(f"/me/bikes/{ebike['id']}").status_code == 409


def test_stall_gemischt_rennrad_baut_form_ebike_nur_volumen(client):
    """§13 gemischter Stall (der Kern des Rennstalls): Rennrad-Fahrten bauen eine
    echte Form-Stufe (Watt), die E-Bike-Fahrt derselben Person gibt XP/Volumen —
    aber unterdrückt Watt und verfälscht die Einstufung NICHT."""
    user = _create_user(client)  # Standard-Rad: Rennrad (kein E-Bike)
    rennrad = user["bikes"][0]
    assert rennrad["is_ebike"] is False

    # Ein E-Bike in denselben Stall stellen.
    ebike = client.post(
        "/me/bikes",
        json={"name": "E-Bike", "bike_type": "gravel", "bike_weight_kg": 24.0, "is_ebike": True},
    ).json()

    # Aufnahmeprüfung auf dem Rennrad (Standard) → echte Schwelle + Form-Stufe.
    _pass_onboarding(client, user["id"])
    status = client.get("/me/status").json()
    assert status["is_ebike"] is False, "gemischter Stall ist die normale Liga"
    assert status["onboarding_done"] is True
    assert status["form_stufe"] is not None, "Rennrad-Fahrten stufen ein"
    assert status["ftp_w"] is not None
    xp_vor = status["total_xp"]
    ftp_vor = status["ftp_w"]

    # Jetzt eine Fahrt auf dem E-Bike (explizit gewählt) → kein Watt, aber XP.
    ride = _upload(
        client, user["id"], "ebike.gpx",
        _long_gpx_bytes(start=PRUEFUNG_START + timedelta(days=20), sport="racebike"),
        bike_id=ebike["id"],
    ).json()
    assert ride["is_ebike"] is True
    assert ride["bike_id"] == ebike["id"]
    assert ride["best_20min_w"] is None  # Motor-Watt zählen nicht
    assert ride["effort_score"] > 0  # aber Aktivitäts-Score aus der Fahrzeit

    nach = client.get("/me/status").json()
    assert nach["total_xp"] > xp_vor, "E-Bike-Fahrt bringt XP/Volumen"
    assert nach["ftp_w"] == ftp_vor, "E-Bike-Fahrt verschiebt die Schwelle nicht"
    assert nach["is_ebike"] is False  # weiterhin normale Liga
    assert nach["form_stufe"] == status["form_stufe"]


def test_revier_im_status_flach(client):
    """Der Spiegel zeigt das Revier als nachpruefbare Zahl (§3/§9): flach."""
    user = _create_user(client)
    for i in range(ONBOARDING_RIDES):
        _upload(client, user["id"], f"p{i}.gpx", _long_gpx_bytes(start=PRUEFUNG_START + timedelta(days=i)))
    status = client.get("/me/status").json()
    assert status["terrain"] == "flach"
    assert status["terrain_sample_size"] == ONBOARDING_RIDES
    assert status["terrain_median_m_per_km"] is not None
    assert status["terrain_median_m_per_km"] <= 10.0


def test_revier_im_status_huegelig(client):
    """Hueglige Fahrten -> Revier huegelig, aus den gespeicherten Hoehenmetern."""
    user = _create_user(client)
    for i in range(ONBOARDING_RIDES):
        _upload(
            client,
            user["id"],
            f"h{i}.gpx",
            _long_gpx_bytes(start=PRUEFUNG_START + timedelta(days=i), climb_m_per_step=1.0),
        )
    status = client.get("/me/status").json()
    assert status["terrain"] == "huegelig"
    assert status["terrain_median_m_per_km"] > 10.0


def test_revier_unbekannt_ohne_hoehendaten(client):
    """Frischer Account ohne Fahrten: Revier unbekannt (null), Stichprobe 0."""
    _create_user(client)
    status = client.get("/me/status").json()
    assert status["terrain"] is None
    assert status["terrain_median_m_per_km"] is None
    assert status["terrain_sample_size"] == 0


def test_mana_einschwing_hinweis_nur_bei_junger_historie(app):
    """Einschwing-Hinweis (§3): nur solange die Historie juenger ist als die
    42-Tage-Form-Zeitkonstante — danach waere er eine Ausrede.

    Zwei Nutzer = zwei Sitzungen (Ownership b) = zwei Clients auf derselben DB."""
    with TestClient(app) as client_jung, TestClient(app) as client_alt:
        # Erste Fahrt vor 10 Tagen: Historie juenger als 42 Tage -> Hinweis an.
        user = _create_user(client_jung)
        jung = datetime.now(timezone.utc) - timedelta(days=10)
        _upload(client_jung, user["id"], "jung.gpx", _long_gpx_bytes(start=jung))
        assert client_jung.get("/me/status").json()["form_ramp_up"] is True

        # Zweiter Nutzer, Fahrt weit in der Vergangenheit (PRUEFUNG_START liegt
        # laenger als 42 Tage zurueck) -> eingeschwungen, kein Hinweis.
        alt = _create_user(client_alt)
        _upload(client_alt, alt["id"], "alt.gpx", _long_gpx_bytes(start=PRUEFUNG_START))
        assert client_alt.get("/me/status").json()["form_ramp_up"] is False


def test_lange_fahrt_zaehlt_kurze_nicht(client):
    """Gemischt: nur die 20-Min-Runden fuellen den Pruefungs-Zaehler."""
    user = _create_user(client)
    _upload(client, user["id"], "lang.gpx", _long_gpx_bytes(start=PRUEFUNG_START))
    _upload(
        client,
        user["id"],
        "kurz.gpx",
        _long_gpx_bytes(duration_s=240, start=PRUEFUNG_START + timedelta(days=1)),
    )
    quests = client.get("/me/quests/today").json()
    assert "1 von 3" in quests["daily"]["narrative"]  # nicht 2


def test_aufnahmepruefung_zaehlt_sichtbar_mit(client):
    """Wer weiss, dass noch zwei Fahrten fehlen, hat ein Ziel."""
    user = _create_user(client)
    quests = client.get("/me/quests/today").json()
    assert "0 von 3" in quests["daily"]["narrative"]

    _upload(client, user["id"], "p0.gpx", _long_gpx_bytes(start=PRUEFUNG_START))
    quests = client.get("/me/quests/today").json()
    assert "1 von 3" in quests["daily"]["narrative"]
    assert "Noch 2 von 3 Fahrten" in quests["daily"]["reason"]


def test_powermeter_daten_ersetzen_die_schaetzung(client):
    user = _create_user(client)
    response = _upload(client, user["id"], "power.gpx", _power_gpx_bytes(watts=200.0))
    assert response.status_code == 201
    ride = response.json()
    # §15 Stufe 2: aufgezeichnete Watt sind der Goldstandard — die Bestwerte
    # kommen exakt aus der Messung, nicht aus der Physik-Schätzung.
    assert ride["score_source"] == "power"
    assert ride["best_20min_w"] == pytest.approx(200.0, rel=0.01)
    assert ride["normalized_power_w"] == pytest.approx(200.0, rel=0.01)
    assert ride["effort_score"] > 0

    status = client.get("/me/status").json()
    assert status["ftp_w"] == pytest.approx(0.95 * 200.0, rel=0.01)


def test_herzfrequenz_liefert_innere_last(client):
    user = _create_user(client)
    response = _upload(client, user["id"], "brustgurt.gpx", _hr_gpx_bytes(bpm=150))
    assert response.status_code == 201
    ride = response.json()
    # §15 Stufe 1: HF vorhanden, kein Powermeter -> Last kommt aus hrTSS.
    assert ride["score_source"] == "hr"
    assert ride["best_20min_hr"] == pytest.approx(150.0, rel=0.01)
    assert ride["effort_score"] > 0
    # W/kg-Einstufung braucht weiter Watt aus der Physik — die bleibt erhalten.
    assert ride["best_20min_w"] > 0

    status = client.get("/me/status").json()
    # LTHR ~ 0,97 x beste 20-Min-HF (Startwert-Faktor).
    assert status["lthr_bpm"] == pytest.approx(0.97 * 150.0, rel=0.01)
    # Die gemessene Schwelle steht sofort; der Rang erst nach der
    # Aufnahmepruefung (§7) — die HF-Fahrt allein reicht dafuer nicht.
    assert status["ftp_w"] > 0
    assert status["form_stufe"] is None


def test_kurze_hf_fahrt_faellt_ehrlich_auf_gps_zurueck(client):
    # HF-Fahrt ohne 20-Min-Fenster -> keine LTHR schätzbar -> GPS statt Raten.
    user = _create_user(client)
    long_ride = _upload(client, user["id"], "lang.gpx", _long_gpx_bytes())
    assert long_ride.status_code == 201  # liefert die FTP
    # Anderer Tag: zwei Fahrten desselben Nutzers koennen nie gleichzeitig
    # starten — die Dubletten-Pruefung (§15.1) wuerde das zu Recht ablehnen.
    short_hr = _upload(
        client,
        user["id"],
        "kurz.gpx",
        _hr_gpx_bytes(duration_s=300, start=datetime(2026, 7, 2, 10, 0, 0, tzinfo=timezone.utc)),
    )
    assert short_hr.status_code == 201
    assert short_hr.json()["score_source"] == "gps"


def test_falsches_dateiformat_422(client):
    user = _create_user(client)
    response = _upload(client, user["id"], "fahrt.tcx", b"<xml/>")
    assert response.status_code == 422


# --- RPE („Wie hart war das?", §8) ---------------------------------------------------


def test_rpe_setzen_und_lesen(client):
    user = _create_user(client)
    ride = _upload(client, user["id"], "training.gpx", _long_gpx_bytes()).json()
    assert ride["rpe"] is None

    response = client.patch(f"/me/rides/{ride['id']}/rpe", json={"rpe": 7})
    assert response.status_code == 200
    assert response.json()["rpe"] == 7

    rides = client.get("/me/rides").json()
    assert rides[0]["rpe"] == 7


def test_rpe_validierung_und_404(client):
    user = _create_user(client)
    ride = _upload(client, user["id"], "training.gpx", _long_gpx_bytes()).json()
    # CR10-Skala: nur 1–10 ist eine gültige Antwort.
    for invalid in (0, 11):
        response = client.patch(
            f"/me/rides/{ride['id']}/rpe", json={"rpe": invalid}
        )
        assert response.status_code == 422
    assert client.patch("/me/rides/999/rpe", json={"rpe": 5}).status_code == 404


def test_rpe_kalibriert_die_coaching_last(client):
    user = _create_user(client)
    # Unter CALIBRATION_MIN_RIDES beantworteten Fahrten bleibt der Faktor neutral.
    ride = _upload(client, user["id"], "training.gpx", _long_gpx_bytes()).json()
    client.patch(f"/me/rides/{ride['id']}/rpe", json={"rpe": 10})
    status = client.get("/me/status").json()
    assert status["rpe_calibration"] == 1.0
    xp_before = status["total_xp"]

    # Drei beantwortete Fahrten, alle „viel härter erlebt als geschätzt":
    # Faktor steigt (geklammert), XP bleiben unangetastet (§5 „sinkt nie").
    # Gleiche Runde an verschiedenen Tagen — identisch waere eine Dublette (§15.1),
    # und identische Scores braucht die XP-Behauptung unten trotzdem.
    for tag in (2, 3):
        extra = _upload(
            client,
            user["id"],
            "training.gpx",
            _long_gpx_bytes(start=datetime(2026, 7, tag, 10, 0, 0, tzinfo=timezone.utc)),
        ).json()
        client.patch(f"/me/rides/{extra['id']}/rpe", json={"rpe": 10})
    status = client.get("/me/status").json()
    assert 1.0 < status["rpe_calibration"] <= 1.2
    assert status["total_xp"] == pytest.approx(3 * xp_before)


# --- Skill-Trees & Fokus (§12) -------------------------------------------------------


def test_flache_fahrt_skillt_den_rouleur(client):
    user = _create_user(client)
    ride = _upload(client, user["id"], "training.gpx", _long_gpx_bytes()).json()
    # Flach + gleichmäßig: alles landet beim Rouleur, nichts bei Climber/Sprinter.
    assert ride["skill_points"]["rouleur"] == pytest.approx(ride["effort_score"], rel=0.01)
    assert ride["skill_points"]["climber"] == 0.0
    assert ride["skill_points"]["sprinter"] == 0.0

    status = client.get("/me/status").json()
    assert status["skills"]["rouleur"] > 0
    assert status["focus"] is None


def test_fokus_setzen_wechseln_und_loeschen(client):
    _create_user(client)
    response = client.patch("/me/focus", json={"focus": "sprinter"})
    assert response.status_code == 200
    assert response.json()["focus"] == "sprinter"

    assert client.patch("/me/focus", json={"focus": "quatsch"}).status_code == 422

    response = client.patch("/me/focus", json={"focus": None})
    assert response.json()["focus"] is None


def test_sprinter_fokus_lenkt_die_tagesquest(client):
    user = _create_user(client)
    assert _upload(client, user["id"], "training.gpx", _long_gpx_bytes()).status_code == 201

    quests = client.get("/me/quests/today").json()
    hard_default = quests["daily"]["quest_type"]

    client.patch("/me/focus", json={"focus": "sprinter"})
    quests = client.get("/me/quests/today").json()
    # Der Fokus lenkt nur den harten Slot: wenn heute Härte erlaubt ist,
    # wird aus dem Hügel-Boss der Sprint-Hinterhalt — Gates bleiben Gates.
    if hard_default == "hill_boss":
        assert quests["daily"]["quest_type"] == "sprint_ambush"
    else:
        assert quests["daily"]["quest_type"] == hard_default


# --- Quests ------------------------------------------------------------------------


def test_quests_ohne_fahrten_aufnahmepruefung(client):
    _create_user(client)
    quests = client.get("/me/quests/today").json()
    assert quests["daily"]["quest_type"] == "onboarding"
    assert quests["weekly"] is None


def test_quests_mit_schwelle_liefern_tages_und_wochenquest(client):
    user = _create_user(client)
    _pass_onboarding(client, user["id"])  # §7: erst nach 3 Fahrten gibt es einen Rang
    quests = client.get("/me/quests/today").json()
    assert quests["daily"]["quest_type"] in ("recovery", "zone2_patrol", "hill_boss")
    assert quests["daily"]["reason"]
    assert quests["weekly"]["rides_target"] >= 3
    assert quests["weekly"]["rides_done"] >= 0


def test_alte_fahrt_spiegel_zeigt_erholung_statt_ermuedung(client):
    """Regression (16.07.2026, an echten Daten gefunden).

    Eine einzelne Fahrt von vor sechs Wochen zeigte im Spiegel Ermuedung 21,9
    und Frische −18,2 — den Stand vom Fahrttag, eingefroren: `current_fitness`
    endete am letzten Tag MIT Eintrag, statt bis heute mit Last 0 aufzufuellen.
    Die Quest-Engine fuellt selbst auf und bot voellig richtig einen Boss an —
    Spiegel und Coach widersprachen sich also offen. §3 verlangt einen
    ehrlichen Spiegel, §5 sinkende Form bei Inaktivitaet.

    Der Test faehrt gegen date.today(), darum die Fahrt relativ dazu.
    """
    user = _create_user(client)
    lange_her = datetime.now(timezone.utc) - timedelta(days=42)
    upload = _upload(client, user["id"], "alt.gpx", _long_gpx_bytes(start=lange_her))
    assert upload.status_code == 201

    status = client.get("/me/status").json()
    assert status["fatigue"] < 1.0  # 6 Wochen: Ermuedung praktisch weg (tau 7 d)
    assert status["freshness"] > 0  # erholt -> Mana da
    assert 0 < status["fitness"] < upload.json()["effort_score"] / 42  # Detraining
    assert status["mana"] > 0.9  # ausgeruht: der Balken steht fast voll

    # Und der Kern der Sache: Spiegel und Coach duerfen sich nicht widersprechen.
    quests = client.get("/me/quests/today").json()
    assert quests["daily"]["quest_type"] != "recovery"


# --- Dubletten (§15.1) ---------------------------------------------------------------


def test_gleiche_datei_zweimal_wird_abgelehnt(client):
    """Zweimal dieselbe Fahrt = doppelte XP — das waere §3 (Leistung unkaeuflich)."""
    user = _create_user(client)
    data = _long_gpx_bytes()
    assert _upload(client, user["id"], "tour.gpx", data).status_code == 201

    zweiter = _upload(client, user["id"], "tour.gpx", data)
    assert zweiter.status_code == 409  # nicht 422: die Datei ist nicht kaputt
    assert "bereits hochgeladen" in zweiter.json()["detail"]["message"]
    assert len(client.get("/me/rides").json()) == 1


def test_umbenannte_datei_wird_auch_abgelehnt(client):
    """Der Hash haengt am Inhalt, nicht am Dateinamen."""
    user = _create_user(client)
    data = _long_gpx_bytes()
    assert _upload(client, user["id"], "tour.gpx", data).status_code == 201
    assert _upload(client, user["id"], "ganz_andere.gpx", data).status_code == 409


def test_gleiche_fahrt_aus_anderer_quelle_wird_abgelehnt(client):
    """Der Fall, den der Hash NICHT faengt (§15.1, Stufe 2).

    Dieselbe Ausfahrt einmal als Komoot-GPX, einmal vom BSC300T exportiert:
    andere Bytes (hier: andere Laenge/Schrittweite), gleiche Startzeit.
    """
    user = _create_user(client)
    start = datetime(2026, 7, 1, 10, 0, 0, tzinfo=timezone.utc)
    assert _upload(client, user["id"], "komoot.gpx", _long_gpx_bytes(start=start)).status_code == 201

    anders = _long_gpx_bytes(duration_s=1800, step_s=5, start=start)
    zweiter = _upload(client, user["id"], "bsc300t.gpx", anders)
    assert zweiter.status_code == 409
    assert "gleiche Startzeit" in zweiter.json()["detail"]["message"]
    assert len(client.get("/me/rides").json()) == 1


def test_verschiedene_fahrten_bleiben_erlaubt(client):
    """Der Schutz darf echte Fahrten nicht blockieren."""
    user = _create_user(client)
    erste = datetime(2026, 7, 1, 10, 0, 0, tzinfo=timezone.utc)
    zweite = datetime(2026, 7, 2, 10, 0, 0, tzinfo=timezone.utc)
    assert _upload(client, user["id"], "mo.gpx", _long_gpx_bytes(start=erste)).status_code == 201
    assert _upload(client, user["id"], "di.gpx", _long_gpx_bytes(start=zweite)).status_code == 201
    assert len(client.get("/me/rides").json()) == 2


def test_dubletten_gelten_pro_nutzer(app):
    """Zwei Menschen duerfen dieselbe Tour fahren — der Schutz ist persoenlich.

    Seit Ownership (b) ist eine Sitzung = ein Nutzer; die zwei Menschen brauchen
    also zwei Clients (eigener Cookie-Jar) auf derselben DB."""
    with TestClient(app) as client_a, TestClient(app) as client_b:
        user_a = _create_user(client_a)
        user_b = _create_user(client_b)
        data = _long_gpx_bytes()
        assert _upload(client_a, user_a["id"], "tour.gpx", data).status_code == 201
        assert _upload(client_b, user_b["id"], "tour.gpx", data).status_code == 201


# --- Erkundungs-Quests (§10 Typ 4) --------------------------------------------------


def _gravel_ways():
    """Ein Schotterweg entlang der synthetischen Nordfahrt (lat 52.0..52.075, lon 13.0)."""
    line = tuple((52.0 + i * 0.0005, 13.0) for i in range(151))
    return [SurfaceWay(points=line, surface=Surface.GRAVEL_COMPACTED)]


def _upload_osm(client, user_id: int, filename: str, data: bytes):
    return client.post(
        "/me/rides",
        params={"use_osm": "true"},
        files={"file": (filename, data, "application/octet-stream")},
    )


def test_osm_ausfall_bricht_den_upload_nicht_ab(client, monkeypatch):
    """OSM best-effort (§21): faellt Overpass aus (Timeout/429/Netzfehler), wird
    die Fahrt trotzdem verbucht — ohne Belag/Erkundung statt gar nicht. Genau der
    „stille Abriss", den der langsame Pi-Abgleich sonst verursacht."""

    def _boom(points, cache_dir):
        raise TimeoutError("Overpass antwortet nicht")

    monkeypatch.setattr("saddlequest.api.services.extern.fetch_ways", _boom)
    user = _create_user(client)
    resp = _upload_osm(client, user["id"], "training.gpx", _long_gpx_bytes())
    assert resp.status_code == 201
    ride = resp.json()
    # Kein Belag, keine Erkundung — aber die Fahrt selbst ist da.
    assert ride["surface_shares"] == {}
    assert ride["new_gravel_m"] is None
    assert ride["distance_m"] > 0
    assert ride["top_speed_mps"] is not None


def test_erkundungs_quest_erst_nach_der_aufnahmepruefung(client):
    """Waehrend der Aufnahmepruefung gibt es GENAU EINEN Auftrag (§7).

    Bis zum 16.07.2026 war Terra incognita „immer offen" (§10 Typ 4) und stand
    schon am ersten Tag neben der Aufnahmepruefung. Nils stolperte als echter
    Neu-Nutzer darueber: zwei Quests am Tag eins verwaessern den Einstieg.
    Entschieden, sie bis zur Einstufung zu verbergen — die Quest selbst bleibt
    leistungsunabhaengig, nur ihr Auftritt wartet.
    """
    _create_user(client)
    quests = client.get("/me/quests/today").json()
    assert quests["daily"]["quest_type"] == "onboarding"
    assert quests["exploration"] is None  # genau ein Auftrag
    assert quests["weekly"] is None


def test_erkundungs_quest_nach_der_einstufung_offen(client):
    """Danach ist sie da — und bleibt leistungsunabhaengig (§10 Typ 4)."""
    user = _create_user(client)
    _pass_onboarding(client, user["id"])
    quests = client.get("/me/quests/today").json()
    exploration = quests["exploration"]
    assert exploration["quest"]["quest_type"] == "exploration"
    assert exploration["explored_cell_count"] == 0  # ohne OSM-Abgleich nichts entdeckt
    assert exploration["last_new_gravel_m"] is None
    assert exploration["completed"] is False


def test_ohne_osm_kein_neuer_schotter(client):
    # use_osm=false → Untergrund nicht verifizierbar → new_gravel_m bleibt null.
    user = _create_user(client)
    ride = _upload(client, user["id"], "training.gpx", _long_gpx_bytes()).json()
    assert ride["new_gravel_m"] is None


def test_neuer_schotter_wird_gezaehlt_und_in_der_historie_gemerkt(client, monkeypatch):
    monkeypatch.setattr(
        "saddlequest.api.services.extern.fetch_ways", lambda points, cache_dir: _gravel_ways()
    )
    user = _create_user(client)
    # Der Erkundungs-Status haengt am Quest-Endpoint und damit an der
    # Einstufung (§7) — Pruefung also zuerst. Diese Fahrten laufen ohne
    # OSM-Abgleich und tragen darum nichts zur Historie bei.
    _pass_onboarding(client, user["id"])

    first = _upload_osm(client, user["id"], "schotter.gpx", _long_gpx_bytes()).json()
    assert first["new_gravel_m"] > 300  # ~8 km Schotter, klar über der Schwelle
    assert first["surface_shares"].get("gravel_compacted", 0) > 0.9

    # Zweite Fahrt über exakt dieselbe Straße, anderer Tag: die Historie greift,
    # nichts Neues. (Dieselbe Datei nochmal waere eine Dublette, §15.1 — hier
    # geht es um dieselbe STRECKE, nicht dieselbe Fahrt.)
    second = _upload_osm(
        client,
        user["id"],
        "nochmal.gpx",
        _long_gpx_bytes(start=datetime(2026, 7, 2, 10, 0, 0, tzinfo=timezone.utc)),
    ).json()
    assert second["new_gravel_m"] == 0.0

    # Der Quest-Endpoint spiegelt Historie + letzten Fund.
    exploration = client.get("/me/quests/today").json()["exploration"]
    assert exploration["explored_cell_count"] > 0
    assert exploration["last_new_gravel_m"] == 0.0  # letzte Fahrt fand nichts Neues
    assert exploration["completed"] is False


def test_nachgereichte_aeltere_fahrt_bekommt_ihr_neuland(client, monkeypatch):
    """Regression (16.07.2026, an Nils' echten Daten gefunden).

    Er lud seine Mai-Fahrt ZULETZT hoch, nach den Juni-Fahrten — und sie bekam
    nur 922 m Neuland statt ihres vollen Anteils: Die spaeter hochgeladenen,
    aber frueher gefahrenen Juni-Touren hatten das Terrain schon beansprucht.
    Dieselben Fahrten ergaben je nach Upload-Reihenfolge verschiedene
    Ergebnisse; das bricht §3 („ehrlicher Spiegel"). Entdeckt hat, wer zuerst
    GEFAHREN ist — nicht, wer zuerst hochgeladen hat.
    """
    monkeypatch.setattr(
        "saddlequest.api.services.extern.fetch_ways", lambda points, cache_dir: _gravel_ways()
    )
    user = _create_user(client)
    mai = datetime(2026, 5, 20, 10, 0, 0, tzinfo=timezone.utc)
    juni = datetime(2026, 6, 4, 10, 0, 0, tzinfo=timezone.utc)

    # Verkehrte Reihenfolge: die spaetere Fahrt zuerst hochgeladen.
    juni_ride = _upload_osm(client, user["id"], "juni.gpx", _long_gpx_bytes(start=juni)).json()
    assert juni_ride["new_gravel_m"] > 300  # zu diesem Zeitpunkt alles neu

    mai_ride = _upload_osm(client, user["id"], "mai.gpx", _long_gpx_bytes(start=mai)).json()
    # Die Mai-Fahrt war ZUERST da — ihr gehoert das Neuland, obwohl sie zuletzt
    # hochgeladen wurde.
    assert mai_ride["new_gravel_m"] > 300

    # Und die Juni-Fahrt wird RUECKWIRKEND korrigiert: dieselbe Strasse, nur
    # eben nicht mehr als Erster. Genau das konnte die alte Rechnung nicht.
    per_id = {r["id"]: r for r in client.get("/me/rides").json()}
    assert per_id[mai_ride["id"]]["new_gravel_m"] > 300
    assert per_id[juni_ride["id"]]["new_gravel_m"] == 0.0


# --- Nicht-Rad wird abgelehnt (§3 „ehrlicher Spiegel") -------------------------


def _langsam_gpx_bytes(
    duration_s: int = 2040,
    step_s: int = 10,
    speed_mps: float = 1.4,
    trk_type: str | None = None,
    start: datetime | None = None,
) -> bytes:
    """Wanderung: 34 Minuten bei ~5 km/h — genau der Fall, der als Fahrt durchkam.

    `trk_type` setzt <trk><type> (Komoot-Sportart); None laesst es weg und
    zwingt damit den Tempo-Riegel, allein zu entscheiden.
    """
    t0 = start or datetime(2026, 7, 1, 10, 0, 0, tzinfo=timezone.utc)
    step_deg = speed_mps * step_s / 111_320.0
    trkpts = []
    for i in range(duration_s // step_s + 1):
        lat = 52.0 + i * step_deg
        stamp = (t0 + timedelta(seconds=i * step_s)).strftime("%Y-%m-%dT%H:%M:%SZ")
        trkpts.append(
            f'<trkpt lat="{lat:.6f}" lon="13.0"><ele>30.0</ele><time>{stamp}</time></trkpt>'
        )
    typ = f"<type>{trk_type}</type>" if trk_type else ""
    gpx = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<gpx version="1.1" creator="test" xmlns="http://www.topografix.com/GPX/1/1">'
        f"<trk><name>Wanderung</name>{typ}<trkseg>{''.join(trkpts)}</trkseg></trk></gpx>"
    )
    return gpx.encode("utf-8")


def test_deklarierte_wanderung_wird_abgelehnt(client):
    user = _create_user(client)
    response = _upload(client, user["id"], "wanderung.gpx", _langsam_gpx_bytes(trk_type="hike"))
    # 422, nicht 409: die Datei ist neu und wohlgeformt, nur inhaltlich falsch.
    assert response.status_code == 422
    assert "hike" in response.json()["detail"]["message"]


def test_wanderung_ohne_sportart_wird_am_tempo_erkannt(client):
    # Die Luecke des offenen Vokabulars: GPX ohne <type>. Nur die Physik bleibt.
    user = _create_user(client)
    response = _upload(client, user["id"], "wanderung.gpx", _langsam_gpx_bytes())
    assert response.status_code == 422
    assert "km/h" in response.json()["detail"]["message"]


def test_abgelehnte_wanderung_wird_gar_nicht_verbucht(client):
    # Der eigentliche Bug: Die Wanderung bestand eine der drei Pruefungsrunden
    # (§7) — 34 Minuten reichen fuers 20-Min-Fenster, also lieferte sie einen
    # best_20min_w und galt als qualifiziert. Jetzt existiert sie erst gar nicht.
    user = _create_user(client)
    _upload(client, user["id"], "wanderung.gpx", _langsam_gpx_bytes(trk_type="hike"))
    assert client.get("/me/rides").json() == []
    assert client.get("/me/status").json()["ride_count"] == 0


def test_wanderung_verbrennt_kein_neuland(client, monkeypatch):
    # §10 Typ 4: Zu Fuss begangene Zellen wuerden dauerhaft in
    # user.explored_cells landen — auch fuer spaetere echte Fahrten. Die
    # Ablehnung muss VOR jeder Nebenwirkung greifen, nicht erst danach.
    monkeypatch.setattr(
        "saddlequest.api.services.extern.fetch_ways", lambda points, cache_dir: _gravel_ways()
    )
    user = _create_user(client)
    antwort = client.post(
        "/me/rides",
        params={"use_osm": "true"},
        files={
            "file": (
                "wanderung.gpx",
                _langsam_gpx_bytes(trk_type="hike"),
                "application/octet-stream",
            )
        },
    )
    assert antwort.status_code == 422
    # Danach eine echte Fahrt auf demselben Terrain: Sie muss das Neuland
    # bekommen — die Wanderung darf es ihr nicht weggenommen haben.
    fahrt = _upload_osm(client, user["id"], "echt.gpx", _long_gpx_bytes()).json()
    assert fahrt["new_gravel_m"] > 300


def test_echte_fahrt_behaelt_ihre_sportart(client):
    user = _create_user(client)
    daten = _long_gpx_bytes().replace(
        b"<trk><name>Synthetik</name>", b"<trk><name>Synthetik</name><type>racebike</type>"
    )
    ride = _upload(client, user["id"], "tour.gpx", daten).json()
    assert ride["sport"] == "racebike"


def test_fahrt_ohne_sportart_kommt_durch(client):
    # Unbekannt/keine Angabe + plausibles Tempo -> annehmen, sport bleibt null.
    user = _create_user(client)
    ride = _upload(client, user["id"], "tour.gpx", _long_gpx_bytes()).json()
    assert ride["sport"] is None


def test_zu_grosse_datei_wird_abgelehnt(client, monkeypatch):
    # Grenze heruntergesetzt statt 16 MB durch den TestClient zu schieben: Die
    # Mechanik ist dieselbe, der echte Wert ist in api/routes/rides.py hergeleitet.
    monkeypatch.setattr("saddlequest.api.routes.rides.MAX_UPLOAD_BYTES", 1024)
    user = _create_user(client)
    response = _upload(client, user["id"], "riesig.gpx", b"x" * 2048)
    assert response.status_code == 413


def test_datei_an_der_groessengrenze_kommt_durch(client, monkeypatch):
    monkeypatch.setattr("saddlequest.api.routes.rides.MAX_UPLOAD_BYTES", len(_long_gpx_bytes()))
    user = _create_user(client)
    assert _upload(client, user["id"], "gerade_so.gpx", _long_gpx_bytes()).status_code == 201


def test_groessengrenze_ist_gesetzt():
    # Haelt den Wert an die Herleitung: ~20x RAM-Verstaerkung beim Parsen, 1 GB
    # auf dem Pi. Muss zu client_max_body_size in frontend/nginx.conf passen.
    assert MAX_UPLOAD_BYTES == 16 * 1024 * 1024


# --- Fokus (§12): Wunsch, nicht Messung ----------------------------------------


def test_fokus_beim_anlegen_moeglich(client):
    # Der Wunsch ist da, bevor die erste Fahrt hochgeladen ist.
    user = _register(client, focus="rouleur")
    assert user["focus"] == "rouleur"


def test_fokus_beim_anlegen_optional(client):
    # Niemand muss sich festlegen, um anzufangen — ohne focus-Feld.
    user = _register(client)
    assert user["focus"] is None


def test_unbekannter_fokus_beim_anlegen_abgelehnt(client):
    antwort = client.post(
        "/auth/register",
        json={
            **NILS,
            "email": "f@example.com",
            "username": "fuser",
            "password": "geheim-passwort",
            "focus": "grundausdauer",
        },
    )
    assert antwort.status_code == 422


def test_frischer_account_bekommt_keinen_vorschlag(client):
    # Nichts beobachtet -> nichts vorschlagen. Kein Raten (§3).
    _create_user(client)
    status = client.get("/me/status").json()
    assert status["focus"] is None
    assert status["suggested_focus"] is None


def test_vorschlag_folgt_den_fahrten(client):
    # Flache, gleichmaessige Synthetik-Runde: die Arbeit landet ueberwiegend im
    # Rouleur-Tree — also schlaegt die App genau den vor.
    user = _create_user(client)
    _upload(client, user["id"], "flach.gpx", _long_gpx_bytes())
    status = client.get("/me/status").json()
    assert status["suggested_focus"] == "rouleur"
    assert status["focus"] is None  # Der Vorschlag SETZT nichts.


def test_vorschlag_ueberstimmt_nicht_den_wunsch(client):
    # Wer Bergziege werden will, bleibt Bergziege — auch wenn er flach faehrt.
    user = _create_user(client)
    _upload(client, user["id"], "flach.gpx", _long_gpx_bytes())
    client.patch("/me/focus", json={"focus": "climber"})
    status = client.get("/me/status").json()
    assert status["focus"] == "climber"
    assert status["suggested_focus"] == "rouleur"  # Beobachtung bleibt ehrlich


# --- Verlauf (§3/§5): der Spiegel als Zeitreihe --------------------------------


def test_verlauf_ohne_fahrten_ist_leer(client):
    _create_user(client)
    antwort = client.get("/me/history")
    assert antwort.status_code == 200
    assert antwort.json()["points"] == []


def test_verlauf_default_ist_monate(client):
    _create_user(client)
    daten = client.get("/me/history").json()
    assert daten["span"] == "months"
    assert daten["bucket"] == "week"  # Monate werden wochenweise verdichtet


@pytest.mark.parametrize(
    ("span", "bucket"), [("weeks", "day"), ("months", "week"), ("years", "month")]
)
def test_verdichtung_haengt_am_zeitfenster(client, span, bucket):
    _create_user(client)
    daten = client.get("/me/history", params={"span": span}).json()
    assert daten["bucket"] == bucket


def test_unbekanntes_zeitfenster_abgelehnt(client):
    _create_user(client)
    assert client.get("/me/history", params={"span": "dekaden"}).status_code == 422


def test_verlauf_traegt_die_kennzahlen(client):
    heute = datetime.now(timezone.utc).replace(hour=10, minute=0, second=0, microsecond=0)
    user = _create_user(client)
    _upload(client, user["id"], "heute.gpx", _long_gpx_bytes(start=heute))

    punkte = client.get("/me/history", params={"span": "weeks"}).json()["points"]
    letzter = punkte[-1]
    assert letzter["ride_count"] == 1
    assert letzter["load"] > 0
    assert letzter["distance_m"] > 0
    assert letzter["fitness"] > 0
    assert letzter["best_20min_w"] is not None  # 25-Min-Fahrt
    assert sum(letzter["skills"].values()) > 0


def test_verlauf_zeigt_detraining_statt_ewiger_form(client):
    # Der Kern der Jahresansicht: Wer aufhoert, sieht fallen. Die Kurve laeuft
    # bis heute, nicht bis zur letzten Fahrt (§3 „auch Rueckschlaege").
    lange_her = datetime.now(timezone.utc) - timedelta(days=120)
    user = _create_user(client)
    _upload(client, user["id"], "alt.gpx", _long_gpx_bytes(start=lange_her))

    punkte = client.get("/me/history", params={"span": "years"}).json()["points"]
    assert len(punkte) >= 4  # vier Monatspunkte statt eines einzigen
    assert punkte[-1]["ride_count"] == 0
    assert punkte[-1]["fitness"] < punkte[0]["fitness"]


def test_pausen_bleiben_sichtbar(client):
    # Eine Luecke gehoert zur Wahrheit — die Kurve darf sie nicht wegkuerzen.
    heute = datetime.now(timezone.utc).replace(hour=10, minute=0, second=0, microsecond=0)
    user = _create_user(client)
    _upload(client, user["id"], "a.gpx", _long_gpx_bytes(start=heute - timedelta(days=30)))
    _upload(client, user["id"], "b.gpx", _long_gpx_bytes(start=heute))

    punkte = client.get("/me/history", params={"span": "weeks"}).json()["points"]
    assert len(punkte) == 31
    assert sum(1 for p in punkte if p["ride_count"] == 0) == 29


def test_fokus_aendert_die_aufnahmepruefung_nicht(client):
    # §7: Die Pruefungs-Quest ist fix, damit die Einstufung vergleichbar bleibt.
    # Der Fokus wird gespeichert, wirkt aber erst danach — die UI muss das sagen.
    _register(client, focus="climber")
    quest = client.get("/me/quests/today").json()["daily"]
    assert quest["quest_type"] == "onboarding"


# --- Fahrt-Zeitreihe / Track (§3): Karte + Kurven -------------------------------


def test_upload_speichert_track_fuer_die_karte(client):
    # Schritt (d): Ab jetzt wird die verdichtete Zeitreihe gespeichert, statt die
    # Punkte nach dem Upload zu verwerfen — sonst gaebe es keine Route zu zeigen.
    user = _create_user(client)
    ride = _upload(client, user["id"], "tour.gpx", _long_gpx_bytes()).json()

    track = client.get(f"/me/rides/{ride['id']}/track").json()
    assert track["available"] is True
    assert track["point_count"] > 0
    # Parallele Arrays gleich lang — die x-Achse (t) darf nie verrutschen.
    n = track["point_count"]
    assert len(track["t"]) == n
    assert len(track["lat"]) == n
    assert len(track["lon"]) == n
    assert len(track["speed"]) == n
    # Die synthetische Fahrt faehrt nach Norden bei lon=13.0.
    assert track["lat"][0] == pytest.approx(52.0, abs=1e-4)
    assert track["lon"][0] == pytest.approx(13.0, abs=1e-4)
    # Hoehendaten sind da (die GPX traegt <ele>); Watt auch, denn die
    # Physik-Schaetzung ist ehrlich (kein E-Bike, §8).
    assert track["ele"] is not None
    assert track["power"] is not None


def test_track_ohne_hoehe_laesst_den_kanal_weg(client):
    # Eine Fahrt ganz ohne Hoehendaten darf keine Hoehen erfinden (§3).
    user = _create_user(client)
    ohne_ele = _long_gpx_bytes().replace(b"<ele>30.0</ele>", b"")
    ride = _upload(client, user["id"], "flach.gpx", ohne_ele).json()
    track = client.get(f"/me/rides/{ride['id']}/track").json()
    assert track["available"] is True
    assert track["ele"] is None


def test_track_mit_powermeter_traegt_watt(client):
    user = _create_user(client)
    ride = _upload(client, user["id"], "power.gpx", _power_gpx_bytes(watts=200)).json()
    track = client.get(f"/me/rides/{ride['id']}/track").json()
    assert track["power"] is not None
    # Gemessene 200 W stehen irgendwo (nicht der 0-W-Startpunkt).
    assert max(w for w in track["power"] if w is not None) == pytest.approx(200, abs=1)


def test_track_unbekannte_fahrt_ist_404(client):
    _create_user(client)
    assert client.get("/me/rides/999/track").status_code == 404


def test_track_fremde_fahrt_ist_404(app):
    # 404 statt 403: verraet nicht, welche ride-ids existieren (§15). Zwei Nutzer
    # = zwei Sitzungen = zwei Clients auf derselben DB.
    with TestClient(app) as client_a, TestClient(app) as client_b:
        user_a = _create_user(client_a)
        ride = _upload(client_a, user_a["id"], "tour.gpx", _long_gpx_bytes()).json()
        _create_user(client_b)
        assert client_b.get(f"/me/rides/{ride['id']}/track").status_code == 404


def test_track_verlangt_anmeldung(client):
    # Wie alle /me/*-Routen: ohne Sitzung 401 (Ownership b/c).
    client.post("/auth/logout")
    assert client.get("/me/rides/1/track").status_code == 401


def test_konto_loeschen_entfernt_den_track(app):
    # ride_tracks haengt per delete-orphan an der Fahrt; Konto-Loeschung raeumt
    # Fahrten explizit ab (routes.auth.delete_account) — der Track muss mitgehen.
    from saddlequest.db.models import RideTrack

    with TestClient(app) as client:
        user = _create_user(client)
        ride = _upload(client, user["id"], "tour.gpx", _long_gpx_bytes()).json()
        assert client.get(f"/me/rides/{ride['id']}/track").json()["available"] is True
        assert client.delete("/auth/me").status_code == 204

    # Direkt in der DB nachsehen: keine verwaisten ride_tracks-Zeilen.
    with app.state.session_factory() as session:
        assert session.query(RideTrack).count() == 0


# --- Kachel-Proxy (§15): Karte über die eigene Origin ---------------------------


def test_kachel_wird_ueber_den_proxy_geliefert(client, monkeypatch):
    # §15: Der Browser holt die Kachel vom eigenen Server, nicht direkt von OSM.
    # Der Netzabruf ist gemockt (adapters/tiles hat eigene Tests).
    monkeypatch.setattr("saddlequest.api.routes.explore.fetch_tile", lambda z, x, y, cache: b"PNGBYTES")
    _create_user(client)
    antwort = client.get("/tiles/14/8800/5370.png")
    assert antwort.status_code == 200
    assert antwort.headers["content-type"] == "image/png"
    assert antwort.content == b"PNGBYTES"
    assert "max-age" in antwort.headers.get("cache-control", "")


def test_kachel_ungueltige_koordinaten_400(client):
    _create_user(client)
    # Zoom 30 liegt über MAX_TILE_ZOOM -> vor jedem Netz-Call abgewiesen.
    assert client.get("/tiles/30/0/0.png").status_code == 400


def test_kachel_verlangt_anmeldung(client):
    # Kein offener Proxy: ohne Sitzung 401 (sonst fremde Weiterleitung möglich).
    assert client.get("/tiles/14/8800/5370.png").status_code == 401


# --- POI-Erkundung / Entdecker-Karte (§10.1) --------------------------------

# POIs innerhalb EINER 0.1°-Kachel um (52.50, 13.40), damit genau ein
# (gemockter) Overpass-Aufruf nötig ist — kein Netz im Test.
_FAKE_POIS = [
    PoiCandidate(osm_ref="node/1", category="viewpoint", name="Turmblick",
                 latitude_deg=52.505, longitude_deg=13.405),
    PoiCandidate(osm_ref="node/2", category="castle", name="Burg Test",
                 latitude_deg=52.506, longitude_deg=13.406),
]

_BBOX = {"south": 52.50, "west": 13.40, "north": 52.51, "east": 13.41}


@pytest.fixture()
def fake_overpass_pois(monkeypatch):
    """Ersetzt den Overpass-Abruf durch feste POIs — die Verdrahtung zählt, nicht das Netz."""
    monkeypatch.setattr(services.extern, "fetch_pois", lambda *a, **k: list(_FAKE_POIS))


def _poi_ids(client) -> dict[str, int]:
    """Kategorie -> POI-id aus der Viewport-Antwort."""
    resp = client.get("/me/pois", params=_BBOX)
    assert resp.status_code == 200, resp.text
    return {p["category"]: p["id"] for p in resp.json()}


def test_viewport_seedet_und_maskiert_namen(client, fake_overpass_pois):
    _register(client)
    resp = client.get("/me/pois", params=_BBOX)
    assert resp.status_code == 200, resp.text
    pois = resp.json()
    assert len(pois) == 2
    for poi in pois:
        assert poi["discovered"] is False
        assert poi["source"] == "osm"
        # Fog of War: unentdeckt -> kein Name.
        assert poi["name"] is None


def test_ungueltiger_ausschnitt_422(client, fake_overpass_pois):
    _register(client)
    bad = {"south": 52.6, "west": 13.4, "north": 52.5, "east": 13.5}  # Nord < Süd
    assert client.get("/me/pois", params=bad).status_code == 422


def test_live_checkin_entdeckt_und_enthuellt(client, fake_overpass_pois):
    _register(client)
    poi_id = _poi_ids(client)["viewpoint"]
    resp = client.post(
        f"/me/pois/{poi_id}/discover",
        data={"lat": 52.505, "lon": 13.405, "accuracy": 10},
        files={"photo": ("trophy.jpg", b"\xff\xd8\xff\xe0-jpeg-bytes", "image/jpeg")},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["within"] is True
    assert body["reason"] == "ok"
    assert body["poi"]["discovered"] is True
    assert body["poi"]["name"] == "Turmblick"  # jetzt enthüllt
    assert body["poi"]["has_photo"] is True

    # Danach in der Viewport-Liste als entdeckt (mit Namen) geführt.
    again = {p["id"]: p for p in client.get("/me/pois", params=_BBOX).json()}
    assert again[poi_id]["discovered"] is True
    assert again[poi_id]["name"] == "Turmblick"

    # Foto ist abrufbar.
    photo = client.get(f"/me/pois/{poi_id}/photo")
    assert photo.status_code == 200
    assert photo.content.startswith(b"\xff\xd8\xff")


def test_live_checkin_zu_weit_weg(client, fake_overpass_pois):
    _register(client)
    poi_id = _poi_ids(client)["viewpoint"]
    resp = client.post(
        f"/me/pois/{poi_id}/discover",
        data={"lat": 52.90, "lon": 13.90, "accuracy": 8},  # ~40 km entfernt
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["within"] is False
    assert body["reason"] == "too_far"
    assert body["distance_m"] > 1000
    # Nicht entdeckt -> Name bleibt maskiert.
    assert body["poi"]["name"] is None


def test_live_checkin_zweimal_ist_already(client, fake_overpass_pois):
    _register(client)
    poi_id = _poi_ids(client)["castle"]
    first = client.post(
        f"/me/pois/{poi_id}/discover", data={"lat": 52.506, "lon": 13.406, "accuracy": 5}
    )
    assert first.json()["reason"] == "ok"
    second = client.post(
        f"/me/pois/{poi_id}/discover", data={"lat": 52.506, "lon": 13.406, "accuracy": 5}
    )
    assert second.status_code == 200
    assert second.json()["reason"] == "already"
    assert second.json()["within"] is True


def test_discover_unbekannter_poi_404(client):
    _register(client)
    resp = client.post(
        "/me/pois/999999/discover", data={"lat": 52.5, "lon": 13.4, "accuracy": 5}
    )
    assert resp.status_code == 404


def test_eigenen_poi_anlegen(client):
    _register(client)
    resp = client.post(
        "/me/pois",
        json={"category": "custom", "name": "Meine Bank am Fluss",
              "latitude_deg": 52.52, "longitude_deg": 13.41},
    )
    assert resp.status_code == 201, resp.text
    poi = resp.json()
    assert poi["source"] == "custom"
    assert poi["discovered"] is False
    # Eigener Punkt: Name sofort sichtbar (kein Fog of War fürs selbst Angelegte).
    assert poi["name"] == "Meine Bank am Fluss"


def test_pois_verlangen_anmeldung(client):
    assert client.get("/me/pois", params=_BBOX).status_code == 401


def test_konto_loeschen_entfernt_poi_entdeckungen(app, monkeypatch):
    # poi_discoveries haengt am Nutzer (ondelete CASCADE greift auf SQLite nicht) —
    # delete_account raeumt sie explizit ab. Eigene POIs bleiben global bestehen,
    # nur der Melder-Verweis wird auf NULL gesetzt.
    from saddlequest.db.models import Poi, PoiDiscovery

    monkeypatch.setattr(services.extern, "fetch_pois", lambda *a, **k: list(_FAKE_POIS))
    with TestClient(app) as client:
        _register(client)
        poi_id = _poi_ids(client)["viewpoint"]
        client.post(
            "/me/pois",
            json={"category": "custom", "name": "Eigen", "latitude_deg": 52.52,
                  "longitude_deg": 13.41},
        )
        assert client.post(
            f"/me/pois/{poi_id}/discover",
            data={"lat": 52.505, "lon": 13.405, "accuracy": 10},
        ).json()["reason"] == "ok"
        assert client.delete("/auth/me").status_code == 204

    with app.state.session_factory() as session:
        assert session.query(PoiDiscovery).count() == 0
        customs = session.query(Poi).filter(Poi.source == "custom").all()
        assert len(customs) == 1  # der eigene Punkt bleibt
        assert customs[0].created_by_user_id is None  # Melder gelöst


# --- Erkundungs-Felder / graue Karte (§10.1) --------------------------------
# Felder deckt man NUR durch echtes Fahren auf (Fahrt-Upload) — es gibt bewusst
# kein Live-„Feld aufdecken" (das waere gegen §3, kein Cheese).


def test_upload_deckt_felder_auf_und_bbox_grenzt_ein(client):
    user = _create_user(client)
    resp = _upload(client, user["id"], "tour.gpx", _long_gpx_bytes())
    assert resp.status_code == 201, resp.text
    # Der Synthetik-Track laeuft bei lon 13.0 von lat 52.0 nach Norden → Felder da.
    nah = client.get(
        "/me/areas", params={"south": 51.99, "west": 12.99, "north": 52.10, "east": 13.01}
    )
    assert nah.status_code == 200
    assert nah.json()["zoom"] == 14
    assert len(nah.json()["tiles"]) > 0
    # `total` = Gesamtzahl aufgedeckter Felder, mind. so viele wie im Ausschnitt.
    gesamt = nah.json()["total"]
    assert gesamt >= len(nah.json()["tiles"]) > 0
    # Weit weg (Muenchen) → im Ausschnitt kein Feld, aber `total` bleibt gleich
    # (es ist bbox-UNABHÄNGIG — genau das zeigt die Karte im Titel).
    weit = client.get(
        "/me/areas", params={"south": 48.0, "west": 11.0, "north": 48.1, "east": 11.1}
    )
    assert weit.json()["tiles"] == []
    assert weit.json()["total"] == gesamt


def test_ungueltiger_area_ausschnitt_422(client):
    _register(client)
    bad = {"south": 52.6, "west": 13.4, "north": 52.5, "east": 13.5}  # Nord < Sued
    assert client.get("/me/areas", params=bad).status_code == 422


def test_kein_live_feld_endpoint(client):
    # Der fruehere Live-„Feld aufdecken"-Endpoint ist entfernt: Felder gibt es
    # ausschliesslich uebers Fahren.
    _register(client)
    assert client.post("/me/areas/explore", json={"lat": 52.5, "lon": 13.4}).status_code in (404, 405)


def test_areas_verlangen_anmeldung(client):
    box = {"south": 52.5, "west": 13.4, "north": 52.6, "east": 13.5}
    assert client.get("/me/areas", params=box).status_code == 401


# --- Wetter beim Upload (§11, Achievements) ---------------------------------


def test_upload_holt_wetter_wenn_aktiviert(client, app, monkeypatch):
    from datetime import datetime as _dt

    from saddlequest.core.weather import HourWeather
    from saddlequest.db.models import Ride

    # Regen-Stunde (Code 63) fuer die Stunde der Synthetik-Fahrt (10:00 UTC) —
    # kein Netz.
    monkeypatch.setattr(
        services.extern,
        "fetch_weather",
        lambda *a, **k: {_dt(2026, 7, 1, 10, 0): HourWeather(63, 9.0, 4.0, 200.0, 1.5)},
    )
    user = _create_user(client)
    resp = client.post(
        "/me/rides",
        params={"use_osm": "false", "use_weather": "true"},
        files={"file": ("regen.gpx", _long_gpx_bytes(), "application/octet-stream")},
    )
    assert resp.status_code == 201, resp.text
    with app.state.session_factory() as session:
        ride = session.query(Ride).filter(Ride.user_id == user["id"]).first()
        assert ride is not None
        assert ride.weather.get("rain_m", 0) > 0


def test_upload_ohne_wetter_flag_bleibt_leer(client, app):
    # Default use_weather=false → kein Netzabruf, leeres Wetter (Offline-Garantie).
    from saddlequest.db.models import Ride

    user = _create_user(client)
    assert _upload(client, user["id"], "tour.gpx", _long_gpx_bytes()).status_code == 201
    with app.state.session_factory() as session:
        ride = session.query(Ride).filter(Ride.user_id == user["id"]).first()
        assert ride.weather == {}


# --- Achievements / Abzeichen (§11) -----------------------------------------


def test_achievements_katalog_fuer_frischen_nutzer(client):
    _register(client)
    r = client.get("/me/achievements")
    assert r.status_code == 200
    data = r.json()
    assert len(data) >= 13
    ids = {a["id"] for a in data}
    assert {"rain", "snow", "sun", "headwind", "distance", "fields", "pois", "night"} <= ids
    for a in data:
        assert a["tier"] is None  # frischer Nutzer: nichts erreicht
        assert len(a["thresholds"]) == 5
        assert a["next_threshold"] == a["thresholds"][0]


def test_achievements_spiegeln_gefahrene_strecke(client):
    user = _create_user(client)
    assert _upload(client, user["id"], "tour.gpx", _long_gpx_bytes()).status_code == 201
    data = {a["id"]: a for a in client.get("/me/achievements").json()}
    assert data["distance"]["value"] > 0  # Strecke wird gezaehlt


def test_achievements_verlangen_anmeldung(client):
    assert client.get("/me/achievements").status_code == 401


def test_wetter_backfill_fuellt_alte_fahrten(client, app, monkeypatch):
    from datetime import datetime as _dt

    from saddlequest.core.weather import HourWeather

    user = _create_user(client)
    # Fahrt OHNE Wetter hochladen (Default use_weather=false).
    assert _upload(client, user["id"], "tour.gpx", _long_gpx_bytes()).status_code == 201
    before = {a["id"]: a for a in client.get("/me/achievements").json()}
    assert before["sun"]["value"] == 0

    # Backfill mit klarem Wetter (Code 0) fuer die Fahrt-Stunde (10:00 UTC).
    monkeypatch.setattr(
        services.extern,
        "fetch_weather",
        lambda *a, **k: {_dt(2026, 7, 1, 10, 0): HourWeather(0, 20.0, 2.0, 180.0)},
    )
    r = client.post("/me/achievements/backfill-weather")
    assert r.status_code == 200, r.text
    assert r.json()["updated"] >= 1

    after = {a["id"]: a for a in client.get("/me/achievements").json()}
    assert after["sun"]["value"] > 0  # Sonnenanbeter zaehlt jetzt

    # Zweiter Lauf berechnet neu (kein Ueberspringen), Ergebnis bleibt stabil.
    again = client.post("/me/achievements/backfill-weather")
    assert again.status_code == 200
    after2 = {a["id"]: a for a in client.get("/me/achievements").json()}
    assert after2["sun"]["value"] == after["sun"]["value"]


def test_backfill_verlangt_anmeldung(client):
    assert client.post("/me/achievements/backfill-weather").status_code == 401


# --- Radwetter-Vorhersage (§9/§11) ------------------------------------------


def test_radwetter_forecast_bewertet_tage(client, monkeypatch):
    from datetime import date as _d

    from saddlequest.core.weather import DailyForecast

    monkeypatch.setattr(
        services.extern,
        "fetch_forecast",
        lambda *a, **k: [
            DailyForecast(_d(2026, 7, 1), 1, 22.0, 12.0, 0.0, 3.0),  # trocken, mild
            DailyForecast(_d(2026, 7, 2), 63, 15.0, 10.0, 12.0, 5.0),  # 12 mm Regen
        ],
    )
    user = _create_user(client)
    # Upload erzeugt einen Track → der Server kennt das Fahrgebiet.
    assert _upload(client, user["id"], "tour.gpx", _long_gpx_bytes()).status_code == 201
    r = client.get("/me/weather/forecast", params={"days": 2})
    assert r.status_code == 200, r.text
    data = r.json()
    assert len(data) == 2
    assert data[0]["rating"] == "good"
    assert data[1]["rating"] == "bad"
    assert data[1]["precip_mm"] == 12.0


def test_radwetter_ohne_fahrt_ist_leer(client):
    _register(client)  # keine Fahrt → kein Fahrgebiet
    assert client.get("/me/weather/forecast").json() == []


def test_radwetter_folgt_dem_gps_standort(client, monkeypatch):
    from datetime import date as _d

    from saddlequest.core.weather import DailyForecast

    monkeypatch.setattr(
        services.extern,
        "fetch_forecast",
        lambda *a, **k: [DailyForecast(_d(2026, 7, 1), 1, 24.0, 12.0, 0.0, 3.0)],
    )
    _register(client)  # KEINE Fahrt → ohne Standort wäre es leer
    assert client.get("/me/weather/forecast").json() == []
    # Mit GPS-Standort liefert die Vorhersage auch ohne Fahrt ein Fahrgebiet.
    mit_ort = client.get("/me/weather/forecast", params={"lat": 47.0, "lon": 11.0}).json()
    assert len(mit_ort) == 1
    assert mit_ort[0]["rating"] == "good"


def test_radwetter_verlangt_anmeldung(client):
    assert client.get("/me/weather/forecast").status_code == 401


# --- Wöchentliche Verfügbarkeit (§9) ----------------------------------------


def test_availability_default_alle_frei(client):
    _register(client)
    st = client.get("/me/status").json()
    assert st["availability"] == [True] * 7


def test_availability_setzen_und_lesen(client):
    _register(client)
    days = [True, True, False, True, True, False, False]  # Mo…So
    r = client.put("/me/availability", json={"days": days})
    assert r.status_code == 200, r.text
    assert r.json()["days"] == days
    assert client.get("/me/status").json()["availability"] == days


def test_availability_falsche_laenge_422(client):
    _register(client)
    assert client.put("/me/availability", json={"days": [True, False]}).status_code == 422


def test_availability_verlangt_anmeldung(client):
    assert client.put("/me/availability", json={"days": [True] * 7}).status_code == 401


# --- Kalender-Anbindung (§9) ------------------------------------------------

_ICS_BUSY_2 = (
    "BEGIN:VCALENDAR\nVERSION:2.0\nPRODID:-//test//EN\n"
    "BEGIN:VEVENT\nDTSTART;VALUE=DATE:20260702\nDTEND;VALUE=DATE:20260703\n"
    "SUMMARY:Ganztags\nEND:VEVENT\nEND:VCALENDAR\n"
)


def test_calendar_default_nicht_verbunden(client):
    _register(client)
    assert client.get("/me/status").json()["calendar_connected"] is False


def test_calendar_verbinden_und_trennen(client, monkeypatch):
    monkeypatch.setattr(services.extern, "fetch_ics", lambda *a, **k: _ICS_BUSY_2)
    _register(client)
    r = client.put("/me/calendar", json={"ics_url": "https://cal.example.com/x.ics"})
    assert r.status_code == 200, r.text
    assert r.json()["connected"] is True
    assert client.get("/me/status").json()["calendar_connected"] is True
    # Die geheime URL selbst taucht nirgends im Status auf.
    assert "cal.example.com" not in client.get("/me/status").text

    d = client.delete("/me/calendar")
    assert d.status_code == 200 and d.json()["connected"] is False
    assert client.get("/me/status").json()["calendar_connected"] is False


def test_calendar_ungueltige_url_422(client):
    _register(client)
    assert client.put("/me/calendar", json={"ics_url": "ftp://example.com/x"}).status_code == 422


def test_calendar_webcal_wird_akzeptiert(client, monkeypatch):
    monkeypatch.setattr(services.extern, "fetch_ics", lambda *a, **k: _ICS_BUSY_2)
    _register(client)
    r = client.put("/me/calendar", json={"ics_url": "webcal://cal.example.com/x.ics"})
    assert r.status_code == 200, r.text


def test_calendar_unerreichbar_ist_400(client, monkeypatch):
    from saddlequest.adapters.calendar import CalendarError

    def _boom(*a, **k):
        raise CalendarError("Feed nicht erreichbar: nope")

    monkeypatch.setattr(services.extern, "fetch_ics", _boom)
    _register(client)
    r = client.put("/me/calendar", json={"ics_url": "https://cal.example.com/x.ics"})
    assert r.status_code == 400
    assert "erreichbar" in r.json()["detail"]["message"]


def test_calendar_belegter_tag_faellt_in_der_vorhersage_auf(client, monkeypatch):
    from datetime import date as _d

    from saddlequest.core.weather import DailyForecast

    monkeypatch.setattr(
        services.extern,
        "fetch_forecast",
        lambda *a, **k: [
            DailyForecast(_d(2026, 7, 1), 1, 22.0, 12.0, 0.0, 3.0),
            DailyForecast(_d(2026, 7, 2), 1, 22.0, 12.0, 0.0, 3.0),
        ],
    )
    monkeypatch.setattr(services.extern, "fetch_ics", lambda *a, **k: _ICS_BUSY_2)
    user = _create_user(client)
    assert _upload(client, user["id"], "tour.gpx", _long_gpx_bytes()).status_code == 201
    client.put("/me/calendar", json={"ics_url": "https://cal.example.com/x.ics"})

    data = client.get("/me/weather/forecast", params={"days": 2}).json()
    assert data[0]["calendar_busy"] is False
    assert data[1]["calendar_busy"] is True


def test_calendar_ohne_verbindung_ist_nie_busy(client, monkeypatch):
    from datetime import date as _d

    from saddlequest.core.weather import DailyForecast

    monkeypatch.setattr(
        services.extern,
        "fetch_forecast",
        lambda *a, **k: [DailyForecast(_d(2026, 7, 2), 1, 22.0, 12.0, 0.0, 3.0)],
    )
    user = _create_user(client)
    assert _upload(client, user["id"], "tour.gpx", _long_gpx_bytes()).status_code == 201
    assert client.get("/me/weather/forecast").json()[0]["calendar_busy"] is False


def test_calendar_verlangt_anmeldung(client):
    assert client.put("/me/calendar", json={"ics_url": "https://x/y.ics"}).status_code == 401
    assert client.delete("/me/calendar").status_code == 401


# --- Standortbezogene Quests: Gelände + Wetter am Ort (§9) -------------------


def _windy_forecast():
    from datetime import date as _d

    from saddlequest.core.weather import DailyForecast

    return lambda *a, **k: [DailyForecast(_d.today(), 1, 22.0, 12.0, 0.0, 9.0)]  # 9 m/s Wind


def test_quests_context_immer_dabei(client):
    _register(client)
    ctx = client.get("/me/quests/today").json()["context"]
    assert set(ctx) == {"terrain", "terrain_source", "location_source", "windy"}


def test_quests_gps_relief_macht_huegeliges_gelaende(client, monkeypatch):
    # Höhen-Relief am (per GPS übergebenen) Ort entscheidet das Gelände sofort —
    # ohne dass dort je eine Fahrt vorliegen muss (Urlaubsort).
    monkeypatch.setattr(services.extern, "fetch_relief", lambda *a, **k: 600.0)  # alpin
    monkeypatch.setattr(services.extern, "fetch_forecast", _windy_forecast())
    _register(client)
    ctx = client.get("/me/quests/today", params={"lat": 47.0, "lon": 11.0}).json()["context"]
    assert ctx["terrain"] == "huegelig"
    assert ctx["terrain_source"] == "location"
    assert ctx["location_source"] == "gps"
    assert ctx["windy"] is True


def test_quests_flaches_relief_ist_flach(client, monkeypatch):
    monkeypatch.setattr(services.extern, "fetch_relief", lambda *a, **k: 20.0)  # Tiefland
    monkeypatch.setattr(services.extern, "fetch_forecast", lambda *a, **k: [])
    _register(client)
    ctx = client.get("/me/quests/today", params={"lat": 52.5, "lon": 13.4}).json()["context"]
    assert ctx["terrain"] == "flach"
    assert ctx["terrain_source"] == "location"
    assert ctx["windy"] is False


def test_quests_relief_ausfall_faellt_auf_historie_zurueck(client, monkeypatch):
    # Netzfehler beim Relief → kein Absturz: Gelände kommt dann aus den Fahrten
    # (hier keine mit Höhen → unbekannt), der Ort bleibt aber als GPS erkannt.
    def _boom(*a, **k):
        raise OSError("kein Netz")

    monkeypatch.setattr(services.extern, "fetch_relief", _boom)
    monkeypatch.setattr(services.extern, "fetch_forecast", lambda *a, **k: [])
    _register(client)
    ctx = client.get("/me/quests/today", params={"lat": 47.0, "lon": 11.0}).json()["context"]
    assert ctx["terrain_source"] in (None, "history")
    assert ctx["location_source"] == "gps"


def test_quests_ohne_gps_ohne_fahrt_hat_keinen_ort(client, monkeypatch):
    monkeypatch.setattr(services.extern, "fetch_relief", lambda *a, **k: 600.0)
    _register(client)  # keine Fahrt → kein letzter Fahrort
    ctx = client.get("/me/quests/today").json()["context"]
    assert ctx["location_source"] is None


# --- Kampagnen / Story-Bögen (§10 Typ 3) ------------------------------------


def test_grundlagen_stunden_deckeln_eine_einheit_pro_tag():
    """§14 Übertrainings-Bremse: zwei lockere Fahrten am selben Tag zählen nur
    mit der längeren zur Kampagne — eine zweite Einheit treibt sie nicht weiter.
    An verschiedenen Tagen zählen beide."""
    from saddlequest.db.models import Ride as RideRow

    since = datetime(2026, 7, 1, tzinfo=timezone.utc)

    def easy(start: datetime, minutes: int) -> RideRow:
        return RideRow(
            start_time=start,
            effort_score=10.0,  # weit unter der „harter Tag"-Schwelle
            moving_time_s=minutes * 60,
            distance_m=minutes * 300.0,
            ascent_m=None,
            top_speed_mps=None,
        )

    morgens = datetime(2026, 8, 1, 9, 0, tzinfo=timezone.utc)
    abends = datetime(2026, 8, 1, 17, 0, tzinfo=timezone.utc)
    ein_tag = services._chapter_stats([easy(morgens, 60), easy(abends, 50)], since, 1.0)
    assert ein_tag.base_hours == pytest.approx(1.0)  # nur die 60-Min-Fahrt zählt
    assert ein_tag.ride_count == 2  # als Fahrten bleiben beide sichtbar

    zwei_tage = services._chapter_stats(
        [easy(morgens, 60), easy(morgens + timedelta(days=1), 50)], since, 1.0
    )
    assert zwei_tage.base_hours == pytest.approx(110 / 60)  # 60 + 50 Min


def test_kampagnen_uebersicht_default(client):
    _register(client)
    ov = client.get("/me/campaigns").json()
    assert ov["active"] is None
    assert {c["id"] for c in ov["catalog"]} == {"bergkoenigreich", "fernstrasse", "hinterhalt"}
    assert ov["suggested_id"] in {"bergkoenigreich", "fernstrasse", "hinterhalt"}
    assert ov["chronik"] == []


def test_kampagnen_vorschlag_folgt_dem_fokus(client):
    _register(client, focus="climber")
    assert client.get("/me/campaigns").json()["suggested_id"] == "bergkoenigreich"


def test_kampagne_starten_erscheint_in_quests(client):
    _register(client)
    ov = client.put("/me/campaigns/active", json={"campaign_id": "bergkoenigreich"}).json()
    assert ov["active"]["campaign_id"] == "bergkoenigreich"
    assert ov["active"]["chapter_index"] == 0
    # Das Kurzband kommt über die Quest-Antwort mit.
    camp = client.get("/me/quests/today").json()["campaign"]
    assert camp["campaign_id"] == "bergkoenigreich"
    assert camp["focus"] == "climber"


def test_kampagne_wechsel_verwirft_fortschritt(client):
    _register(client)
    client.put("/me/campaigns/active", json={"campaign_id": "bergkoenigreich"})
    ov = client.put("/me/campaigns/active", json={"campaign_id": "hinterhalt"}).json()
    assert ov["active"]["campaign_id"] == "hinterhalt"
    assert ov["active"]["chapter_index"] == 0  # frisch, kein alter Fortschritt


def test_kampagne_abbrechen(client):
    _register(client)
    client.put("/me/campaigns/active", json={"campaign_id": "fernstrasse"})
    ov = client.delete("/me/campaigns/active").json()
    assert ov["active"] is None


def test_kampagne_unbekannte_id_422(client):
    _register(client)
    assert client.put("/me/campaigns/active", json={"campaign_id": "nope"}).status_code == 422


def test_kampagne_liefert_die_wochenziele(client):
    user = _register(client)
    _pass_onboarding(client, user["id"])  # Form-Stufe da → Wochen-Quest erscheint
    client.put("/me/campaigns/active", json={"campaign_id": "bergkoenigreich"})
    quests = client.get("/me/quests/today").json()
    assert quests["campaign"] is not None
    # Während einer Kampagne trägt die Wochen-Quest den Kampagnen-/Kapitel-Titel.
    assert quests["weekly"]["title"].startswith("Das Bergkönigreich")


def test_kampagne_aufbau_etappe_gibt_keine_bosse(client):
    # Die Fernstraße startet mit einer Aufbau-Etappe („Erste Meilen") → die
    # Tages-Quest darf dort KEIN harter Boss sein, sondern Grundlage/Erholung.
    user = _register(client)
    _pass_onboarding(client, user["id"])
    client.put("/me/campaigns/active", json={"campaign_id": "fernstrasse"})
    daily = client.get("/me/quests/today").json()["daily"]
    assert daily["quest_type"] not in ("hill_boss", "sprint_ambush")


def test_kampagnen_verlangen_anmeldung(client):
    assert client.get("/me/campaigns").status_code == 401
    assert client.put("/me/campaigns/active", json={"campaign_id": "fernstrasse"}).status_code == 401
    assert client.delete("/me/campaigns/active").status_code == 401


def test_kampagnen_titel_leer_ohne_abschluss(client):
    _register(client)
    assert client.get("/me/campaign-titles").json() == []


def test_kampagnen_titel_stapeln_sich(client, app):
    # Zusammen mit den Abzeichen gezeigt, aber stapelbar statt gestuft: zwei
    # Abschluesse derselben Kampagne -> EIN Eintrag mit count=2, nicht zwei Zeilen.
    from saddlequest.db.models import CampaignRecord

    user = _register(client)
    with app.state.session_factory() as session:
        session.add_all(
            [
                CampaignRecord(
                    user_id=user["id"],
                    campaign_id="fernstrasse",
                    title="Fernfahrer",
                    completed_at=datetime(2026, 6, 1, 12, 0),
                ),
                CampaignRecord(
                    user_id=user["id"],
                    campaign_id="fernstrasse",
                    title="Fernfahrer",
                    completed_at=datetime(2026, 7, 1, 12, 0),
                ),
            ]
        )
        session.commit()

    titles = client.get("/me/campaign-titles").json()
    assert len(titles) == 1
    assert titles[0]["campaign_id"] == "fernstrasse"
    assert titles[0]["campaign_title"] == "Die Fernstraße"
    assert titles[0]["title_reward"] == "Fernfahrer"
    assert titles[0]["count"] == 2
    assert titles[0]["last_completed_at"].startswith("2026-07-01")


def test_kampagnen_titel_verlangen_anmeldung(client):
    assert client.get("/me/campaign-titles").status_code == 401


# --- Quest-Gold (§11 Ausdrucks-Ökonomie): Tages- und Wochen-Bonus ---------------

#: Fester Anker statt heute/date.today(): Die Wochen-Logik rechnet „Montag bis
#: heute" — ein echter Wanduhr-Montag/Dienstag liesse der Woche zu wenig Tage
#: fuer die Vier-Fahrten-Dosis, der Test waere vom Wochentag des Testlaufs
#: abhaengig. _ANKER ist bewusst ein Montag, _HEUTE der Donnerstag derselben
#: Woche (3 Tage Spielraum fuer Onboarding + die Prüf-Fahrt selbst).
_ANKER_MONTAG = datetime(2026, 9, 7, 10, 0, 0, tzinfo=timezone.utc)
_HEUTE = _ANKER_MONTAG + timedelta(days=3)


def _onboarded_in_fester_woche(client) -> dict:
    """Onboarding auf Montag–Mittwoch derselben festen Woche (§7), damit alle
    drei Pruefungsfahrten in dieselbe Wochen-Zaehlung wie `_HEUTE` fallen."""
    user = _create_user(client)
    for i in range(ONBOARDING_RIDES):
        _upload(
            client, user["id"], f"on{i}.gpx", _long_gpx_bytes(start=_ANKER_MONTAG + timedelta(days=i))
        )
    return user


def _quests_at(app, user_id: int, today) -> dict:
    """services.user_quests() direkt mit festem `today` aufrufen — die Route
    /me/quests/today kennt nur date.today() und wäre damit vom Wanduhr-Datum
    des Testlaufs abhängig, hier zählt aber `_HEUTE` (s. oben)."""
    from saddlequest.db.models import User as UserRow

    with app.state.session_factory() as session:
        user_row = session.get(UserRow, user_id)
        return services.user_quests(user_row, today=today, session=session)


def test_tagesquest_gold_wird_einmalig_gutschrieben(app):
    """§11: Die erledigte Grundlagen-Patrouille zahlt QUEST_DAILY_GOLD — aber
    nur EINMAL (Idempotenz-Ledger `DailyQuestRow.gold_granted`), nicht bei
    jedem erneuten Abruf desselben Tages."""
    from saddlequest.core.quests import QUEST_DAILY_GOLD, QuestType

    with TestClient(app) as client:
        user = _onboarded_in_fester_woche(client)
        # Locker (niedrige Intensität relativ zur eigenen Bestleistung, darum
        # step_s=13 statt der sonst üblichen ~20 km/h) und lang genug für die
        # 45-Min-Grundlagen-Dosis.
        resp = _upload(
            client, user["id"], "easy.gpx", _long_gpx_bytes(duration_s=3000, step_s=13, start=_HEUTE)
        )
        assert resp.status_code == 201

        quests = _quests_at(app, user["id"], _HEUTE.date())
        assert quests["daily"].quest_type is QuestType.ZONE2_PATROL
        assert quests["daily_done"] is True
        # Reine GPS-Fahrt: erfüllt nur über die Näherung, gekennzeichnet (18.12.2026).
        assert quests["daily_done_basis"] == "estimated"
        assert client.get("/auth/me").json()["gold"] == QUEST_DAILY_GOLD

        _quests_at(app, user["id"], _HEUTE.date())  # zweiter Abruf, selber Tag
        assert client.get("/auth/me").json()["gold"] == QUEST_DAILY_GOLD



def _ride_zone2_s(app, ride_id: int) -> float | None:
    from saddlequest.db.models import Ride as RideRow

    with app.state.session_factory() as session:
        return session.get(RideRow, ride_id).zone2_s


@pytest.mark.parametrize(
    ("anteil", "erledigt"),
    [(0.65, True), (0.45, False)],  # 65 % FTP = Zone 2, 45 % FTP = zu locker
)
def test_zonen_quest_mit_powermeter_wird_echt_geprueft(app, anteil, erledigt):
    """Entscheidung 18.12.2026: Mit Watt zählt die echte Zone, nicht nur die Dauer."""
    from saddlequest.core.quests import QuestType

    with TestClient(app) as client:
        user = _onboarded_in_fester_woche(client)
        ftp = client.get("/me/status").json()["ftp_w"]
        resp = _upload(
            client,
            user["id"],
            "power.gpx",
            _power_gpx_bytes(duration_s=3000, step_s=13, watts=anteil * ftp, start=_HEUTE),
        )
        assert resp.status_code == 201
        assert resp.json()["score_source"] == "power"
        zone2_s = _ride_zone2_s(app, resp.json()["id"])
        assert zone2_s is not None
        assert (zone2_s > 0) is erledigt

        quests = _quests_at(app, user["id"], _HEUTE.date())
        assert quests["daily"].quest_type is QuestType.ZONE2_PATROL
        assert quests["daily_done"] is erledigt
        assert quests["daily_done_basis"] == ("measured" if erledigt else None)


def test_zone2_zeit_nur_mit_messdaten(client):
    """GPS-Fahrt: keine Zonenzahl. Puls-Fahrt: Zone gegen die LTHR."""
    user = _create_user(client)
    gps = _upload(client, user["id"], "gps.gpx", _long_gpx_bytes())
    assert gps.json()["score_source"] == "gps"
    # Erste Puls-Fahrt setzt die LTHR (0,97 × 150 ≈ 145,5) und liegt selbst darüber.
    hart = _upload(
        client,
        user["id"],
        "hf1.gpx",
        _hr_gpx_bytes(bpm=150, start=datetime(2026, 7, 2, 10, 0, 0, tzinfo=timezone.utc)),
    )
    # 125 bpm ≈ 86 % LTHR = Zone 2.
    locker = _upload(
        client,
        user["id"],
        "hf2.gpx",
        _hr_gpx_bytes(bpm=125, start=datetime(2026, 7, 3, 10, 0, 0, tzinfo=timezone.utc)),
    )
    app = client.app
    assert _ride_zone2_s(app, gps.json()["id"]) is None
    assert hart.json()["score_source"] == "hr"
    assert _ride_zone2_s(app, hart.json()["id"]) == 0
    assert locker.json()["score_source"] == "hr"
    assert _ride_zone2_s(app, locker.json()["id"]) > 1000

def test_wochenquest_gold_bei_konsistenz_und_bossfight(app):
    """§11: Der Wochen-Konsistenz-Bonus (WEEKLY_CONSISTENCY_GOLD) zahlt NUR,
    wenn beide Ziele der Woche stehen — genug Trainingstage UND ein Bossfight
    (einzelne harte Fahrt) — und auch das nur einmal je Kalenderwoche
    (`User.last_weekly_gold_week`)."""
    from saddlequest.core.quests import WEEKLY_CONSISTENCY_GOLD

    with TestClient(app) as client:
        user = _onboarded_in_fester_woche(client)
        # Eine harte Einheit heute: 50 Minuten bei 320 W knackt HARD_DAY_SCORE
        # und zählt als der Bossfight, den die Wochen-Quest verlangt. Zusammen
        # mit den 3 Onboarding-Tagen stehen damit beide Wochenziele.
        resp = _upload(
            client, user["id"], "hard.gpx", _power_gpx_bytes(duration_s=3000, watts=320, start=_HEUTE)
        )
        assert resp.status_code == 201

        quests = _quests_at(app, user["id"], _HEUTE.date())
        assert quests["weekly"]["rides_done"] >= quests["weekly"]["rides_target"]
        assert quests["weekly"]["hard_rides_done"] >= quests["weekly"]["hard_rides_target"]
        assert client.get("/auth/me").json()["gold"] == WEEKLY_CONSISTENCY_GOLD

        _quests_at(app, user["id"], _HEUTE.date())  # zweiter Abruf, dieselbe Woche
        assert client.get("/auth/me").json()["gold"] == WEEKLY_CONSISTENCY_GOLD


# --- Rechtliches: Zustimmung, Datenexport, Löschen samt Fotos (Start 11/2026) ---


def test_registrierung_ohne_haekchen_verlangt_zustimmung(client):
    user = _register(client)
    assert user["consent_required"] is True
    assert user["terms_version"] is None


def test_registrierung_mit_haekchen_speichert_zustimmung(client):
    from saddlequest.legal import TERMS_VERSION

    user = _register(
        client, accept_terms=True, health_consent=True, age_confirmed=True
    )
    assert user["consent_required"] is False
    assert user["terms_version"] == TERMS_VERSION


def test_zustimmung_nachholen_nur_vollstaendig(client):
    _register(client)
    teil = client.post("/me/consent", json={"accept_terms": True, "health_consent": True})
    assert teil.status_code == 422
    assert client.get("/auth/me").json()["consent_required"] is True
    ok = client.post(
        "/me/consent",
        json={"accept_terms": True, "health_consent": True, "age_confirmed": True},
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["consent_required"] is False


def test_datenexport_enthaelt_eigene_daten_ohne_geheimnisse(client, fake_overpass_pois):
    import io
    import json as _json
    import zipfile

    user = _register(client)
    assert _upload(client, user["id"], "a.gpx", _long_gpx_bytes()).status_code == 201
    poi_id = _poi_ids(client)["viewpoint"]
    client.post(
        f"/me/pois/{poi_id}/discover",
        data={"lat": 52.505, "lon": 13.405, "accuracy": 10},
        files={"photo": ("trophy.jpg", b"\xff\xd8\xff\xe0-jpeg-bytes", "image/jpeg")},
    )

    resp = client.get("/me/export")
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"] == "application/zip"
    zf = zipfile.ZipFile(io.BytesIO(resp.content))
    names = zf.namelist()
    assert "saddlequest-daten.json" in names
    assert any(n.startswith("fotos/") for n in names)
    data = _json.loads(zf.read("saddlequest-daten.json"))
    assert data["account"]["email"] == user["email"]
    assert "password_hash" not in data["account"]
    assert "calendar_ics_url" not in data["account"]
    assert len(data["rides"]) == 1
    assert data["rides"][0]["track"] is not None
    assert len(data["poi_discoveries"]) == 1


def test_datenexport_braucht_anmeldung(client):
    assert client.get("/me/export").status_code == 401


def test_konto_loeschen_entfernt_auch_fotos(client, app, fake_overpass_pois):
    _register(client)
    poi_id = _poi_ids(client)["viewpoint"]
    client.post(
        f"/me/pois/{poi_id}/discover",
        data={"lat": 52.505, "lon": 13.405, "accuracy": 10},
        files={"photo": ("trophy.jpg", b"\xff\xd8\xff\xe0-jpeg-bytes", "image/jpeg")},
    )
    photos = list(app.state.photos_dir.iterdir())
    assert len(photos) == 1
    assert client.delete("/auth/me").status_code == 204
    assert not photos[0].exists()


def test_api_doku_laesst_sich_abschalten(tmp_path, monkeypatch):
    """Produktion (SADDLEQUEST_API_DOCS=false) liefert keine Swagger-UI und kein
    OpenAPI-Schema aus — öffentlich wäre das eine Karte aller Endpunkte."""
    database_url = f"sqlite:///{tmp_path / 'docs.db'}"
    upgrade_head(database_url)
    monkeypatch.setenv("SADDLEQUEST_API_DOCS", "false")
    with TestClient(create_app(database_url=database_url)) as c:
        for pfad in ("/docs", "/redoc", "/openapi.json"):
            assert c.get(pfad).status_code == 404
    monkeypatch.delenv("SADDLEQUEST_API_DOCS")
    with TestClient(create_app(database_url=database_url)) as c:
        assert c.get("/openapi.json").status_code == 200


def test_login_lehnt_ueberlange_felder_ab(client):
    """Kein Megabyte-Passwort für scrypt: Login-Felder haben Obergrenzen."""
    r = client.post("/auth/login", json={"identifier": "x", "password": "a" * 201})
    assert r.status_code == 422
    r = client.post("/auth/login", json={"identifier": "x" * 255, "password": "a"})
    assert r.status_code == 422


# --- Workout-Export aufs Radgerät (core/workout) --------------------------------


def test_workout_export_fit_und_zwo(client):
    """Vor der Einstufung kein Export; danach FIT (ohne Puls/Watt: nur Zeiten)
    und ZWO über kurzlebigen Download-Token. Pulsziele ohne Schwellen-HF → 409."""
    import io

    import fitdecode

    user = _create_user(client)
    assert client.get("/me/quests/today").json()["workout_export"] is None
    assert client.post("/me/quests/today/workout", json={"format": "fit"}).status_code == 409

    _pass_onboarding(client, user["id"])
    quests = client.get("/me/quests/today").json()
    export = quests["workout_export"]
    # GPS-Fahrten ohne Puls und Powermeter: nur Zeiten.
    assert export["targets"] == ["none"] and export["default_target"] == "none"
    assert export["formats"] == ["fit", "zwo", "mrc"]  # ERG nur mit gemessener FTP
    assert export["total_min"] > 0

    r = client.post(
        "/me/quests/today/workout",
        json={"format": "fit", "target": "none", "title": "Der Gegenwind-Boss", "lang": "de"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["filename"].endswith(".fit")
    dl = client.get("/workout/download", params={"t": body["token"]})
    assert dl.status_code == 200
    assert "attachment" in dl.headers["content-disposition"]
    names = []
    with fitdecode.FitReader(io.BytesIO(dl.content), check_crc=fitdecode.CrcCheck.RAISE) as reader:
        for frame in reader:
            if isinstance(frame, fitdecode.FitDataMessage) and frame.name == "workout":
                names.append(frame.get_value("wkt_name"))
    assert names == ["Der Gegenwind-Boss"]

    zwo = client.post("/me/quests/today/workout", json={"format": "zwo"})
    assert zwo.status_code == 200
    text = client.get("/workout/download", params={"t": zwo.json()["token"]}).text
    assert "<workout_file>" in text

    mrc = client.post("/me/quests/today/workout", json={"format": "mrc"})
    assert mrc.status_code == 200 and mrc.json()["filename"].endswith(".mrc")
    assert client.post("/me/quests/today/workout", json={"format": "erg"}).status_code == 409

    hr = client.post("/me/quests/today/workout", json={"format": "fit", "target": "hr"})
    assert hr.status_code == 409
    assert client.get("/workout/download", params={"t": "falsch"}).status_code == 404


def test_workout_ziele_nach_messdaten():
    """Brustgurt ohne Powermeter → Puls empfohlen; mit Powermeter → Watt zuerst."""
    from types import SimpleNamespace

    from saddlequest.api.services.workouts import workout_targets

    def ride(source: str, hr: float | None):
        return SimpleNamespace(
            score_source=source, best_20min_hr=hr, best_5min_w=260.0, best_20min_w=230.0
        )

    brustgurt = SimpleNamespace(rides=[ride("gps", 165.0)])
    assert workout_targets(brustgurt).targets == ["hr", "none"]
    beides = SimpleNamespace(rides=[ride("power", 165.0)])
    assert workout_targets(beides).targets == ["power", "hr", "none"]
    nichts = SimpleNamespace(rides=[ride("gps", None)])
    assert workout_targets(nichts).default == "none"


def test_workout_export_mit_brustgurt_pulsziele(client):
    """Fahrten mit Puls, ohne Powermeter → Puls ist die Empfehlung, FIT mit bpm."""
    import io

    import fitdecode

    user = _create_user(client)
    for i in range(ONBOARDING_RIDES):
        r = _upload(client, user["id"], f"hr{i}.gpx",
                    _hr_gpx_bytes(start=PRUEFUNG_START + timedelta(days=i)))
        assert r.status_code == 201
    export = client.get("/me/quests/today").json()["workout_export"]
    assert export["targets"] == ["hr", "none"]
    assert export["default_target"] == "hr"
    assert client.post(
        "/me/quests/today/workout", json={"format": "fit", "target": "power"}
    ).status_code == 409
    token = client.post(
        "/me/quests/today/workout", json={"format": "fit", "target": "hr", "lang": "en"}
    ).json()["token"]
    data = client.get("/workout/download", params={"t": token}).content
    types = set()
    with fitdecode.FitReader(io.BytesIO(data)) as reader:
        for frame in reader:
            if isinstance(frame, fitdecode.FitDataMessage) and frame.name == "workout_step":
                types.add(frame.get_value("target_type"))
    assert "heart_rate" in types


def test_intervals_verbinden_senden_trennen(client, monkeypatch):
    """intervals.icu: Schlüssel wird geprüft und nie zurückgegeben; die Quest geht
    als Text-Workout mit fester external_id je Tag raus; trennen löscht ihn."""
    from datetime import date as _date

    from saddlequest.adapters.intervals_icu import IntervalsError

    user = _create_user(client)
    _pass_onboarding(client, user["id"])
    assert client.get("/me/quests/today").json()["workout_export"]["intervals_connected"] is False
    assert client.post("/me/quests/today/intervals", json={}).status_code == 409

    def falscher_schluessel(key):
        raise IntervalsError("auth", "abgelehnt")

    monkeypatch.setattr(services.extern, "intervals_check_key", falscher_schluessel)
    assert client.put("/me/intervals", json={"api_key": "falsch123"}).status_code == 400

    monkeypatch.setattr(services.extern, "intervals_check_key", lambda key: "Max Muster")
    r = client.put("/me/intervals", json={"api_key": "  geheim12345  "})
    assert r.status_code == 200 and r.json() == {"connected": True, "athlete": "Max Muster"}
    quests = client.get("/me/quests/today").json()
    assert quests["workout_export"]["intervals_connected"] is True
    assert "geheim12345" not in client.get("/auth/me").text

    sent = []
    monkeypatch.setattr(
        services.extern, "intervals_push_workout", lambda *args: sent.append(args)
    )
    r = client.post("/me/quests/today/intervals", json={"target": "power", "title": "Boss"})
    assert r.status_code == 204, r.text
    key, day, name, description, external_id = sent[0]
    assert key == "geheim12345" and name == "Boss" and day == _date.today()
    assert external_id == f"saddlequest-{_date.today().isoformat()}"
    assert "- " in description and "%" in description

    assert client.delete("/me/intervals").json()["connected"] is False
    assert client.post("/me/quests/today/intervals", json={}).status_code == 409
