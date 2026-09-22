"""Tests für den BRouter-Adapter (adapters/brouter.py, §10.2) — ohne echtes Netz.

URL-Bau und Parsing sind rein; fetch_route/plan_loop_route bekommen ihren
Netz-/Router-Zugriff injiziert, sodass die gesamte Logik ohne laufenden BRouter
prüfbar ist.
"""

import json

import pytest

from saddlequest.adapters.brouter import (
    BrouterError,
    build_brouter_url,
    fetch_route,
    parse_brouter_geojson,
    plan_loop_route,
    RoutedTrack,
)
from saddlequest.core.physics import haversine_m

START = (52.40, 13.06)


def _geojson(coords_latlon, length_m, time_s) -> dict:
    """BRouter-artige Antwort bauen (GeoJSON: [lon, lat], Eckdaten als Strings)."""
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"track-length": str(length_m), "total-time": str(time_s)},
                "geometry": {
                    "type": "LineString",
                    "coordinates": [[lon, lat] for lat, lon in coords_latlon],
                },
            }
        ],
    }


# --- URL-Bau -----------------------------------------------------------------


def test_url_lon_vor_lat_und_profil():
    url = build_brouter_url([(52.40, 13.06), (52.41, 13.07)], base_url="http://b/brouter")
    # lonlats: LÄNGE zuerst, Trennzeichen ROH (nicht URL-kodiert — BRouter-Server
    # dekodiert die Query nicht zuverlässig, %7C/%2C → HTTP 400).
    assert "lonlats=13.060000,52.400000|13.070000,52.410000" in url
    assert "%7C" not in url and "%2C" not in url
    assert "profile=trekking" in url
    assert "format=geojson" in url


def test_url_braucht_mindestens_zwei_punkte():
    with pytest.raises(BrouterError):
        build_brouter_url([(52.40, 13.06)])


# --- Parsing -----------------------------------------------------------------


def test_parse_geojson_dreht_lonlat_und_liest_eckdaten():
    data = _geojson([(52.40, 13.06), (52.41, 13.07)], 12345.0, 2400)
    track = parse_brouter_geojson(data)
    assert track.coords == [(52.40, 13.06), (52.41, 13.07)]
    assert track.length_m == 12345.0
    assert track.duration_s == 2400.0


def test_parse_geojson_fehlstruktur_ist_fehler():
    with pytest.raises(BrouterError):
        parse_brouter_geojson({"error": "no segment for E10_N50"})


# --- fetch_route (Netz injiziert) --------------------------------------------


def test_fetch_route_parst_injizierte_antwort():
    payload = json.dumps(_geojson([(52.40, 13.06), (52.41, 13.07)], 999.0, 120)).encode()
    track = fetch_route([(52.40, 13.06), (52.41, 13.07)], http_get=lambda url, t: payload)
    assert track.length_m == 999.0
    assert len(track.coords) == 2


def test_fetch_route_nichtjson_wird_broutererror():
    # BRouter meldet fehlende Segmente oft als Klartext.
    with pytest.raises(BrouterError):
        fetch_route(
            [(52.40, 13.06), (52.41, 13.07)],
            http_get=lambda url, t: b"operation killed: no segment loaded",
        )


def test_fetch_route_ohne_url_ist_fehler():
    with pytest.raises(BrouterError):
        fetch_route([(52.40, 13.06), (52.41, 13.07)], base_url="")


# --- Feinschliff-Schleife ----------------------------------------------------


def _fake_router(road_factor: float):
    """Simuliert BRouter: Länge = Luftlinien-Umfang der Punkte × Straßen-Faktor."""

    def route(points):
        perim = sum(
            haversine_m(*points[i], *points[i + 1]) for i in range(len(points) - 1)
        )
        length = perim * road_factor
        return RoutedTrack(coords=list(points), length_m=length, duration_s=length / 5.0)

    return route

def test_plan_loop_konvergiert_auf_ziellaenge():
    plan = plan_loop_route(*START, 20.0, [], router=_fake_router(1.35))
    # Nach dem Feinschliff liegt die echte Länge nah an 20 km.
    assert plan.length_m / 1000 == pytest.approx(20.0, abs=20.0 * 0.12)
    assert 1 <= plan.iterations <= 4
    assert len(plan.coords) >= 5  # Start + 4 Vias (+ Rückweg) als Linie


