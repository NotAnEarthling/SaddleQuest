"""Tests für den Konto-Aufräum-Job (db/cleanup.py, §17 Pflicht-Verifizierung).

Läuft direkt gegen eine frische SQLite-Datei (wie db/migrate.py es tut) — kein
FastAPI-App nötig, delete_unverified() ist reine DB-Logik."""

from datetime import datetime, timedelta

import pytest
from sqlalchemy.orm import sessionmaker

from saddlequest.db.cleanup import VERIFY_GRACE_DAYS, delete_unverified, purge_expired_tokens
from saddlequest.db.migrate import upgrade_head
from saddlequest.db.models import AuthSession, EmailVerificationToken, PasswordResetToken, User
from saddlequest.db.session import make_engine

NOW = datetime(2026, 10, 15, 12, 0, 0)


@pytest.fixture()
def database_url(tmp_path) -> str:
    url = f"sqlite:///{tmp_path / 'cleanup.db'}"
    upgrade_head(url)
    return url


def _make_user(
    session,
    *,
    created_at,
    email_verified_at=None,
    verification_exempt=False,
    email="a@example.com",
    username="user",
) -> int:
    user = User(
        email=email,
        username=username,
        password_hash="x",
        created_at=created_at,
        name="Test",
        rider_weight_kg=70.0,
        sex="male",
        birth_year=1990,
        email_verified_at=email_verified_at,
        verification_exempt=verification_exempt,
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return user.id


def test_loescht_unbestaetigtes_ueberfaelliges_konto(database_url):
    session_factory = sessionmaker(make_engine(database_url), expire_on_commit=False)
    with session_factory() as session:
        uid = _make_user(session, created_at=NOW - timedelta(days=VERIFY_GRACE_DAYS + 1))

    assert delete_unverified(database_url, now=NOW) == 1
    with session_factory() as session:
        assert session.get(User, uid) is None


def test_verschont_konto_innerhalb_der_gnadenfrist(database_url):
    session_factory = sessionmaker(make_engine(database_url), expire_on_commit=False)
    with session_factory() as session:
        uid = _make_user(session, created_at=NOW - timedelta(days=VERIFY_GRACE_DAYS - 1))

    assert delete_unverified(database_url, now=NOW) == 0
    with session_factory() as session:
        assert session.get(User, uid) is not None


def test_verschont_bestandskonto_trotz_ueberfaelligkeit(database_url):
    """Der Kern von "Alte haben Glück": verification_exempt schützt auch bei
    einem seit Jahren unbestätigten Konto (ein echtes Bestandskonto)."""
    session_factory = sessionmaker(make_engine(database_url), expire_on_commit=False)
    with session_factory() as session:
        uid = _make_user(
            session, created_at=NOW - timedelta(days=365), verification_exempt=True
        )

    assert delete_unverified(database_url, now=NOW) == 0
    with session_factory() as session:
        assert session.get(User, uid) is not None


def test_verschont_bestaetigtes_konto(database_url):
    session_factory = sessionmaker(make_engine(database_url), expire_on_commit=False)
    with session_factory() as session:
        uid = _make_user(
            session,
            created_at=NOW - timedelta(days=VERIFY_GRACE_DAYS + 1),
            email_verified_at=NOW - timedelta(days=1),
        )

    assert delete_unverified(database_url, now=NOW) == 0
    with session_factory() as session:
        assert session.get(User, uid) is not None


def test_verschont_intern_angelegte_konten_ohne_created_at(database_url):
    """created_at=NULL = rein intern angelegte, profil-only Nutzer — nie über
    die echte Registrierung entstanden, kein Konto, das je eine Bestätigungs-
    Mail bekommen hätte."""
    session_factory = sessionmaker(make_engine(database_url), expire_on_commit=False)
    with session_factory() as session:
        uid = _make_user(session, created_at=None)

    assert delete_unverified(database_url, now=NOW) == 0
    with session_factory() as session:
        assert session.get(User, uid) is not None


# --- Abgelaufene Sitzungen und Mail-Tokens ----------------------------------

_BEFRISTET = (AuthSession, EmailVerificationToken, PasswordResetToken)


def _add_token(session, model, token: str, user_id: int, expires_at) -> None:
    session.add(
        model(token=token, user_id=user_id, created_at=NOW - timedelta(days=30), expires_at=expires_at)
    )


def test_loescht_abgelaufene_tokens_und_behaelt_gueltige(database_url):
    session_factory = sessionmaker(make_engine(database_url), expire_on_commit=False)
    with session_factory() as session:
        uid = _make_user(session, created_at=NOW - timedelta(days=30), verification_exempt=True)
        for model in _BEFRISTET:
            _add_token(session, model, f"{model.__tablename__}-alt", uid, NOW - timedelta(seconds=1))
            _add_token(session, model, f"{model.__tablename__}-neu", uid, NOW + timedelta(hours=1))
        session.commit()

    counts = purge_expired_tokens(database_url, now=NOW)
    assert counts == {
        "sessions": 1,
        "email_verification_tokens": 1,
        "password_reset_tokens": 1,
    }
    with session_factory() as session:
        for model in _BEFRISTET:
            reste = [row.token for row in session.query(model).all()]
            # Gültige Sitzungen bleiben: niemand wird durch den Job abgemeldet.
            assert reste == [f"{model.__tablename__}-neu"]
        assert session.get(User, uid) is not None

    # Idempotent: ein zweiter Lauf findet nichts mehr.
    assert sum(purge_expired_tokens(database_url, now=NOW).values()) == 0


def test_kontoloeschung_raeumt_offene_mail_tokens_mit_ab(database_url):
    """purge_user (Selbstlöschung, Admin, Aufräum-Job) darf keine verwaisten
    Token-Zeilen mit der user_id zurücklassen (SQLite: kein FK-Cascade)."""
    session_factory = sessionmaker(make_engine(database_url), expire_on_commit=False)
    with session_factory() as session:
        uid = _make_user(session, created_at=NOW - timedelta(days=VERIFY_GRACE_DAYS + 1))
        for model in _BEFRISTET:
            _add_token(session, model, f"{model.__tablename__}-x", uid, NOW + timedelta(days=1))
        session.commit()

    assert delete_unverified(database_url, now=NOW) == 1
    with session_factory() as session:
        for model in _BEFRISTET:
            assert session.query(model).filter(model.user_id == uid).count() == 0
