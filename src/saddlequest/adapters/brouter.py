"""BRouter-Adapter: Via-Punkte → wege-folgende Route (PROJECT.md §10.2).

Der EINZIGE Teil der Routen-Funktion, der Netz spricht. Die Wegewahl (welche
Punkte) macht der reine Kern (``core/routes.py``); hier werden diese Via-Punkte an
eine selbst gehostete BRouter-Instanz geschickt, die die tatsächlich befahrbaren
Wege dazwischen berechnet und Geometrie + Länge + Fahrzeit zurückgibt.

BRouter (Java, ARM-tauglich) läuft als eigener Docker-Service und liest
regionsweise ``.rd5``-Segmentdaten memory-mapped — nur die von einer Route
berührten Kacheln landen im RAM, darum trägt der Pi 3 B+ auch die Weltdaten
(§10.2, Entscheidung: weltweit).

Testbarkeit: URL-Bau und Antwort-Parsing sind reine Funktionen; ``fetch_route``
bekommt seinen HTTP-Zugriff injiziert (Default: urllib), sodass die ganze Logik
ohne laufenden BRouter prüfbar ist.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from ..core.routes import Candidate, densify_path, select_loop_waypoints

#: Basis-URL der BRouter-Instanz. Default = Docker-Service-Name + Standard-Port.
#: Über SADDLEQUEST_BROUTER_URL überschreibbar (leer = Feature aus).
DEFAULT_BROUTER_URL = os.environ.get("SADDLEQUEST_BROUTER_URL", "http://brouter:17777/brouter")

#: BRouter-Fahrprofil. „trekking" = alltagstaugliches Fahrradrouting (asphalt-nah,
#: meidet Autobahnen/Verbote). Später ggf. je Intensität variieren (§10.2/§21).
DEFAULT_PROFILE = "trekking"

_USER_AGENT = "Saddlequest/0.1 (self-hosted Fahrrad-RPG)"


class BrouterError(Exception):
    """Route nicht berechenbar — Netzfehler, fehlende Segment-Kachel oder
    unverständliche Antwort. Die API macht daraus einen sauberen Fehler, statt zu
    raten (§10.2: fehlt eine Region, wird das gemeldet)."""


@dataclass(frozen=True, slots=True)
class RoutedTrack:
    """Ergebnis einer BRouter-Abfrage: die wege-folgende Linie plus Eckdaten."""

    coords: list[tuple[float, float]]  # [(lat, lon), …]
    length_m: float
    duration_s: float


def build_brouter_url(
    points: Sequence[tuple[float, float]],
    *,
    base_url: str = DEFAULT_BROUTER_URL,
    profile: str = DEFAULT_PROFILE,
) -> str:
    """BRouter-GET-URL aus (lat, lon)-Punkten. Rein.

    BRouter erwartet ``lonlats=lon,lat|lon,lat|…`` (Länge ZUERST). Mindestens zwei
    Punkte (Start + Ziel); für eine Rundtour steht der Start doppelt (Anfang+Ende).
    """
    if len(points) < 2:
        raise BrouterError("Mindestens zwei Punkte nötig (Start + Ziel).")
    lonlats = "|".join(f"{lon:.6f},{lat:.6f}" for lat, lon in points)
    # WICHTIG: die Trennzeichen | und , NICHT URL-kodieren. BRouters Minimal-
    # Server dekodiert die Query nicht zuverlässig; %7C/%2C führen zu HTTP 400.
    # Der funktionierende manuelle curl nutzt ebenfalls rohe Zeichen. lon/lat sind
    # reine Zahlen, `profile` ein schlichter Bezeichner — nichts davon braucht
    # Kodierung.
    return (
        f"{base_url}?lonlats={lonlats}"
        f"&profile={profile}&alternativeidx=0&format=geojson"
    )


def parse_brouter_geojson(data: dict) -> RoutedTrack:
    """BRouter-GeoJSON → RoutedTrack. Rein.

    BRouter liefert eine FeatureCollection mit einem LineString-Feature; die
    Eckdaten stehen als Strings in ``properties`` (``track-length`` in Metern,
    ``total-time`` in Sekunden). Fehlt die erwartete Struktur, ist es meist eine
    Fehlermeldung (z. B. fehlende Segment-Kachel) → BrouterError.
    """
    try:
        feature = data["features"][0]
        coords_raw = feature["geometry"]["coordinates"]
        props = feature.get("properties", {})
    except (KeyError, IndexError, TypeError) as err:
        raise BrouterError(f"Unerwartete BRouter-Antwort: {data!r:.200}") from err

    # GeoJSON ist [lon, lat, (ele)]; wir speichern (lat, lon).
    coords = [(float(c[1]), float(c[0])) for c in coords_raw]

    def _num(key: str) -> float:
        try:
            return float(props.get(key))
        except (TypeError, ValueError):
            return 0.0

    return RoutedTrack(coords=coords, length_m=_num("track-length"), duration_s=_num("total-time"))


def _http_get(url: str, timeout_s: float) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response:
            return response.read()
    except urllib.error.HTTPError as err:
        # BRouter legt den EIGENTLICHEN Grund (z. B. „position not mapped",
        # „lookup version mismatch") in den Antwortkörper des Fehlers — den
        # durchreichen, statt nur „HTTP Error 400".
        body = ""
        try:
            body = err.read().decode("utf-8", "replace").strip()[:200]
        except Exception:  # noqa: BLE001
            pass
        raise BrouterError(f"BRouter {err.code}: {body or err.reason}") from err
    except urllib.error.URLError as err:
        raise BrouterError(str(err)) from err


def fetch_route(
    points: Sequence[tuple[float, float]],
    *,
    base_url: str = DEFAULT_BROUTER_URL,
    profile: str = DEFAULT_PROFILE,
    timeout_s: float = 20.0,
    http_get: Callable[[str, float], bytes] = _http_get,
) -> RoutedTrack:
    """Route für die Via-Punkte holen. Einziger Netzpfad; ``http_get`` injizierbar.

    Wirft BrouterError bei Netzfehler oder nicht routbarer Anfrage (z. B. eine
    Region, deren Segment-Kachel nicht heruntergeladen ist).
    """
    if not base_url:
        raise BrouterError("Kein BRouter konfiguriert (SADDLEQUEST_BROUTER_URL leer).")
    url = build_brouter_url(points, base_url=base_url, profile=profile)
    raw = http_get(url, timeout_s)
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, ValueError) as err:
        # BRouter meldet Fehler oft als Klartext (kein JSON) — durchreichen.
        text = raw.decode("utf-8", "replace")[:200] if isinstance(raw, bytes) else str(raw)
        raise BrouterError(f"BRouter-Antwort kein JSON: {text}") from err
    return parse_brouter_geojson(data)


#: Segmentlänge, in die die Schleife für den EINEN BRouter-Aufruf zerlegt wird.
#: Auf dem Pi 3 B+ ist das der Balanceakt: fein genug, dass jede Teilsuche winzig
#: bleibt und der ~3-s-Thread-Priority-Watchdog nicht reißt — aber in EINEM Aufruf
#: (nicht je Etappe ein eigener Request; viele Requests summieren sich sonst über
#: nginx' Proxy-Timeout → 502). Die kurzen Zwangs-Stützpunkte blähen die Länge
#: etwas auf; das fängt der Feinschliff (scale + candidates_fn) wieder ein.
_LOOP_DENSIFY_KM = 9.0


def _route_loop(
    waypoints: Sequence[tuple[float, float]],
    route: Callable[[list[tuple[float, float]]], RoutedTrack],
) -> RoutedTrack:
    """Die ganze Rundtour in EINEM BRouter-Aufruf routen (fein zerlegt).

    Ein Aufruf statt vieler: hält die Gesamtzeit klein genug für nginx' Timeout;
    die feine Zerlegung hält jede Teilsuche unter BRouters Watchdog. Wirft
    BrouterError weiter (z. B. „target island", wenn eine Via off-road liegt) —
    plan_loop_route fängt das ab und versucht es ohne Kandidaten erneut."""
    return route(densify_path(list(waypoints), max_segment_km=_LOOP_DENSIFY_KM))


@dataclass(frozen=True, slots=True)
class RoutePlan:
    """Fertige Quest-Route: Geometrie + Eckdaten + wie oft nachjustiert wurde."""

    coords: list[tuple[float, float]]
    length_m: float
    duration_s: float
    target_km: float
    iterations: int


def plan_loop_route(
    start_lat: float,
    start_lon: float,
    target_km: float,
    candidates: Sequence[Candidate] = (),
    *,
    vias: int = 4,
    router: Callable[[list[tuple[float, float]]], RoutedTrack] | None = None,
    candidates_fn: Callable[[float], Sequence[Candidate]] | None = None,
    max_iterations: int = 4,
    tolerance: float = 0.12,
) -> RoutePlan:
    """Rundtour ~``target_km`` planen: Via-Wahl (Kern) + BRouter + Feinschliff.

    Weil echte Wege länger sind als die Luftlinie, weicht die erste BRouter-Länge
    von der Ziellänge ab. Wir skalieren dann die an den Kern übergebene Ziellänge
    (kleiner, wenn zu lang; größer, wenn zu kurz) und fragen erneut — wenige
    Iterationen genügen. ``router`` ist injizierbar (Default: fetch_route), damit
    die Schleife ohne laufenden BRouter testbar ist.

    ``candidates_fn`` (optional) liefert die Via-Kandidaten für eine GEGEBENE
    Ziellänge — dann werden sie in jeder Iteration am *skalierten* Ziel neu
    bestimmt (nötig, damit ortsfeste Neuland-/POI-Vias den Feinschliff nicht
    blockieren: ein fixer Kandidatensatz zöge die Schleife immer auf dieselbe
    Größe, egal wie skaliert wird). Ohne ``candidates_fn`` gilt der feste
    ``candidates``-Satz.

    Wirft BrouterError, wenn keine Route zustande kommt (z. B. fehlende Region).
    """
    if target_km <= 0:
        raise BrouterError("Ziel-Distanz ist 0 — keine Route möglich.")
    route = router if router is not None else (lambda pts: fetch_route(pts))

    scale = 1.0
    best: RoutedTrack | None = None
    best_err = float("inf")
    best_iteration = 0
    home = (start_lat, start_lon)
    for i in range(1, max_iterations + 1):
        scaled_target = target_km * scale
        iter_candidates = candidates_fn(scaled_target) if candidates_fn is not None else candidates
        wps = select_loop_waypoints(start_lat, start_lon, scaled_target, iter_candidates, vias=vias)
        try:
            track = _route_loop([home, *wps, home], route)
        except BrouterError:
            # „target island": eine Via (oft ein Neuland-Feld auf Acker/Wald/Wasser)
            # ist nicht ans Straßennetz anbindbar. Ohne Kandidaten neu versuchen —
            # rein geometrische Ring-Punkte liegen deutlich seltener auf Inseln.
            # Scheitert auch das, fliegt der Fehler (die Gegend ist nicht routbar).
            wps = select_loop_waypoints(start_lat, start_lon, scaled_target, (), vias=vias)
            track = _route_loop([home, *wps, home], route)
        actual_km = track.length_m / 1000.0
        # Die bisher BESTE Iteration behalten (nicht einfach die letzte) — sonst
        # könnte ein Nachjustier-Ausreißer die gute Runde überschreiben.
        err = abs(actual_km - target_km)
        if err < best_err:
            best, best_err, best_iteration = track, err, i
        if actual_km <= 0 or err <= tolerance * target_km:
            break
        # Ziel-Skala nachziehen, gegen Ausreißer gedeckelt.
        scale = max(0.3, min(2.0, scale * (target_km / actual_km)))

    assert best is not None
    return RoutePlan(
        coords=best.coords,
        length_m=best.length_m,
        duration_s=best.duration_s,
        target_km=target_km,
        iterations=best_iteration,
    )
