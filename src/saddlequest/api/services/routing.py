"""Automatische Quest-Routen und Routen zu einem Ziel (§10.2).

Teil der Service-Schicht (api/services/, s. dortiges __init__.py)."""

from __future__ import annotations

import math
from pathlib import Path


from ...core.physics import haversine_m
from ...core.routes import (
    Candidate,
    densify_path,
    loop_radius_m,
    poi_candidate_priority,
    route_speed_kmh,
    target_distance_km,
    to_gpx,
    unexplored_terrain_candidates,
)
from ...adapters.brouter import plan_loop_route
from ...db.models import User as UserRow

from . import extern
from . import pois as poi_service  # Modul-Zugriff: Tests ersetzen poi_service.pois_in_bbox




def _user_avg_speed_kmh(user: UserRow) -> float | None:
    """Gemessenes Ø-Fahrtempo des Nutzers [km/h] über alle Fahrten, sonst None.

    Netto gerechnet (Strecke / Fahrzeit): die Bruttodauer enthält Pausen und
    verzerrte das Tempo. Ohne verwertbare Fahrt → None (dann greift der
    Intensitäts-Fallback, §10.2)."""
    dist_m = 0.0
    time_s = 0.0
    for r in user.rides:
        if r.indoor:
            continue  # Rollen-Tempo sagt nichts über das Tempo draußen
        t = r.moving_time_s or r.duration_s
        if r.distance_m and t and t > 0:
            dist_m += r.distance_m
            time_s += t
    if time_s <= 0:
        return None
    return (dist_m / time_s) * 3.6


def _poi_route_candidates(
    session,
    user: UserRow,
    lat: float,
    lon: float,
    radius_km: float,
    osm_cache_dir: Path,
) -> list[Candidate]:
    """POIs nahe dem geplanten Schleifen-Ring als Zwischenziele (§10.2).

    Unentdeckte POIs werden bevorzugt (höhere Priorität) — an ihnen vorbeizufahren
    lohnt doppelt (Entdeckung). Kür, kein Muss: fällt der OSM-Abgleich aus, gibt es
    eben keine POI-Kandidaten, die Route entsteht trotzdem — darum defensiv."""
    try:
        dlat = radius_km / 111.0
        dlon = radius_km / (111.0 * max(0.2, math.cos(math.radians(lat))))
        pois, discovered = poi_service.pois_in_bbox(
            session, user, lat - dlat, lon - dlon, lat + dlat, lon + dlon, osm_cache_dir
        )
        session.commit()
    except Exception:  # noqa: BLE001 — POIs sind Kür, Ausfall darf die Route nicht kosten
        return []
    out: list[Candidate] = []
    for p in pois:
        d_km = haversine_m(lat, lon, p.latitude_deg, p.longitude_deg) / 1000.0
        if d_km > radius_km:
            continue
        priority = poi_candidate_priority(p.id in discovered, p.category)
        out.append(Candidate(p.latitude_deg, p.longitude_deg, priority))
    return out


