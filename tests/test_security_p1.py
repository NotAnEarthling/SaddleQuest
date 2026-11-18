"""Sicherheits-Härtung (Review 11.11.2026): Admin-Rechte nur mit bestätigter
Adresse, E-Mails einheitlich klein, keine fremdbestimmten Inhalte in Mails,
Passwortwechsel beendet fremde Sitzungen.
"""

from datetime import datetime

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select, text, update

from conftest import mark_verified, raw_token
from saddlequest.admin import ADMIN_EMAILS_ENV
from saddlequest.api import create_app, routes
from saddlequest.db.migrate import alembic_config, upgrade_head
from saddlequest.db.models import AuthSession, PasswordResetToken, User
from saddlequest.db.session import make_engine

ADMIN_EMAIL = "chef@example.com"
PASSWORT = "geheim-passwort"


@pytest.fixture()
def app(tmp_path, monkeypatch):
    database_url = f"sqlite:///{tmp_path / 'test.db'}"
    upgrade_head(database_url)
    monkeypatch.setattr(routes.mails, "send_mail", lambda *a, **k: "test-message-id")
    return create_app(database_url=database_url, osm_cache_dir=tmp_path / "cache")


def _register(app, email, username, *, name="Test", verify=True):
    client = TestClient(app)
    resp = client.post(
        "/auth/register",
        json={
            "email": email,
            "username": username,
            "password": PASSWORT,
            "name": name,
            "rider_weight_kg": 70.0,
            "bike_weight_kg": 10.0,
            "bike_type": "road",
            "sex": "male",
            "birth_year": 1990,
        },
    )
    assert resp.status_code == 201, resp.text
    if verify:
        mark_verified(app, resp.json()["id"])
    return client, resp.json()


def _set(app, user_id, **values):
    with app.state.session_factory() as session:
        session.execute(update(User).where(User.id == user_id).values(**values))
        session.commit()


# --- Admin-Rechte -----------------------------------------------------------------


def test_bestandskonto_wird_per_mailwechsel_nicht_admin(app, monkeypatch):
    """Die reproduzierte Lücke: ausgenommenes Bestandskonto trägt die Admin-
    Adresse (andere Schreibweise oder noch unbelegt) ein -> darf NICHT Admin sein."""
    monkeypatch.setenv(ADMIN_EMAILS_ENV, ADMIN_EMAIL)
    angreifer, info = _register(app, "angreifer@example.com", "angreifer")
    _set(app, info["id"], verification_exempt=True)

    resp = angreifer.patch("/me/email", json={"email": "CHEF@example.com", "current_password": PASSWORT})
    assert resp.status_code == 200
    assert resp.json()["is_admin"] is False
    assert angreifer.get("/door/users").status_code == 404


def test_admin_mit_bestaetigter_adresse_bleibt_admin(app, monkeypatch):
    monkeypatch.setenv(ADMIN_EMAILS_ENV, ADMIN_EMAIL)
    chef, _ = _register(app, ADMIN_EMAIL, "chef")
    assert chef.get("/door/users").status_code == 200
    assert chef.get("/auth/me").json()["is_admin"] is True


def test_unbestaetigter_admin_ist_kein_admin(app, monkeypatch):
    monkeypatch.setenv(ADMIN_EMAILS_ENV, ADMIN_EMAIL)
    chef, info = _register(app, ADMIN_EMAIL, "chef")
    _set(app, info["id"], verification_exempt=True, email_verified_at=None)
    assert chef.get("/door/users").status_code == 404


# --- E-Mail-Normalisierung ----------------------------------------------------------


def test_mail_wird_klein_gespeichert_und_kollidiert_case_insensitiv(app):
    _, info = _register(app, "  Max.Muster@Example.COM ", "max")
    assert info["email"] == "max.muster@example.com"

    resp = TestClient(app).post(
        "/auth/register",
        json={
            "email": "MAX.muster@example.com",
            "username": "max2",
            "password": PASSWORT,
            "name": "Test",
            "rider_weight_kg": 70.0,
            "bike_type": "road",
            "sex": "male",
            "birth_year": 1990,
        },
    )
    assert resp.status_code == 409
    assert resp.json()["detail"]["code"] == "email_taken"


