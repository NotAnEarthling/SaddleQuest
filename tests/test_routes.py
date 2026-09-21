"""Tests für die reine Quest-Routen-Wegewahl (core/routes.py, §10.2)."""

import math

import pytest

from saddlequest.core.areas import tile_center, tile_of
from saddlequest.core.constants import DEFAULT_ROUTE_SPEED_KMH
from saddlequest.core.physics import haversine_m
from saddlequest.core.routes import (
    Candidate,
    TERRAIN_PRIORITY,
    _destination,
    densify_path,
    loop_radius_m,
    poi_candidate_priority,
    route_speed_kmh,
    select_loop_waypoints,
    target_distance_km,
    to_gpx,
    unexplored_terrain_candidates,
)

START = (52.40, 13.06)  # Potsdam-nah


# --- Ziel-Distanz & Tempo ----------------------------------------------------


def test_target_distance_dauer_mal_tempo():
    assert target_distance_km(60, 18.0) == pytest.approx(18.0)
    assert target_distance_km(30, 24.0) == pytest.approx(12.0)


def test_target_distance_nicht_positiv_ist_null():
    assert target_distance_km(0, 18.0) == 0.0
    assert target_distance_km(60, 0) == 0.0
    assert target_distance_km(-10, 18.0) == 0.0


def test_route_speed_nimmt_nutzer_tempo_wenn_da():
    # Mit Historie: das gemessene Ø — intensitäts-UNABHÄNGIG (keine Skalierung).
    assert route_speed_kmh(21.5) == 21.5


def test_route_speed_ohne_historie_ist_default():
    assert route_speed_kmh(None) == DEFAULT_ROUTE_SPEED_KMH
    assert route_speed_kmh(0) == DEFAULT_ROUTE_SPEED_KMH
    assert route_speed_kmh(-5) == DEFAULT_ROUTE_SPEED_KMH


# --- POI-Bias V2 (Marquee-Kategorien) ----------------------------------------


def test_poi_prioritaet_marquee_und_entdeckung():
    assert poi_candidate_priority(False, "viewpoint") == 4  # unentdeckt + marquee
    assert poi_candidate_priority(False, "artwork") == 3  # unentdeckt, normal
    assert poi_candidate_priority(True, "castle") == 2  # entdeckt + marquee
    assert poi_candidate_priority(True, "artwork") == 1  # entdeckt, normal
    # Reihenfolge: neues Marquee-Ziel > neuer kleiner Punkt > entdecktes Marquee-Ziel.
    assert (
        poi_candidate_priority(False, "peak")
        > poi_candidate_priority(False, "attraction")
        > poi_candidate_priority(True, "peak")
    )
    # Neuland steht ÜBER allen POI-Kategorien — auch über dem unentdeckten Marquee.
    assert TERRAIN_PRIORITY > poi_candidate_priority(False, "viewpoint")


def test_select_loop_bevorzugt_marquee():
    # Zwei POIs nahe DEMSELBEN Idealpunkt (Norden): das Marquee-Ziel gewinnt, auch
    # wenn es etwas weiter weg liegt (Priorität schlägt Nähe).
    r = loop_radius_m(20.0, 4)
    ideal = _destination(START[0], START[1], 0.0, r)  # Ring-Punkt im Norden
    normal = Candidate(ideal[0], ideal[1], poi_candidate_priority(False, "artwork"))  # 3, genau da
    marquee = Candidate(
        ideal[0] + 0.002, ideal[1], poi_candidate_priority(False, "viewpoint")
    )  # 4, leicht daneben
    wps = select_loop_waypoints(*START, 20.0, [normal, marquee], vias=4)
    chosen = {(round(la, 5), round(lo, 5)) for la, lo in wps}
    assert (round(marquee.lat, 5), round(marquee.lon, 5)) in chosen
    assert (round(normal.lat, 5), round(normal.lon, 5)) not in chosen


def test_select_loop_neuland_schlaegt_marquee():
    # Neuland UND ein unentdecktes Marquee-Ziel am selben Ideal-Ring-Punkt: das
    # Neuland gewinnt, obwohl der Marquee-POI genau da liegt (Priorität schlägt Nähe).
    r = loop_radius_m(20.0, 4)
    ideal = _destination(START[0], START[1], 0.0, r)  # Norden
    marquee = Candidate(ideal[0], ideal[1], poi_candidate_priority(False, "viewpoint"))  # 4, genau da
    neuland = Candidate(ideal[0] + 0.002, ideal[1], TERRAIN_PRIORITY)  # 5, leicht daneben
    wps = select_loop_waypoints(*START, 20.0, [marquee, neuland], vias=4)
    chosen = {(round(la, 5), round(lo, 5)) for la, lo in wps}
    assert (round(neuland.lat, 5), round(neuland.lon, 5)) in chosen
    assert (round(marquee.lat, 5), round(marquee.lon, 5)) not in chosen


# --- Neuland-Bias (unerkundetes Terrain) -------------------------------------


def test_tile_center_ist_umkehrung_von_tile_of():
    ix, iy = tile_of(*START)
    clat, clon = tile_center(ix, iy)
    assert tile_of(clat, clon) == (ix, iy)


