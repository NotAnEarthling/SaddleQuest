"""Tests für die Gewichts-Check-in-Fällig-Logik (PROJECT.md §16)."""

from datetime import datetime, timedelta, timezone

from saddlequest.core.checkin import weight_checkin_due
from saddlequest.core.constants import WEIGHT_CHECKIN_INTERVAL_DAYS

NOW = datetime(2026, 10, 7, 12, 0, 0, tzinfo=timezone.utc)


def test_nie_bestaetigt_ist_faellig():
    assert weight_checkin_due(None, NOW) is True


def test_frisch_bestaetigt_ist_nicht_faellig():
    kuerzlich = NOW - timedelta(days=1)
    assert weight_checkin_due(kuerzlich, NOW) is False


def test_genau_an_der_schwelle_ist_faellig():
    grenze = NOW - timedelta(days=WEIGHT_CHECKIN_INTERVAL_DAYS)
    assert weight_checkin_due(grenze, NOW) is True


def test_knapp_unter_der_schwelle_ist_nicht_faellig():
    knapp_drunter = NOW - timedelta(days=WEIGHT_CHECKIN_INTERVAL_DAYS - 1)
    assert weight_checkin_due(knapp_drunter, NOW) is False


def test_lange_her_ist_faellig():
    laengst = NOW - timedelta(days=365)
    assert weight_checkin_due(laengst, NOW) is True