def test_login_mit_anderer_schreibweise(app):
    _register(app, "max@example.com", "max")
    resp = TestClient(app).post(
        "/auth/login", json={"identifier": "MAX@Example.com", "password": PASSWORT}
    )
    assert resp.status_code == 200


def test_reset_anfrage_mit_anderer_schreibweise_legt_token_an(app):
    _, info = _register(app, "max@example.com", "max")
    assert TestClient(app).post(
        "/auth/password-reset", json={"email": " MAX@example.com"}
    ).status_code == 204
    with app.state.session_factory() as session:
        tokens = session.execute(
            select(PasswordResetToken).where(PasswordResetToken.user_id == info["id"])
        ).scalars().all()
    assert len(tokens) == 1


def _insert_users(engine, rows):
    """Bestandskonten roh einfügen (Schema-Stand vor der zu prüfenden Revision).
    Pflichtspalten werden generisch befüllt — der Test soll nicht bei jeder
    neuen Spalte nachgezogen werden müssen."""
    pflicht = [
        c
        for c in inspect(engine).get_columns("users")
        if not c["nullable"] and c["default"] is None and c["name"] not in {"id", "email", "username"}
    ]

    def _wert(col):
        typ = str(col["type"]).upper()
        if "DATE" in typ or "TIME" in typ:
            return "2026-01-01 00:00:00"
        if "BOOL" in typ:
            return False
        if any(t in typ for t in ("INT", "FLOAT", "NUMERIC", "REAL", "DOUBLE")):
            return 0
        if "JSON" in typ:
            return "[]"
        return "male" if col["name"] == "sex" else "x"

    namen = ", ".join(c["name"] for c in pflicht)
    platzhalter = ", ".join(f":{c['name']}" for c in pflicht)
    with engine.begin() as conn:
        for uid, email, username in rows:
            conn.execute(
                text(
                    f"INSERT INTO users (id, email, username, {namen}) "
                    f"VALUES (:id, :email, :username, {platzhalter})"
                ),
                {"id": uid, "email": email, "username": username,
                 **{c["name"]: _wert(c) for c in pflicht}},
            )


def test_migration_schreibt_bestandsadressen_klein(tmp_path):
    url = f"sqlite:///{tmp_path / 'mig.db'}"
    config = alembic_config(url)
    command.upgrade(config, "6fe467fb2d5b")
    engine = make_engine(url)
    _insert_users(
        engine,
        [
            (1, "Groß@Example.com", "a1"),
            (2, "klein@example.com", "a2"),
            (3, "Doppelt@example.com", "a3"),
            (4, "doppelt@EXAMPLE.com", "a4"),
        ],
    )
    command.upgrade(config, "head")
    with engine.connect() as conn:
        rows = dict(conn.execute(text("SELECT id, email FROM users")).all())
    assert rows[1] == "groß@example.com"
    assert rows[2] == "klein@example.com"
    # Kollision: bewusst unangetastet (ein Mensch entscheidet, welches Konto echt ist).
    assert rows[3] == "Doppelt@example.com"
    assert rows[4] == "doppelt@EXAMPLE.com"


# --- Mail-Inhalte -----------------------------------------------------------------


def test_verifizierungsmail_enthaelt_keinen_fremdbestimmten_namen(app, monkeypatch):
    versendet = []
    monkeypatch.setattr(routes.mails, "send_mail", lambda **kw: versendet.append(kw) and "id")
    boese = "<a href='https://evil.example'>Konto gesperrt</a>"
    _register(app, "opfer@example.com", "opfer", name=boese, verify=False)
    assert len(versendet) == 1
    assert "evil.example" not in versendet[0]["html"]
    assert "evil.example" not in versendet[0]["text"]


def test_bestaetigte_anrede_nutzt_den_nutzernamen(app, monkeypatch):
    versendet = []
    monkeypatch.setattr(routes.mails, "send_mail", lambda **kw: versendet.append(kw) and "id")
    _register(app, "max@example.com", "Max_1", name="<b>Jemand anderes</b>")
    TestClient(app).post("/auth/password-reset", json={"email": "max@example.com"})
    assert len(versendet) == 2
    assert "Hallo Max_1," in versendet[1]["html"]
    assert "Jemand anderes" not in versendet[1]["html"]


