"""Tests für die Revier-Ableitung (§9/§12 Gelände-Boss)."""

from datetime import datetime, timedelta

from saddlequest.core.terrain import (
    Terrain,
    TerrainSample,
    classify_terrain,
    ride_ascent_per_km,
)

BASE = datetime(2026, 7, 1, 8, 0, 0)


def _sample(offset_days: int, ascent_m, distance_m: float = 30_000.0) -> TerrainSample:
    """Eine Fahrt `offset_days` vor BASE (größerer Offset = älter)."""
    return TerrainSample(
        start_time=BASE - timedelta(days=offset_days),
        ascent_m=ascent_m,
        distance_m=distance_m,
    )


# --- ride_ascent_per_km ---------------------------------------------------------


def test_hm_pro_km_rechnet_richtig():
    # 300 m Anstieg auf 30 km = 10 hm/km.
    assert ride_ascent_per_km(300.0, 30_000.0) == 10.0


def test_hm_pro_km_ohne_hoehendaten_ist_none():
    assert ride_ascent_per_km(None, 30_000.0) is None


def test_hm_pro_km_ohne_strecke_ist_none():
    # Division durch 0 darf nicht knallen — Fahrt ohne Strecke zählt nicht.
    assert ride_ascent_per_km(50.0, 0.0) is None


# --- classify_terrain: die beiden Zustände --------------------------------------


def test_flaches_revier_aus_echten_werten():
    # Nils' reale Brandenburg-Runden: 1,3 / 3,7 / 4,1 hm/km (30-km-Runden).
    samples = [
        _sample(1, 39.0),  # 1,3 hm/km
        _sample(2, 111.0),  # 3,7 hm/km
        _sample(3, 123.0),  # 4,1 hm/km
    ]
    profile = classify_terrain(samples)
    assert profile.terrain is Terrain.FLACH
    assert profile.sample_size == 3
    assert profile.median_m_per_km == 3.7


def test_huegeliges_revier():
    # 500 m auf 25 km = 20 hm/km, klar über der Schwelle.
    samples = [_sample(i, 500.0, distance_m=25_000.0) for i in range(1, 4)]
    assert classify_terrain(samples).terrain is Terrain.HUEGELIG


def test_grenze_gehoert_zu_flach():
    # Genau 10 hm/km (= TERRAIN_FLAT_MAX_M_PER_KM) zählt als flach (<=).
    samples = [_sample(i, 300.0, distance_m=30_000.0) for i in range(1, 4)]
    assert classify_terrain(samples).terrain is Terrain.FLACH


# --- Robustheit: Median gegen Ausreißer, Fenster gegen alte Fahrten -------------


def test_eine_bergtour_kippt_das_flache_revier_nicht():
    # 9 flache Runden + 1 Bergtour → Median bleibt flach (§9: robust).
    flach = [_sample(i, 60.0) for i in range(1, 10)]  # 2 hm/km
    berg = [_sample(10, 900.0)]  # 30 hm/km, eine einmalige Tour
    assert classify_terrain(flach + berg).terrain is Terrain.FLACH


def test_umzug_ins_huegelland_kippt_das_revier():
    # Die 6 jüngsten Fahrten sind hügelig, 4 ältere flach → Median hügelig.
    huegelig = [_sample(i, 600.0) for i in range(1, 7)]  # 20 hm/km, jung
    flach = [_sample(i, 60.0) for i in range(7, 11)]  # 2 hm/km, älter
    assert classify_terrain(huegelig + flach).terrain is Terrain.HUEGELIG


def test_fenster_ignoriert_alte_fahrten():
    # 10 jüngste hügelige Fahrten + 20 alte flache: nur die letzten 10 zählen.
    huegelig = [_sample(i, 600.0) for i in range(1, 11)]  # jung, hügelig
    flach = [_sample(i, 30.0) for i in range(11, 31)]  # alt, flach
    profile = classify_terrain(huegelig + flach)
    assert profile.terrain is Terrain.HUEGELIG
    assert profile.sample_size == 10  # nur das Fenster


def test_reihenfolge_egal_dank_sortierung():
    # Dieselben Fahrten unsortiert übergeben → gleiches Ergebnis (start_time zählt).
    huegelig = [_sample(i, 600.0) for i in range(1, 7)]
    flach = [_sample(i, 60.0) for i in range(7, 11)]
    vorwaerts = classify_terrain(huegelig + flach)
    rueckwaerts = classify_terrain(list(reversed(flach + huegelig)))
    assert vorwaerts == rueckwaerts


# --- Unbekanntes Revier: keine Höhendaten ---------------------------------------


def test_nur_bestandsfahrten_ergibt_unbekannt():
    # Alle ascent_m None (Bestandsfahrten, Datei weg) → Revier unbekannt.
    samples = [_sample(i, None) for i in range(1, 4)]
    profile = classify_terrain(samples)
    assert profile.terrain is None
    assert profile.median_m_per_km is None
    assert profile.sample_size == 0


def test_keine_fahrten_ergibt_unbekannt():
    assert classify_terrain([]).terrain is None


def test_bestandsfahrten_verwaessern_das_fenster_nicht():
    # 3 flache Messfahrten + viele None-Bestandsfahrten → Revier flach aus den 3,
    # nicht „unbekannt" und nicht von den None-Fahrten verzerrt.
    mess = [_sample(i, 60.0) for i in range(1, 4)]
    bestand = [_sample(i, None) for i in range(4, 20)]
    profile = classify_terrain(mess + bestand)
    assert profile.terrain is Terrain.FLACH
    assert profile.sample_size == 3