def suggest_quest_route(
    session,
    user: UserRow,
    *,
    start_lat: float,
    start_lon: float,
    minutes: float | None,
    intensity: str,
    osm_cache_dir: Path,
    brouter_url: str,
    target_km: float | None = None,
) -> dict:
    """Eine Quest-Route ab dem Standort vorschlagen (§10.2).

    Ziel-Distanz auf zwei Wegen: `target_km` direkt (hat Vorrang) ODER aus der
    Dauer (`minutes` × Ø-Tempo, gemessen sonst Fallback). POIs nahe dem Ring
    kommen als Zwischenziele dazu; BRouter macht daraus eine wege-folgende
    Rundtour, die Feinschliff-Schleife trifft die Ziellänge. Rückgabe als Dict
    (Geometrie, Eckdaten, GPX). Wirft ValueError bei ungültiger Ziellänge und
    BrouterError, wenn keine Route zustande kommt (der Endpoint mappt beides)."""
    # Distanz ist intensitäts-UNABHÄNGIG. Die Intensität fließt in die Spiel-
    # Wertung (XP/Mana, §8), nicht in die Streckenlänge — und dient hier nur noch
    # als Label im GPX-Namen. Die direkte km-Vorgabe hat Vorrang vor der Dauer.
    speed = route_speed_kmh(_user_avg_speed_kmh(user))
    if target_km is not None and target_km > 0:
        effective_km = float(target_km)
        label = f"{int(round(effective_km))}km"
    else:
        effective_km = target_distance_km(minutes or 0.0, speed)
        label = f"{int(round(minutes or 0))}min"
    if effective_km <= 0:
        raise ValueError("Keine Ziel-Distanz — gib eine Distanz oder Dauer an.")
    target_km = effective_km

    # POIs EINMAL holen (Netz), für einen großzügigen Radius, der auch ein
    # hochskaliertes Ziel abdeckt. Neuland dagegen ist rein/billig und wird pro
    # Iteration am skalierten Ring neu bestimmt (candidates_fn) — sonst zöge ein
    # fixer Kandidatensatz die Schleife immer auf dieselbe Größe (Feinschliff
    # liefe leer, beobachtet: 62 km → 43 km).
    poi_radius_km = loop_radius_m(target_km * 1.5, 4) / 1000.0 * 1.6 + 0.5
    poi_candidates = _poi_route_candidates(
        session, user, start_lat, start_lon, poi_radius_km, osm_cache_dir
    )
    explored = user.explored_areas or []

    def _candidates_for(t: float) -> list:
        # Neuland-Bias (§10.2): unerkundete Felder nahe dem (skalierten) Ring als
        # Zwischenziele — Neuland hat die höchste Priorität (core/routes), POIs
        # füllen die übrigen Richtungen.
        return [*poi_candidates, *unexplored_terrain_candidates(start_lat, start_lon, t, explored)]

    plan = plan_loop_route(
        start_lat,
        start_lon,
        target_km,
        router=lambda pts: extern.fetch_route(pts, base_url=brouter_url),
        candidates_fn=_candidates_for,
    )
    # Für die Anzeige: Neuland-Felder nahe dem Ziel-Ring (grobe Kennzahl).
    terrain_candidates = unexplored_terrain_candidates(start_lat, start_lon, target_km, explored)
    gpx = to_gpx(plan.coords, f"Saddlequest {label} {intensity}")
    return {
        "coords": plan.coords,
        "length_km": round(plan.length_m / 1000.0, 2),
        "duration_min": round(plan.duration_s / 60.0, 1),
        "target_km": round(target_km, 2),
        "poi_count": len(poi_candidates),
        "unexplored_count": len(terrain_candidates),
        "gpx": gpx,
    }


def route_between(
    *,
    start_lat: float,
    start_lon: float,
    dest_lat: float,
    dest_lon: float,
    brouter_url: str,
    dest_name: str = "",
) -> dict:
    """Wege-folgende Route von Start zu Ziel (Navigation, §10.2).

    Punkt-zu-Punkt kann BRouter direkt — kein Schleifen-Feinschliff nötig. Rückgabe
    als Dict (Geometrie, Eckdaten, GPX). Wirft BrouterError, wenn keine Route
    zustande kommt (z. B. Region nicht geladen)."""
    # Lange Fernziele in kurze Abschnitte teilen (§10.2) — sonst läuft BRouters
    # Suche auf dem Pi ins 60-s-Limit („pass1 timeout") oder meldet „target island".
    waypoints = densify_path([(start_lat, start_lon), (dest_lat, dest_lon)])
    track = extern.fetch_route(waypoints, base_url=brouter_url)
    label = dest_name.strip() or "Ziel"
    gpx = to_gpx(track.coords, f"Saddlequest → {label}")
    return {
        "coords": track.coords,
        "length_km": round(track.length_m / 1000.0, 2),
        "duration_min": round(track.duration_s / 60.0, 1),
        "dest_name": dest_name.strip(),
        "gpx": gpx,
    }


# --- Community: Freundes-Code + Freundschafts-Graph (§20 Social-Layer) --------
# Der erste Community-Baustein. Bewusst privacy-first (§3): Es gibt KEIN
# durchsuchbares Verzeichnis — man findet einander nur über den teilbaren
# Freundes-Code (core/social.py), und Freundschaft ist immer beidseitig gewollt
# (Anfrage → Bestätigung). Die reine Code-Erzeugung liegt im Kern; hier sitzt
# die Graph-Logik (Zustandsmaschine pending → accepted) samt DB.