def test_greeting_escaped_im_html():
    """Bestandskonten können noch freie Anzeigenamen haben — im HTML escaped."""
    user = User(name="<b>Max</b>", email_verified_at=datetime(2026, 1, 1))
    assert routes.mails._greeting(user) == "Hallo <b>Max</b>,"
    from html import escape

    assert escape(routes.mails._greeting(user)) == "Hallo &lt;b&gt;Max&lt;/b&gt;,"


# --- Sitzungen nach Passwortwechsel -----------------------------------------------


def _sessions(app, user_id):
    with app.state.session_factory() as session:
        return session.execute(
            select(AuthSession.token).where(AuthSession.user_id == user_id)
        ).scalars().all()


def test_passwort_aendern_beendet_andere_sitzungen(app):
    hier, info = _register(app, "max@example.com", "max")
    woanders = TestClient(app)
    assert woanders.post(
        "/auth/login", json={"identifier": "max", "password": PASSWORT}
    ).status_code == 200
    assert len(_sessions(app, info["id"])) == 2

    resp = hier.patch(
        "/me/password",
        json={"current_password": PASSWORT, "new_password": "ganz-neues-passwort"},
    )
    assert resp.status_code == 204
    assert hier.get("/auth/me").status_code == 200
    assert woanders.get("/auth/me").status_code == 401
    assert len(_sessions(app, info["id"])) == 1


def test_passwort_reset_beendet_alle_alten_sitzungen(app):
    alt, info = _register(app, "max@example.com", "max")
    neu = TestClient(app)
    neu.post("/auth/password-reset", json={"email": "max@example.com"})
    with app.state.session_factory() as session:
        token = session.execute(
            select(PasswordResetToken.token).where(PasswordResetToken.user_id == info["id"])
        ).scalar_one()

    resp = neu.post(
        "/auth/password-reset/confirm",
        json={"token": raw_token(token), "new_password": "ganz-neues-passwort"},
    )
    assert resp.status_code == 200
    assert alt.get("/auth/me").status_code == 401
    assert neu.get("/auth/me").status_code == 200
    assert len(_sessions(app, info["id"])) == 1


# --- Nutzernamen: eindeutig ohne Rücksicht auf Groß-/Kleinschreibung --------------


def _register_raw(app, email, username):
    return TestClient(app).post(
        "/auth/register",
        json={
            "email": email,
            "username": username,
            "password": PASSWORT,
            "name": "Test",
            "rider_weight_kg": 70.0,
            "bike_type": "road",
            "sex": "male",
            "birth_year": 1990,
        },
    )


@pytest.mark.parametrize("variante", ["notanearthling", "NOTANEARTHLING", "NotAnEarthling", " notAnEarthling "])
def test_nutzername_case_insensitiv_nur_einmal(app, variante):
    _register(app, "erster@example.com", "NotAnEarthling")
    resp = _register_raw(app, "zweiter@example.com", variante)
    assert resp.status_code == 409
    assert resp.json()["detail"]["code"] == "username_taken"


def test_nutzername_behaelt_schreibweise_und_login_ist_case_insensitiv(app):
    _, info = _register(app, "erster@example.com", "NotAnEarthling")
    assert info["username"] == "NotAnEarthling"
    for ident in ["NotAnEarthling", "notanearthling", "NOTANEARTHLING"]:
        resp = TestClient(app).post("/auth/login", json={"identifier": ident, "password": PASSWORT})
        assert resp.status_code == 200, ident
        assert resp.json()["id"] == info["id"]
    falsch = TestClient(app).post(
        "/auth/login", json={"identifier": "notanearthling", "password": "falsch-falsch"}
    )
    assert falsch.status_code == 401


@pytest.mark.parametrize(
    "name",
    [
        "NotAnE\u0430rthling",  # kyrillisches а
        "N\u03bftAnEarthling",  # griechisches ο
        "NötAnEarthling",
        "Not An Earthling",
        "notanearthling@x",
    ],
)
def test_nutzername_nur_ascii(app, name):
    assert _register_raw(app, "x@example.com", name).status_code == 422


def test_db_erzwingt_eindeutigkeit_selbst(app):
    """Auch ohne die API-Prüfung (Rennen zweier gleichzeitiger Registrierungen,
    direkter DB-Zugriff): der Index lässt keine zweite Schreibweise zu."""
    from sqlalchemy.exc import IntegrityError

    _register(app, "erster@example.com", "NotAnEarthling")
    with app.state.session_factory() as session:
        ersten = session.execute(select(User)).scalars().first()
        kopie = User(
            email="zweiter@example.com",
            username="notanearthling",
            name="X",
            rider_weight_kg=70.0,
            created_at=ersten.created_at,
            sex="male",
            birth_year=1990,
        )
        session.add(kopie)
        with pytest.raises(IntegrityError):
            session.commit()


