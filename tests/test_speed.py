"""Tests für die Tempo-Kennzahlen (core/speed.py, PROJECT.md §3)."""

from datetime import datetime, timedelta, timezone

import pytest

from saddlequest.core.constants import (
    MAX_PLAUSIBLE_SPEED_MPS,
    MOVING_MIN_SPEED_MPS,
    TOP_SPEED_WINDOW_S,
)
from saddlequest.core.models import TrackPoint
from saddlequest.core.speed import (
    average_speed_mps,
    best_window_speed_mps,
    moving_time_s,
    speed_series_mps,
)

_START = datetime(2026, 1, 1, 10, 0, 0, tzinfo=timezone.utc)
_METERS_PER_DEG_LAT = 111_320.0


def _track(speed_mps: float, seconds: int) -> list[TrackPoint]:
    """Gerader 1-Hz-Track nach Norden mit konstantem Tempo."""
    step = speed_mps / _METERS_PER_DEG_LAT
    return [
        TrackPoint(
            time=_START + timedelta(seconds=i),
            latitude_deg=48.0 + i * step,
            longitude_deg=8.0,
        )
        for i in range(seconds + 1)
    ]


def _mit_stillstand(fahr_s: int, steh_s: int, speed_mps: float = 5.0) -> list[TrackPoint]:
    """Erst fahren, dann exakt stehen bleiben (gleiche Position)."""
    punkte = _track(speed_mps, fahr_s)
    letzte = punkte[-1]
    for i in range(1, steh_s + 1):
        punkte.append(
            TrackPoint(
                time=letzte.time + timedelta(seconds=i),
                latitude_deg=letzte.latitude_deg,
                longitude_deg=letzte.longitude_deg,
            )
        )
    return punkte


# --- Tempo-Serie ---------------------------------------------------------------


def test_serie_folgt_der_konvention():
    punkte = _track(5.0, 10)
    serie = speed_series_mps(punkte)
    assert len(serie) == len(punkte)
    assert serie[0] == 0.0  # erster Punkt hat kein Segment davor
    assert serie[5] == pytest.approx(5.0, rel=0.01)


def test_geraetetempo_schlaegt_positionsdeltas():
    # FIT/TCX liefern gefiltertes Geraetetempo: Track steht, Geraet meldet 8 m/s.
    punkte = [
        TrackPoint(
            time=_START + timedelta(seconds=i),
            latitude_deg=48.0,
            longitude_deg=8.0,
            speed_mps=8.0,
        )
        for i in range(10)
    ]
    assert speed_series_mps(punkte)[5] == pytest.approx(8.0)


def test_zeitluecke_zaehlt_als_stillstand():
    punkte = [
        TrackPoint(time=_START, latitude_deg=48.0, longitude_deg=8.0),
        TrackPoint(
            time=_START + timedelta(hours=2), latitude_deg=48.5, longitude_deg=8.0
        ),
    ]
    assert speed_series_mps(punkte)[1] == 0.0


def test_teleport_wird_verworfen():
    # Satelliten-Aussetzer: ~111 km in einer Sekunde.
    punkte = [
        TrackPoint(time=_START, latitude_deg=48.0, longitude_deg=8.0),
        TrackPoint(
            time=_START + timedelta(seconds=1), latitude_deg=49.0, longitude_deg=8.0
        ),
    ]
    assert speed_series_mps(punkte)[1] == 0.0


# --- Hoechstgeschwindigkeit ----------------------------------------------------


def test_spitze_findet_den_sprint():
    # 20 s ruhig, dann 6 s Sprint — das 5-s-Fenster muss ihn sehen.
    punkte = _track(5.0, 20)
    letzte = punkte[-1]
    sprint_step = 14.0 / _METERS_PER_DEG_LAT
    for i in range(1, 7):
        punkte.append(
            TrackPoint(
                time=letzte.time + timedelta(seconds=i),
                latitude_deg=letzte.latitude_deg + i * sprint_step,
                longitude_deg=8.0,
            )
        )
    assert best_window_speed_mps(punkte, TOP_SPEED_WINDOW_S) == pytest.approx(
        14.0, rel=0.05
    )


