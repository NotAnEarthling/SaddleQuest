"""Sicherheits-Härtung (Review 11.11.2026): Admin-Rechte nur mit bestätigter
Adresse, E-Mails einheitlich klein, keine fremdbestimmten Inhalte in Mails,
Passwortwechsel beendet fremde Sitzungen.
"""

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select, text, update

from conftest import mark_verified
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
    monkeypatch.setattr(routes, "send_mail", lambda *a, **k: "test-message-id")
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

    resp = angreifer.patch("/me/email", json={"email": "CHEF@example.com"})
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


def test_migration_schreibt_bestandsadressen_klein(tmp_path):
    url = f"sqlite:///{tmp_path / 'mig.db'}"
    config = alembic_config(url)
    command.upgrade(config, "6fe467fb2d5b")
    engine = make_engine(url)
    # Pflichtspalten des Schemas auf DIESEM Stand generisch befüllen — der Test
    # soll nicht bei jeder neuen Spalte nachgezogen werden müssen.
    pflicht = [
        c
        for c in inspect(engine).get_columns("users")
        if not c["nullable"] and c["default"] is None and c["name"] not in {"id", "email"}
    ]

    def _wert(col):
        typ = str(col["type"]).upper()
        if "DATE" in typ:
            return "2026-01-01 00:00:00"
        if "BOOL" in typ or "INT" in typ or "FLOAT" in typ or "NUMERIC" in typ or "REAL" in typ:
            return 0
        return "male" if col["name"] == "sex" else "x"

    namen = ", ".join(c["name"] for c in pflicht)
    platzhalter = ", ".join(f":{c['name']}" for c in pflicht)
    with engine.begin() as conn:
        for uid, email in [
            (1, "Groß@Example.com"),
            (2, "klein@example.com"),
            (3, "Doppelt@example.com"),
            (4, "doppelt@EXAMPLE.com"),
        ]:
            conn.execute(
                text(f"INSERT INTO users (id, email, {namen}) VALUES (:id, :email, {platzhalter})"),
                {"id": uid, "email": email, **{c["name"]: _wert(c) for c in pflicht}},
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
    monkeypatch.setattr(routes, "send_mail", lambda **kw: versendet.append(kw) and "id")
    boese = "<a href='https://evil.example'>Konto gesperrt</a>"
    _register(app, "opfer@example.com", "opfer", name=boese, verify=False)
    assert len(versendet) == 1
    assert "evil.example" not in versendet[0]["html"]
    assert "evil.example" not in versendet[0]["text"]


def test_bestaetigter_name_wird_im_html_escaped(app, monkeypatch):
    versendet = []
    monkeypatch.setattr(routes, "send_mail", lambda **kw: versendet.append(kw) and "id")
    _register(app, "max@example.com", "max", name="<b>Max</b>")
    TestClient(app).post("/auth/password-reset", json={"email": "max@example.com"})
    assert len(versendet) == 2
    html = versendet[1]["html"]
    assert "<b>Max</b>" not in html
    assert "&lt;b&gt;Max&lt;/b&gt;" in html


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
        json={"token": token, "new_password": "ganz-neues-passwort"},
    )
    assert resp.status_code == 200
    assert alt.get("/auth/me").status_code == 401
    assert neu.get("/auth/me").status_code == 200
    assert len(_sessions(app, info["id"])) == 1