def test_neuland_ohne_erkundung_je_richtung_einen_kandidaten():
    cands = unexplored_terrain_candidates(*START, 20.0, [], vias=4)
    assert len(cands) == 4
    assert all(c.priority == TERRAIN_PRIORITY for c in cands)
    # Jeder Kandidat liegt grob auf dem Schleifen-Ring (Abstand ~ Radius).
    r_m = loop_radius_m(20.0, 4)
    for c in cands:
        d = haversine_m(START[0], START[1], c.lat, c.lon)
        assert 0.3 * r_m < d < 1.8 * r_m
    # Kacheln sind verschieden (jede höchstens einmal).
    assert len({(round(c.lat, 4), round(c.lon, 4)) for c in cands}) == 4


def test_neuland_alles_erkundet_ist_leer():
    ix, iy = tile_of(*START)
    explored = [(ix + dx, iy + dy) for dx in range(-12, 13) for dy in range(-12, 13)]
    assert unexplored_terrain_candidates(*START, 20.0, explored, vias=4) == []


def test_neuland_leer_bei_nicht_positiver_ziellaenge():
    assert unexplored_terrain_candidates(*START, 0.0, []) == []


# --- Schleifen-Geometrie -----------------------------------------------------


def _loop_perimeter_m(start, waypoints):
    pts = [start, *waypoints, start]
    return sum(haversine_m(*pts[i], *pts[i + 1]) for i in range(len(pts) - 1))


def test_loop_radius_ergibt_zielumfang():
    # Ein regelmäßiges n-Eck mit diesem Radius muss (Luftlinie) target×detour lang sein.
    target_km, vias, detour = 20.0, 5, 0.78
    r = loop_radius_m(target_km, vias, detour)
    perimeter = vias * 2 * r * math.sin(math.pi / vias)
    assert perimeter == pytest.approx(target_km * 1000 * detour, rel=1e-6)


def test_leere_kandidaten_ergeben_synthetische_schleife():
    wps = select_loop_waypoints(*START, 20.0, [], vias=4)
    assert len(wps) == 4
    # Schleife grob in der Zielgrößenordnung (Luftlinie ≈ target×detour).
    perim_km = _loop_perimeter_m(START, wps) / 1000
    assert 12.0 < perim_km < 20.0


def test_nicht_positive_ziellaenge_leer():
    assert select_loop_waypoints(*START, 0.0, []) == []


def test_bevorzugt_hohe_prioritaet_nahe_dem_ring():
    # Zwei Kandidaten dicht beieinander in einer Richtung, einer attraktiver.
    r = loop_radius_m(20.0, 4)
    from saddlequest.core.routes import _destination

    ideal = _destination(*START, 0.0, r)  # Richtung Norden
    near_low = Candidate(ideal[0] + 0.001, ideal[1], priority=1)
    near_high = Candidate(ideal[0] - 0.001, ideal[1], priority=9)
    wps = select_loop_waypoints(*START, 20.0, [near_low, near_high], vias=4)
    # Der attraktivere (priority 9) muss als Via auftauchen.
    assert (near_high.lat, near_high.lon) in wps
    assert (near_low.lat, near_low.lon) not in wps


def test_jeder_kandidat_hoechstens_einmal():
    # Ein einzelner Kandidat darf nicht mehrere Richtungen belegen.
    r = loop_radius_m(20.0, 4)
    from saddlequest.core.routes import _destination

    ideal = _destination(*START, 0.0, r)
    only = Candidate(ideal[0], ideal[1], priority=5)
    wps = select_loop_waypoints(*START, 20.0, [only], vias=4)
    assert wps.count((only.lat, only.lon)) == 1
    assert len(wps) == 4  # die übrigen Richtungen synthetisch aufgefüllt


# --- GPX ---------------------------------------------------------------------


def test_gpx_enthaelt_alle_punkte_und_ist_wohlgeformt():
    import xml.etree.ElementTree as ET

    coords = [(52.40, 13.06), (52.41, 13.07), (52.40, 13.06)]
    gpx = to_gpx(coords, "Test & Tour")
    root = ET.fromstring(gpx)  # wirft bei ungültigem XML
    ns = {"g": "http://www.topografix.com/GPX/1/1"}
    trkpts = root.findall(".//g:trkpt", ns)
    assert len(trkpts) == 3
    assert root.find(".//g:name", ns).text == "Test & Tour"  # Escaping korrekt entpackt


def test_gpx_leere_route_bleibt_gueltig():
    import xml.etree.ElementTree as ET

    root = ET.fromstring(to_gpx([], "leer"))
    ns = {"g": "http://www.topografix.com/GPX/1/1"}
    assert root.findall(".//g:trkpt", ns) == []


# --- densify_path: lange Strecken in kurze Abschnitte teilen -----------------


def test_densify_teilt_lange_strecke_unter_die_grenze():
    # Potsdam → Hannover, ~250 km: muss in Abschnitte ≤ 35 km zerlegt werden.
    pts = densify_path([(52.40, 13.06), (52.37, 9.73)], max_segment_km=35.0)
    assert len(pts) > 2
    assert pts[0] == (52.40, 13.06)
    assert pts[-1] == (52.37, 9.73)
    for (la1, lo1), (la2, lo2) in zip(pts, pts[1:]):
        assert haversine_m(la1, lo1, la2, lo2) / 1000 <= 35.0 + 1e-6


def test_densify_kurze_strecke_bleibt_unveraendert():
    pts = [(52.40, 13.06), (52.41, 13.08)]  # ~1,7 km
    assert densify_path(pts, max_segment_km=35.0) == pts


def test_densify_einzelpunkt_und_leer():
    assert densify_path([(52.4, 13.0)]) == [(52.4, 13.0)]
    assert densify_path([]) == []
