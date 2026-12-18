"""Zeit in Zone 2 aus Messdaten (core/zones) — Grundlage der echten Zonen-Quests."""

from datetime import datetime, timedelta, timezone

import pytest

from saddlequest.core.zones import zone2_seconds_hr, zone2_seconds_power

T0 = datetime(2026, 12, 18, 9, 0, tzinfo=timezone.utc)


def _times(n: int, step_s: int = 1) -> list[datetime]:
    return [T0 + timedelta(seconds=i * step_s) for i in range(n)]


def test_konstante_watt_in_zone2_zaehlen_voll():
    # 65 % FTP liegt mitten in Zone 2 (56–75 %).
    watts = [130.0] * 601
    assert zone2_seconds_power(watts, _times(601), ftp_w=200.0) == pytest.approx(600)


def test_watt_ueber_der_zone_zaehlen_nicht():
    watts = [180.0] * 601  # 90 % FTP = Zone 3/4
    assert zone2_seconds_power(watts, _times(601), ftp_w=200.0) == 0


def test_watt_unter_der_zone_zaehlen_nicht():
    watts = [80.0] * 601  # 40 % FTP = Erholung
    assert zone2_seconds_power(watts, _times(601), ftp_w=200.0) == 0


def test_kurze_rollphasen_zerreissen_die_zone_nicht():
    # 3 s Freilauf (0 W) alle 30 s: die 30-s-Glättung hält den Schnitt in Zone 2.
    watts = [0.0 if i % 30 < 3 else 140.0 for i in range(901)]
    seconds = zone2_seconds_power(watts, _times(901), ftp_w=200.0)
    assert seconds >= 0.9 * 900


def test_pausen_zaehlen_nicht_als_zonenzeit():
    # Zwei Messpunkte 10 Minuten auseinander (Auto-Pause): keine Zonenzeit.
    times = [T0, T0 + timedelta(minutes=10)]
    assert zone2_seconds_power([130.0, 130.0], times, ftp_w=200.0) == 0
    assert zone2_seconds_hr([125.0, 125.0], times, lthr_bpm=145.0) == 0


def test_puls_in_zone2():
    # Z2 nach LTHR 150: 121,5–133,5 bpm.
    hr = [128.0] * 301
    assert zone2_seconds_hr(hr, _times(301), lthr_bpm=150.0) == pytest.approx(300)
    assert zone2_seconds_hr([145.0] * 301, _times(301), lthr_bpm=150.0) == 0


def test_schwelle_muss_positiv_sein():
    with pytest.raises(ValueError):
        zone2_seconds_power([100.0, 100.0], _times(2), ftp_w=0)
    with pytest.raises(ValueError):
        zone2_seconds_hr([100.0, 100.0], _times(2), lthr_bpm=0)