def test_plan_loop_ohne_ziel_ist_fehler():
    with pytest.raises(BrouterError):
        plan_loop_route(*START, 0.0, [], router=_fake_router(1.3))


def test_plan_loop_routet_etappenweise():
    # Große Schleife (62 km): Sie wird ETAPPENWEISE geroutet — je Via-zu-Via-Etappe
    # ein eigener Router-Aufruf mit nur wenigen Punkten. So bleibt jede BRouter-
    # Suche auf dem Pi klein (unter dem 3-s-Watchdog), ohne die Route aufzublähen.
    calls: list[int] = []

    def capture(points):
        calls.append(len(points))
        perim = sum(haversine_m(*points[i], *points[i + 1]) for i in range(len(points) - 1))
        return RoutedTrack(coords=list(points), length_m=perim * 1.3, duration_s=perim / 5.0)

    plan_loop_route(*START, 62.0, [], router=capture, max_iterations=1)
    # Genau eine Etappe je Via-Paar (Start + 4 Vias + Rückweg = 5 Etappen).
    assert len(calls) == 5
    # Jede Etappe ist ein kurzer Aufruf (normale ~15-km-Etappe bleibt ungeteilt).
    assert all(n <= 3 for n in calls)


def test_plan_loop_grosse_tour_bleibt_nah_an_ziellaenge():
    # Regression: 62 km angefragt darf nicht als ~92 km rauskommen. Der Feinschliff
    # muss auf die Ziellänge konvergieren (die BESTE Iteration zählt, nicht die letzte).
    plan = plan_loop_route(*START, 62.0, [], router=_fake_router(1.35))
    assert plan.length_m / 1000 == pytest.approx(62.0, abs=62.0 * 0.12)


def test_plan_loop_ueberspringt_nicht_routbare_via():
    # Eine Via liegt auf einer „Insel" (BRouter: target island) → ihre Etappe wirft.
    # Die Route muss trotzdem entstehen (die Via wird übersprungen), nicht scheitern.
    from saddlequest.core.routes import select_loop_waypoints

    wps = select_loop_waypoints(*START, 20.0, [], vias=4)
    insel = (round(wps[1][0], 6), round(wps[1][1], 6))  # die zweite Via ist die „Insel"

    def router(points):
        # Wirft, sobald die Insel-Via in dieser Etappe Start oder Ziel ist.
        for p in (points[0], points[-1]):
            if (round(p[0], 6), round(p[1], 6)) == insel:
                raise BrouterError("BRouter 400: target island detected for section 0")
        perim = sum(haversine_m(*points[i], *points[i + 1]) for i in range(len(points) - 1))
        return RoutedTrack(coords=list(points), length_m=perim * 1.3, duration_s=perim / 5.0)

    plan = plan_loop_route(*START, 20.0, [], router=router, max_iterations=1)
    assert plan.length_m > 0  # Route kam zustande, trotz einer Insel-Via
    # Die Insel-Via taucht in der Geometrie nicht als Stützpunkt auf.
    assert insel not in {(round(la, 6), round(lo, 6)) for la, lo in plan.coords}


def test_plan_loop_alle_vias_inseln_wirft():
    def router(points):
        raise BrouterError("BRouter 400: target island detected for section 0")

    with pytest.raises(BrouterError):
        plan_loop_route(*START, 20.0, [], router=router, max_iterations=1)


def test_plan_loop_candidates_fn_pro_iteration_am_skalierten_ziel():
    # Regression (62 km → 43 km): Werden die Neuland-Vias FIX für das Original-Ziel
    # gewählt, kann der Feinschliff die Länge nicht mehr steuern. Mit candidates_fn
    # werden sie je Iteration am SKALIERTEN Ring neu bestimmt → Konvergenz.
    from saddlequest.core.routes import unexplored_terrain_candidates

    seen_targets: list[float] = []

    def fn(t):
        seen_targets.append(round(t, 1))
        return unexplored_terrain_candidates(*START, t, [])  # Neuland auf dem Ring von t

    plan = plan_loop_route(*START, 62.0, router=_fake_router(1.35), candidates_fn=fn)
    assert plan.length_m / 1000 == pytest.approx(62.0, abs=62.0 * 0.12)
    # candidates_fn wurde je Iteration mit einem (ggf. nachskalierten) Ziel gerufen.
    assert seen_targets and seen_targets[0] == pytest.approx(62.0, abs=0.1)