def test_spitze_ignoriert_einen_gps_aussetzer():
    # DAS ist der Grund fuer das Fenster: Ein roher Maximalwert stuende hier bei
    # ueber 700 km/h. Das 5-s-Mittel darf davon fast nichts uebrig lassen.
    punkte = _track(5.0, 60)
    kaputt = punkte[30]
    punkte[30] = TrackPoint(
        time=kaputt.time,
        latitude_deg=kaputt.latitude_deg + 0.002,  # ~220 m in einer Sekunde
        longitude_deg=kaputt.longitude_deg,
    )
    spitze = best_window_speed_mps(punkte, TOP_SPEED_WINDOW_S)
    assert spitze is not None
    assert spitze < 3 * 5.0  # weit unter dem Rohwert des Sprungs


def test_spitze_deckelt_bei_der_plausibilitaetsgrenze():
    # Jedes Segment unplausibel -> alles 0, keine Fantasie-Spitze.
    punkte = _track(MAX_PLAUSIBLE_SPEED_MPS + 20.0, 30)
    assert best_window_speed_mps(punkte, TOP_SPEED_WINDOW_S) == pytest.approx(0.0)


def test_zu_kurze_fahrt_hat_keine_spitze():
    assert best_window_speed_mps(_track(5.0, 2), TOP_SPEED_WINDOW_S) is None
    assert best_window_speed_mps(_track(5.0, 0), TOP_SPEED_WINDOW_S) is None


def test_dasselbe_fenster_zwei_massstaebe():
    # 5 s fuer den Sprint, 60 s fuer den Wander-Riegel — dieselbe Funktion.
    punkte = _track(3.0, 120)
    assert best_window_speed_mps(punkte, 5) == pytest.approx(3.0, rel=0.02)
    assert best_window_speed_mps(punkte, 60) == pytest.approx(3.0, rel=0.02)


# --- Bewegungszeit -------------------------------------------------------------


def test_durchgehende_fahrt_ist_ganz_bewegung():
    # Toleranz fuer das Glaettungsfenster am Serienanfang.
    assert moving_time_s(_track(5.0, 100)) == pytest.approx(100.0, abs=6)


def test_stillstand_zaehlt_nicht_als_bewegung():
    bewegt = moving_time_s(_mit_stillstand(fahr_s=60, steh_s=60))
    assert bewegt < 75.0  # die Standzeit ist raus
    assert bewegt > 50.0  # die Fahrzeit ist drin


def test_zu_langsam_ist_kein_fahren():
    # Unter MOVING_MIN_SPEED_MPS schiebt man bestenfalls.
    assert moving_time_s(_track(MOVING_MIN_SPEED_MPS / 2, 100)) == 0.0


def test_einzelpunkt_hat_keine_bewegungszeit():
    assert moving_time_s(_track(5.0, 0)) == 0.0
    assert moving_time_s([]) == 0.0


# --- Netto-Schnitt -------------------------------------------------------------


def test_schnitt_rechnet_gegen_die_bewegungszeit():
    assert average_speed_mps(30_000.0, 3600.0) == pytest.approx(8.333, rel=0.01)


def test_schnitt_ohne_bewegung_ist_keiner():
    # Nicht 0 km/h behaupten, sondern zugeben: nichts zu mitteln (§3).
    assert average_speed_mps(30_000.0, 0.0) is None


def test_pause_drueckt_den_netto_schnitt_nicht():
    # Der Grund fuer netto: 60 s fahren + 60 s Baeckerei. Brutto waere der
    # Schnitt halbiert, obwohl niemand langsamer gefahren ist.
    punkte = _mit_stillstand(fahr_s=60, steh_s=60)
    strecke = 5.0 * 60
    brutto = strecke / (punkte[-1].time - punkte[0].time).total_seconds()
    netto = average_speed_mps(strecke, moving_time_s(punkte))
    assert brutto == pytest.approx(2.5, rel=0.05)
    assert netto is not None
    assert netto > 4.0
