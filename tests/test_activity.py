"""Tests für die Sportart-/Radfahrt-Prüfung (core/activity.py, PROJECT.md §3/§7)."""

from datetime import datetime, timedelta, timezone

import pytest

from saddlequest.core.activity import (
    SportVerdict,
    best_minute_speed_mps,
    implausible_avg_speed_mps,
    is_ebike_sport,
    non_cycling_reason,
    sport_verdict,
)
from saddlequest.core.constants import CYCLING_MIN_BEST_MINUTE_MPS, MAX_PLAUSIBLE_AVG_SPEED_MPS
from saddlequest.core.models import Ride, TrackPoint

_START = datetime(2026, 1, 1, 10, 0, 0, tzinfo=timezone.utc)
_METERS_PER_DEG_LAT = 111_320.0


def _track(speed_mps: float, seconds: int) -> tuple[TrackPoint, ...]:
    """Gerader 1-Hz-Track nach Norden mit konstantem Tempo (neutrale Koordinaten)."""
    step_deg = speed_mps / _METERS_PER_DEG_LAT
    return tuple(
        TrackPoint(
            time=_START + timedelta(seconds=i),
            latitude_deg=48.0 + i * step_deg,
            longitude_deg=8.0,
        )
        for i in range(seconds + 1)
    )


# --- E-Bike-Deklaration (§6/§8) -------------------------------------------------


@pytest.mark.parametrize(
    "sport",
    [
        "e_racebike",  # Komoot
        "e_mtb",  # Komoot
        "e_touringbicycle",  # Komoot
        "EBikeRide",  # Strava
        "EMountainBikeRide",  # Strava
        "Pedelec",  # deutsches Vokabular
    ],
)
def test_ebike_deklaration_wird_erkannt(sport):
    assert is_ebike_sport(sport) is True


@pytest.mark.parametrize(
    "sport",
    [
        None,
        "",
        "racebike",
        "mtb_easy",
        "cycling",
        "Biking",
        "ride_easy",  # enthält "e_" als SUBSTRING — darf nicht zünden (Präfix-Regel)
    ],
)
def test_muskelantrieb_wird_nicht_als_ebike_markiert(sport):
    assert is_ebike_sport(sport) is False


# --- Metadaten-Prüfung ---------------------------------------------------------


@pytest.mark.parametrize(
    "sport",
    [
        "racebike",  # Komoot
        "mtb_easy",  # Komoot
        "touringbicycle",  # Komoot
        "e_racebike",  # Komoot E-Bike (eigene Liga ist ein anderes Thema, §8/§13)
        "cycling",  # FIT-Enum / Garmin
        "Biking",  # TCX-Attribut
        "road_biking",  # Garmin
        "EBikeRide",  # Strava
        "Ride",  # Strava
    ],
)
def test_bekannte_rad_sportarten(sport):
    assert sport_verdict(sport) is SportVerdict.CYCLING


@pytest.mark.parametrize(
    "sport",
    [
        "hike",  # Komoot
        "hiking",  # Garmin
        "jogging",  # Komoot
        "running",  # Strava/Garmin
        "TrailRun",  # Strava
        "Walk",  # Strava
        "nordicwalking",  # Komoot
        "mountaineering",
        "swimming",
        "skitour",
        "snowshoe",
        "climbing",
        "kayaking",
        "rowing",
        "skating",
    ],
)
def test_bekannte_nicht_rad_sportarten(sport):
    assert sport_verdict(sport) is SportVerdict.NON_CYCLING


@pytest.mark.parametrize(
    "sport",
    [
        None,
        "",
        "   ",
        "1",  # Strava exportiert die Sportart teils als blanke Zahl
        "9",
        "geocaching",
        "Other",  # TCX-Sport kennt nur Biking/Running/Other
    ],
)
def test_unbekannte_sportart_gilt_als_unbekannt(sport):
    # Offenes Vokabular: Was wir nicht kennen, lehnen wir nicht ab (§7).
    assert sport_verdict(sport) is SportVerdict.UNKNOWN


def test_einrad_gilt_als_rad():
    # "unicycle" trifft den Stamm "cycl". Kein Versehen, sondern die
    # konservative Richtung: im Zweifel annehmen (§7).
    assert sport_verdict("unicycle") is SportVerdict.CYCLING


def test_gross_kleinschreibung_und_leerraum_egal():
    assert sport_verdict("RACEBIKE") is SportVerdict.CYCLING
    assert sport_verdict("  Hiking  ") is SportVerdict.NON_CYCLING


def test_rad_stichwort_schlaegt_nicht_rad_stichwort():
    # "bike_run_brick" trägt beide Stichwörter — die konservative Richtung
    # (§7) verlangt, dass es als Rad durchgeht statt abgewiesen zu werden.
    assert sport_verdict("bike_run_brick") is SportVerdict.CYCLING


# --- Tempo-Riegel --------------------------------------------------------------


def test_wanderung_wird_am_tempo_erkannt():
    # 1,5 m/s = 5,4 km/h über 5 Minuten: Wandertempo, keine Sportart deklariert.
    ride = Ride(points=_track(1.5, 300), sport=None)
    reason = non_cycling_reason(ride)
    assert reason is not None
    assert "schnellsten Minute" in reason
    # Der gemessene Wert steht im Text (§16: Standardwerte einsehbar), und zwar
    # mit deutschem Dezimalkomma.
    assert "5,4 km/h" in reason


def test_echte_fahrt_kommt_durch():
    ride = Ride(points=_track(6.0, 300), sport=None)  # 21,6 km/h
    assert non_cycling_reason(ride) is None


