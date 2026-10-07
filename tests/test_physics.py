"""Tests für das Physik-Modell (Schritt 2) — gegen von Hand nachgerechnete Werte.

Handrechnung Referenzfall „flach, Rennrad":
    v = 5 m/s, m = 85 kg, Crr = 0.005, CdA = 0.35, ρ = 1.225, g = 9.81
    Rollen:  0.005 · 85 · 9.81 · cos(0) · 5      = 20.846 W
    Luft:    0.5 · 1.225 · 0.35 · 5³             = 26.797 W
    Steigung: 0                                   =  0     W
    Summe                                         = 47.643 W

Handrechnung „5 % Anstieg, Gravel compacted":
    v = 3 m/s, m = 90 kg, Crr = 0.016, CdA = 0.42
    θ = atan(0.05) → cos θ = 0.998752, sin θ = 0.049938
    Rollen:  0.016 · 90 · 9.81 · 0.998752 · 3    =  42.326 W
    Luft:    0.5 · 1.225 · 0.42 · 27             =   6.946 W
    Steigung: 90 · 9.81 · 0.049938 · 3           = 132.270 W
    Summe                                         = 181.542 W
"""

from datetime import datetime, timedelta, timezone

import pytest

from saddlequest.core.constants import BikeType, Surface
from saddlequest.core.models import TrackPoint
from saddlequest.core.physics import (
    PhysicsParams,
    estimate_power_w,
    estimate_ride_power,
    params_for,
)

T0 = datetime(2026, 7, 1, 10, 0, 0, tzinfo=timezone.utc)


def _pt(seconds: float, lat: float, ele: float | None = None, speed: float | None = None):
    return TrackPoint(
        time=T0 + timedelta(seconds=seconds),
        latitude_deg=lat,
        longitude_deg=13.0,
        elevation_m=ele,
        speed_mps=speed,
    )


# --- estimate_power_w: handgerechnete Beispielwerte ---------------------------


def test_flachfahrt_rennrad_handrechnung():
    params = PhysicsParams(total_mass_kg=85.0, crr=0.005, cda_m2=0.35)
    assert estimate_power_w(5.0, 0.0, params) == pytest.approx(47.643, abs=0.01)


def test_anstieg_gravel_handrechnung():
    params = PhysicsParams(total_mass_kg=90.0, crr=0.016, cda_m2=0.42)
    assert estimate_power_w(3.0, 0.05, params) == pytest.approx(181.542, abs=0.01)


def test_bergab_wird_auf_null_geklemmt():
    # Steile Abfahrt: Hangabtrieb übersteigt Roll- + Luftwiderstand deutlich.
    params = PhysicsParams(total_mass_kg=85.0, crr=0.005, cda_m2=0.35)
    assert estimate_power_w(10.0, -0.08, params) == 0.0


def test_stillstand_ist_null_watt():
    params = PhysicsParams(total_mass_kg=85.0, crr=0.005, cda_m2=0.35)
    assert estimate_power_w(0.0, 0.0, params) == 0.0


def test_bergauf_kostet_mehr_als_flach():
    params = PhysicsParams(total_mass_kg=85.0, crr=0.005, cda_m2=0.35)
    assert estimate_power_w(5.0, 0.04, params) > estimate_power_w(5.0, 0.0, params)


# --- Windkorrektur (§20, 07.10.2026) -------------------------------------------


def test_kein_wind_aendert_nichts():
    # headwind_mps=0 (Default) muss exakt die alte Formel reproduzieren.
    params = PhysicsParams(total_mass_kg=85.0, crr=0.005, cda_m2=0.35)
    assert estimate_power_w(5.0, 0.0, params, headwind_mps=0.0) == pytest.approx(47.643, abs=0.01)


def test_gegenwind_kostet_mehr():
    params = PhysicsParams(total_mass_kg=85.0, crr=0.005, cda_m2=0.35)
    ohne = estimate_power_w(5.0, 0.0, params)
    mit_gegenwind = estimate_power_w(5.0, 0.0, params, headwind_mps=3.0)
    assert mit_gegenwind > ohne
    # Handrechnung: v_Luft = 8 m/s, Luftterm = 0.5*1.225*0.35*8*8*5 = 68.6 W
    # Rollen bleibt 20.846 W -> Summe 89.446 W.
    assert mit_gegenwind == pytest.approx(89.446, abs=0.01)


