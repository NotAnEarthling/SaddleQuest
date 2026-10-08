"""Tests für den Konto-Aufräum-Job (db/cleanup.py, §17 Pflicht-Verifizierung).

Läuft direkt gegen eine frische SQLite-Datei (wie db/migrate.py es tut) — kein
FastAPI-App nötig, delete_unverified() ist reine DB-Logik."""

from datetime import datetime, timedelta

import pytest
from sqlalchemy.orm import sessionmaker

from saddlequest.db.cleanup import VERIFY_GRACE_DAYS, delete_unverified
from saddlequest.db.migrate import upgrade_head
from saddlequest.db.models import User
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
