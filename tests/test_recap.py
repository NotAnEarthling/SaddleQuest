"""Tests für den Monats-Rückblick (§11) — jede Zahl aus echten Fahrten."""

from datetime import date

from saddlequest.core.constants import DAILY_XP_CAP
from saddlequest.core.recap import (
    RecapRide,
    month_bounds,
    monthly_recap,
    months_with_rides,
    previous_month,
)


def _ride(day: date, *, dist_m=20000.0, ascent=100.0, moving_s=3600.0, effort=50.0, w=180.0, top=10.0):
    return RecapRide(
        day=day,
        distance_m=dist_m,
        ascent_m=ascent,
        moving_time_s=moving_s,
        effort_score=effort,
        best_20min_w=w,
        top_speed_mps=top,
    )


def test_monatsgrenzen_sind_halboffen():
    assert month_bounds(2026, 7) == (date(2026, 7, 1), date(2026, 8, 1))
    assert month_bounds(2026, 12) == (date(2026, 12, 1), date(2027, 1, 1))


def test_vormonat_springt_ueber_den_jahreswechsel():
    assert previous_month(2026, 1) == (2025, 12)
    assert previous_month(2026, 7) == (2026, 6)


def test_nur_fahrten_des_monats_zaehlen():
    rides = [
        _ride(date(2026, 6, 30)),  # Vormonat
        _ride(date(2026, 7, 1)),
        _ride(date(2026, 7, 31)),
        _ride(date(2026, 8, 1)),  # Folgemonat
    ]
    recap = monthly_recap(rides, 2026, 7)
    assert recap.metrics.ride_count == 2
    assert recap.has_rides is True


def test_kennzahlen_summieren_richtig():
    rides = [
        _ride(date(2026, 7, 2), dist_m=30000.0, ascent=200.0, moving_s=5400.0),
        _ride(date(2026, 7, 5), dist_m=10000.0, ascent=50.0, moving_s=1800.0),
    ]
    m = monthly_recap(rides, 2026, 7).metrics
    assert m.distance_km == 40.0
    assert m.ascent_m == 250.0
    assert m.moving_hours == 2.0  # (5400 + 1800) / 3600


def test_xp_wird_je_tag_gedeckelt():
    # Zwei harte Fahrten am selben Tag: zusammen über dem Cap → auf den Cap
    # gedeckelt (§14). An verschiedenen Tagen zählen beide voll.
    ein_tag = [
        _ride(date(2026, 7, 3), effort=150.0),
        _ride(date(2026, 7, 3), effort=150.0),
    ]
    assert monthly_recap(ein_tag, 2026, 7).metrics.xp == DAILY_XP_CAP

    zwei_tage = [
        _ride(date(2026, 7, 3), effort=120.0),
        _ride(date(2026, 7, 4), effort=120.0),
    ]
    assert monthly_recap(zwei_tage, 2026, 7).metrics.xp == 240.0


def test_bester_moment_nimmt_die_maxima():
    rides = [
        _ride(date(2026, 7, 2), dist_m=40000.0, ascent=300.0, w=200.0, top=12.0),
        _ride(date(2026, 7, 9), dist_m=80000.0, ascent=150.0, w=260.0, top=18.0),
    ]
    best = monthly_recap(rides, 2026, 7).best
    assert best.longest_ride_km == 80.0
    assert best.most_ascent_m == 300.0  # einzelne Fahrt, nicht die Summe
    assert best.best_20min_w == 260.0
    assert best.top_speed_kmh == 18.0 * 3.6


def test_leerer_monat_ist_ehrlich_leer():
    recap = monthly_recap([_ride(date(2026, 6, 15))], 2026, 7)
    assert recap.has_rides is False
    assert recap.metrics.ride_count == 0
    assert recap.metrics.distance_km == 0.0
    # Kein Höhepunkt aus dem Nichts — alle Felder null.
    assert recap.best.longest_ride_km is None
    assert recap.best.best_20min_w is None


def test_fehlende_werte_kippen_den_rueckblick_nicht():
    # Bestandsfahrt ohne Watt/Bewegung/Höhe: zählt in Distanz/Fahrtzahl, aber
    # trübt die Höhepunkte nicht mit einer erfundenen Null.
    rides = [
        RecapRide(date(2026, 7, 4), 15000.0, None, None, 40.0, None, None),
    ]
    recap = monthly_recap(rides, 2026, 7)
    assert recap.metrics.ride_count == 1
    assert recap.metrics.distance_km == 15.0
    assert recap.metrics.ascent_m == 0.0
    assert recap.metrics.moving_hours == 0.0
    assert recap.best.best_20min_w is None
    assert recap.best.longest_ride_km == 15.0


def test_vormonat_wird_mitgeliefert():
    rides = [
        _ride(date(2026, 6, 10), dist_m=50000.0),
        _ride(date(2026, 7, 10), dist_m=20000.0),
    ]
    recap = monthly_recap(rides, 2026, 7)
    assert recap.metrics.distance_km == 20.0
    assert recap.previous.distance_km == 50.0  # Juni, für den Vergleich


def test_monate_mit_fahrten_neueste_zuerst():
    rides = [
        _ride(date(2026, 5, 3)),
        _ride(date(2026, 7, 1)),
        _ride(date(2026, 7, 20)),
        _ride(date(2025, 12, 30)),
    ]
    assert months_with_rides(rides) == [(2026, 7), (2026, 5), (2025, 12)]