def test_rueckenwind_kostet_weniger():
    params = PhysicsParams(total_mass_kg=85.0, crr=0.005, cda_m2=0.35)
    ohne = estimate_power_w(5.0, 0.0, params)
    mit_rueckenwind = estimate_power_w(5.0, 0.0, params, headwind_mps=-3.0)
    assert mit_rueckenwind < ohne
    # v_Luft = 2 m/s, Luftterm = 0.5*1.225*0.35*2*2*5 = 4.2875 W
    # Rollen 20.846 W -> Summe 25.134 W.
    assert mit_rueckenwind == pytest.approx(25.134, abs=0.01)


def test_starker_rueckenwind_schiebt_an_statt_zu_bremsen():
    # Rückenwind staerker als das eigene Tempo: v_Luft wird negativ, der
    # Luftterm MUSS negativ werden (Wind schiebt), nicht einfach klein positiv
    # (was ein v_Luft**2 ohne Vorzeichen faelschlich ergaebe).
    params = PhysicsParams(total_mass_kg=85.0, crr=0.005, cda_m2=0.35)
    # v_Luft = 5 - 10 = -5 m/s -> Luftterm = 0.5*1.225*0.35*(-5)*5*5 = -53.59 W
    # Rollen 20.846 W -> Summe 20.846-53.59 < 0 -> auf 0 geklemmt.
    assert estimate_power_w(5.0, 0.0, params, headwind_mps=-10.0) == 0.0


def test_ride_power_ohne_headwind_unveraendert():
    pts = [_pt(0, 52.0, 30.0), _pt(10, 52.00045, 30.0)]
    ohne_param = estimate_ride_power(pts, PARAMS)
    mit_none = estimate_ride_power(pts, PARAMS, headwind_mps=[None, None])
    assert ohne_param == mit_none


def test_ride_power_headwind_pro_segment():
    pts = [
        _pt(0, 52.0, 30.0),
        _pt(10, 52.0008, 30.0, speed=8.0),
        _pt(20, 52.0016, 30.0, speed=8.0),
    ]
    headwind = [None, 4.0, None]  # zweites Segment Gegenwind, drittes unbekannt
    watts = estimate_ride_power(pts, PARAMS, headwind_mps=headwind)
    assert watts[1] == pytest.approx(estimate_power_w(8.0, 0.0, PARAMS, 4.0), rel=1e-6)
    assert watts[2] == pytest.approx(estimate_power_w(8.0, 0.0, PARAMS), rel=1e-6)
    assert watts[1] > watts[2]


def test_headwind_laenge_muss_passen():
    pts = [_pt(0, 52.0, 30.0), _pt(10, 52.00045, 30.0)]
    with pytest.raises(ValueError, match="genauso lang"):
        estimate_ride_power(pts, PARAMS, headwind_mps=[None])


# --- params_for: Startwerte aus PROJECT.md §8 ---------------------------------


def test_params_aus_radtyp_und_untergrund():
    p = params_for(BikeType.GRAVEL, Surface.GRAVEL_COMPACTED, total_mass_kg=92.0)
    assert p.crr == pytest.approx(0.016)
    assert p.cda_m2 == pytest.approx(0.42)
    assert p.total_mass_kg == 92.0


def test_gravel_crr_hoeher_als_asphalt():
    # Der Mechanismus hinter dem Gravel-Vorteil (§8 Korrektur 1).
    road = params_for(BikeType.ROAD, Surface.ASPHALT, 85.0)
    gravel = params_for(BikeType.GRAVEL, Surface.GRAVEL_ROUGH, 85.0)
    assert gravel.crr > road.crr


def test_ungueltiges_gewicht():
    with pytest.raises(ValueError):
        params_for(BikeType.ROAD, Surface.ASPHALT, 0.0)


# --- estimate_ride_power: Trackpunkte -> Watt-Serie ---------------------------

PARAMS = PhysicsParams(total_mass_kg=85.0, crr=0.005, cda_m2=0.35)


def test_erster_punkt_null_und_laenge_stimmt():
    pts = [_pt(0, 52.0, 30.0), _pt(10, 52.00045, 30.0), _pt(20, 52.00090, 30.0)]
    watts = estimate_ride_power(pts, PARAMS)
    assert len(watts) == 3
    assert watts[0] == 0.0
    assert all(w >= 0 for w in watts)


def test_flaches_segment_konsistent_mit_punktformel():
    # 0.00045° Breitengrad ≈ 50.06 m in 10 s → v ≈ 5.006 m/s, flach.
    pts = [_pt(0, 52.0, 30.0), _pt(10, 52.00045, 30.0)]
    watts = estimate_ride_power(pts, PARAMS)
    assert watts[1] == pytest.approx(estimate_power_w(5.006, 0.0, PARAMS), rel=0.01)