def test_migration_loest_bestehende_namenskollisionen(tmp_path):
    url = f"sqlite:///{tmp_path / 'mig.db'}"
    config = alembic_config(url)
    command.upgrade(config, "b6f0dde8d95e")
    engine = make_engine(url)
    _insert_users(
        engine,
        [
            (1, "a@example.com", "Max"),
            (2, "b@example.com", "max"),
            (3, "c@example.com", "MAX"),
            (4, "d@example.com", "max_2"),
            (5, "e@example.com", "Anna"),
        ],
    )
    command.upgrade(config, "head")
    with engine.connect() as conn:
        namen = dict(conn.execute(text("SELECT id, username FROM users")).all())
    assert namen[1] == "Max"  # ältestes Konto behält den Namen
    assert namen[4] == "max_2"  # war nie eine Kollision
    assert namen[5] == "Anna"
    assert namen[2] == "max_3"
    assert namen[3] == "MAX_4"
    assert len({n.lower() for n in namen.values()}) == len(namen)


# --- Anzeigename = Nutzername ---------------------------------------------------


def test_anzeigename_ist_immer_der_nutzername(app):
    _, info = _register(app, "fake@example.com", "fake123", name="NotAnEarthling")
    assert info["name"] == "fake123"
    with app.state.session_factory() as session:
        assert session.get(User, info["id"]).name == "fake123"


def test_registrierung_ohne_name_feld(app):
    resp = TestClient(app).post(
        "/auth/register",
        json={
            "email": "ohne@example.com",
            "username": "OhneName",
            "password": PASSWORT,
            "rider_weight_kg": 70.0,
            "bike_type": "road",
            "sex": "male",
            "birth_year": 1990,
        },
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["name"] == "OhneName"


# --- Tokens nur als Hash in der DB --------------------------------------------------


def test_db_haelt_session_token_nur_als_hash(app):
    """Eine geleakte DB-Kopie darf keine Sitzung öffnen: Im Cookie steht das
    rohe Token, in der DB nur sein SHA-256."""
    from saddlequest.api.security import hash_token

    client, info = _register(app, "max@example.com", "max")
    roh = client.cookies.get("sq_session")
    gespeichert = _sessions(app, info["id"])
    assert roh and roh not in gespeichert
    assert hash_token(roh) in gespeichert

    # Mit dem gespeicherten Wert als Cookie kommt man NICHT rein.
    dieb = TestClient(app)
    dieb.cookies.set("sq_session", gespeichert[0])
    assert dieb.get("/auth/me").status_code == 401


def test_migration_hasht_bestehende_tokens_und_haelt_sitzungen_gueltig(tmp_path):
    """Die Daten-Migration hasht vorhandene Zeilen an Ort und Stelle — ein
    Cookie von VOR dem Deploy passt danach weiterhin (niemand fliegt raus)."""
    from saddlequest.api.security import hash_token

    url = f"sqlite:///{tmp_path / 'tok.db'}"
    config = alembic_config(url)
    command.upgrade(config, "bd2fadd9d7bc")
    engine = make_engine(url)
    _insert_users(engine, [(1, "max@example.com", "max")])
    roh = "x" * 43
    with engine.begin() as conn:
        for tabelle in ("sessions", "password_reset_tokens", "email_verification_tokens"):
            conn.execute(
                text(
                    f"INSERT INTO {tabelle} (token, user_id, created_at, expires_at) "
                    "VALUES (:t, 1, '2026-01-01 00:00:00', '2099-01-01 00:00:00')"
                ),
                {"t": roh},
            )
    command.upgrade(config, "head")
    with engine.connect() as conn:
        for tabelle in ("sessions", "password_reset_tokens", "email_verification_tokens"):
            assert conn.execute(text(f"SELECT token FROM {tabelle}")).scalar_one() == hash_token(roh)

    app = create_app(database_url=url)
    alt = TestClient(app)
    alt.cookies.set("sq_session", roh)
    assert alt.get("/auth/me").status_code in (200, 403)  # 403 = nur Verifizierungs-Gate