def test_schwelle_ist_die_grenze():
    drunter = Ride(points=_track(CYCLING_MIN_BEST_MINUTE_MPS - 0.3, 300), sport=None)
    drueber = Ride(points=_track(CYCLING_MIN_BEST_MINUTE_MPS + 0.3, 300), sport=None)
    assert non_cycling_reason(drunter) is not None
    assert non_cycling_reason(drueber) is None


def test_zu_kurz_zum_urteilen_wird_angenommen():
    # 30 s ergeben kein 60-s-Fenster -> kein Urteil -> annehmen (§7).
    ride = Ride(points=_track(1.0, 30), sport=None)
    assert best_minute_speed_mps(ride.points) is None
    assert non_cycling_reason(ride) is None


def test_einzelner_punkt_wird_angenommen():
    ride = Ride(points=_track(1.0, 0), sport=None)
    assert best_minute_speed_mps(ride.points) is None
    assert non_cycling_reason(ride) is None


def test_deklariertes_rad_umgeht_den_tempo_riegel():
    # Echte Fahrt mit langer Schiebepassage: Die Metadaten sind belastbar,
    # der Tempo-Riegel wäre hier nur eine zweite Chance auf einen Fehlalarm.
    ride = Ride(points=_track(1.0, 300), sport="racebike")
    assert non_cycling_reason(ride) is None


def test_deklarierte_wanderung_braucht_kein_tempo():
    # Auch zügig unterwegs (Trailrun bergab) bleibt es Nicht-Rad.
    ride = Ride(points=_track(6.0, 300), sport="hiking")
    reason = non_cycling_reason(ride)
    assert reason is not None
    assert "hiking" in reason


def test_teleport_erzeugt_keine_schnelle_minute():
    # GPS-Aussetzer mitten in einer Wanderung: Ein einzelnes Segment jenseits
    # von MAX_PLAUSIBLE_SPEED_MPS darf die Datei nicht durchwinken.
    points = list(_track(1.5, 300))
    sprung = points[150]
    points[150] = TrackPoint(
        time=sprung.time,
        latitude_deg=sprung.latitude_deg + 1.0,  # ~111 km in einer Sekunde
        longitude_deg=sprung.longitude_deg,
    )
    ride = Ride(points=tuple(points), sport=None)
    assert non_cycling_reason(ride) is not None


def test_stopps_zaehlen_nicht_als_bewegung():
    # Wanderung mit zwei Stunden Rast: Die Pause darf das Urteil nicht kippen,
    # gewertet wird die schnellste Minute der Bewegung.
    unterwegs = _track(1.5, 300)
    nach_der_rast = tuple(
        TrackPoint(
            time=p.time + timedelta(hours=2),
            latitude_deg=p.latitude_deg,
            longitude_deg=p.longitude_deg,
        )
        for p in unterwegs
    )
    ride = Ride(points=unterwegs + nach_der_rast, sport=None)
    assert non_cycling_reason(ride) is not None


def test_geraetetempo_schlaegt_positionsdeltas():
    # FIT/TCX liefern gefiltertes Gerätetempo. Track steht (alle Punkte auf
    # derselben Position), das Gerät meldet 8 m/s -> es zählt das Gerät.
    points = tuple(
        TrackPoint(
            time=_START + timedelta(seconds=i),
            latitude_deg=48.0,
            longitude_deg=8.0,
            speed_mps=8.0,
        )
        for i in range(121)
    )
    assert best_minute_speed_mps(points) == pytest.approx(8.0)
    assert non_cycling_reason(Ride(points=points, sport=None)) is None


# --- Plausibilitäts-Riegel: unmöglich schneller Brutto-Schnitt (§3) ------------


def test_implausibler_schnitt_wird_erkannt():
    # 40 km in 20 Minuten = 120 km/h Ø — kaputt/fehlskaliert oder ein Fahrzeug.
    assert implausible_avg_speed_mps(40_000, 20 * 60) is not None


def test_normaler_schnitt_bleibt_plausibel():
    # 40 km in 90 Minuten ≈ 26,7 km/h — eine ganz normale Ausfahrt.
    assert implausible_avg_speed_mps(40_000, 90 * 60) is None


def test_kein_urteil_ohne_dauer():
    # Ohne Dauer lässt sich nichts mitteln -> annehmen, nicht abweisen (§7).
    assert implausible_avg_speed_mps(10_000, 0) is None


def test_schnitt_riegel_ist_scharf_an_der_schwelle():
    # Exakt an der Schwelle gilt noch als plausibel (strikt >-Vergleich); ein
    # Prozent darüber fällt.
    dist_an_grenze = MAX_PLAUSIBLE_AVG_SPEED_MPS * 600  # 10 min bei genau MAX
    assert implausible_avg_speed_mps(dist_an_grenze, 600) is None
    assert implausible_avg_speed_mps(dist_an_grenze * 1.01, 600) is not None


def test_schnitt_riegel_gegen_36x_fehlskalierung():
    # Der klassische Fehler: km/h als m/s gelesen (Faktor 3,6). Eine reale
    # 30-km/h-Fahrt (12,5 km in 25 min) würde so zu 108 km/h Ø -> muss hängen.
    echte_distanz_m, dauer_s = 12_500, 25 * 60
    assert implausible_avg_speed_mps(echte_distanz_m, dauer_s) is None
    assert implausible_avg_speed_mps(echte_distanz_m * 3.6, dauer_s) is not None