def test_dateigeschwindigkeit_hat_vorrang():
    # FIT liefert Geschwindigkeit direkt; sie schlägt das Positionsdelta.
    pts = [_pt(0, 52.0, 30.0), _pt(10, 52.00045, 30.0, speed=8.0)]
    watts = estimate_ride_power(pts, PARAMS)
    assert watts[1] == pytest.approx(estimate_power_w(8.0, 0.0, PARAMS), rel=1e-6)


def test_zeitluecke_gilt_als_pause():
    pts = [_pt(0, 52.0, 30.0), _pt(120, 52.01, 30.0)]  # 120 s Lücke → Stopp
    watts = estimate_ride_power(pts, PARAMS)
    assert watts[1] == 0.0


def test_steigung_wird_gegen_hoehenrauschen_gekappt():
    # 5 m horizontal, 4 m "Höhensprung" → Rohsteigung 80 %, gekappt auf 30 %.
    pts = [_pt(0, 52.0, 30.0), _pt(1, 52.000045, 34.0)]
    watts = estimate_ride_power(pts, PARAMS)
    capped = estimate_power_w(5.0094, 0.30, PARAMS)
    assert watts[1] == pytest.approx(capped, rel=0.01)


def test_ohne_hoehendaten_wird_flach_angenommen():
    pts = [_pt(0, 52.0, None), _pt(10, 52.00045, None)]
    watts = estimate_ride_power(pts, PARAMS)
    assert watts[1] == pytest.approx(estimate_power_w(5.006, 0.0, PARAMS), rel=0.01)


# --- GPS-Artefakte (Befunde der Phase-B-Validierung mit echten Aufzeichnungen) --


def test_gps_teleport_wird_verworfen():
    # ~1000 m Sprung in 1 s (Signal-Wiederfindung) → Artefakt → 0 W statt Mega-Watt.
    pts = [_pt(0, 52.0, 30.0), _pt(1, 52.009, 30.0)]
    watts = estimate_ride_power(pts, PARAMS)
    assert watts[1] == 0.0


def test_geraetegeschwindigkeit_wird_nicht_verworfen():
    # Kommt die Geschwindigkeit aus der Datei (FIT), greift der Teleport-Guard
    # nicht — das Positionsdelta ist dann irrelevant.
    pts = [_pt(0, 52.0, 30.0), _pt(1, 52.009, 30.0, speed=8.0)]
    watts = estimate_ride_power(pts, PARAMS)
    assert watts[1] == pytest.approx(estimate_power_w(8.0, 0.0, PARAMS), rel=1e-6)


def test_untergrund_ueberschreibt_crr_pro_segment():
    # Zwei gleiche Segmente (8 m/s aus Datei, flach): Asphalt vs. grober Schotter.
    pts = [
        _pt(0, 52.0, 30.0),
        _pt(10, 52.0008, 30.0, speed=8.0),
        _pt(20, 52.0016, 30.0, speed=8.0),
    ]
    surfaces = [None, Surface.ASPHALT, Surface.GRAVEL_ROUGH]
    watts = estimate_ride_power(pts, PARAMS, surfaces=surfaces)
    asphalt = estimate_power_w(8.0, 0.0, PhysicsParams(85.0, 0.005, 0.35))
    rough = estimate_power_w(8.0, 0.0, PhysicsParams(85.0, 0.0275, 0.35))
    assert watts[1] == pytest.approx(asphalt, rel=1e-6)
    assert watts[2] == pytest.approx(rough, rel=1e-6)
    assert watts[2] > watts[1]  # der Gravel-Vorteil, ganz konkret


def test_surfaces_laenge_muss_passen():
    pts = [_pt(0, 52.0, 30.0), _pt(10, 52.00045, 30.0)]
    with pytest.raises(ValueError, match="genauso lang"):
        estimate_ride_power(pts, PARAMS, surfaces=[None])


def test_gps_jitter_wird_geglaettet():
    # 1-Hz-Jitter: abwechselnd ~4 m und ~8 m pro Sekunde (real konstant ~6 m/s).
    # Ungeglättet läge der Schnitt wegen des konvexen v³-Terms ~20 % zu hoch;
    # geglättet muss er nahe der 6-m/s-Leistung liegen.
    pts = []
    lat = 52.0
    for i in range(21):
        pts.append(_pt(i, lat, 30.0))
        lat += 0.000036 if i % 2 == 0 else 0.000072
    watts = estimate_ride_power(pts, PARAMS)
    steady = estimate_power_w(6.0, 0.0, PARAMS)
    settled = watts[6:]
    assert sum(settled) / len(settled) == pytest.approx(steady, rel=0.05)
    for w in settled:
        assert w == pytest.approx(steady, rel=0.25)
