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


#: Obergrenze einer EINZELNEN Etappe [km] in einer BRouter-Anfrage. Nur echte
#: Riesen-Etappen (sehr große Ziel-Distanz) werden darüber noch geteilt; normale
#: Via-zu-Via-Etappen (~15 km) bleiben ganz, damit BRouter sie FREI routet (keine
#: erzwungenen Zwischenpunkte → keine Längen-Aufblähung). Wie beim Punkt-zu-Punkt.
_LEG_MAX_SEGMENT_KM = 35.0


def _route_loop_legs(
    waypoints: Sequence[tuple[float, float]],
    route: Callable[[list[tuple[float, float]]], RoutedTrack],
) -> RoutedTrack:
    """Routet eine Rundtour ETAPPENWEISE: jede Via-zu-Via-Etappe als EIGENE
    BRouter-Anfrage, dann zusammengefügt.

    Zwei Fliegen mit einer Klappe (Pi 3 B+): (1) jede Anfrage ist klein → bleibt
    unter BRouters ~3-s-Watchdog, der die ganze Schleife-in-einem-Aufruf reißen
    würde; (2) BRouter routet jede Etappe FREI (ohne erzwungene Zwischenpunkte auf
    der Luftlinie) → die Route bläht sich nicht auf (früher: 62 km angefragt →
    92 km geliefert). Nur eine einzeln zu lange Etappe wird noch geteilt.

    Robust gegen NICHT anbindbare Vias: ein Neuland-Feld liegt (per Definition
    unerkundet) manchmal auf Acker/Wald/Wasser ohne Weg in Reichweite — BRouter
    meldet dann „target island". Solche Vias werden ÜBERSPRUNGEN (von der letzten
    erreichten Stelle direkt zum nächsten Punkt weiter), statt die ganze Route
    scheitern zu lassen. Nur wenn GAR keine Etappe routbar ist, fliegt der Fehler."""
    coords: list[tuple[float, float]] = []
    length_m = 0.0
    duration_s = 0.0
    prev = waypoints[0]
    last_error: BrouterError | None = None
    routed_any = False
    for wp in waypoints[1:]:
        try:
            leg = route(densify_path([prev, wp], max_segment_km=_LEG_MAX_SEGMENT_KM))
        except BrouterError as err:
            # Diese Via ist nicht routbar → überspringen, von `prev` aus weiter.
            last_error = err
            continue
        seg = leg.coords
        # Doppelten Verbindungspunkt zwischen zwei Etappen vermeiden.
        if coords and seg and seg[0] == coords[-1]:
            seg = seg[1:]
        coords.extend(seg)
        length_m += leg.length_m
        duration_s += leg.duration_s
        prev = wp
        routed_any = True
    if not routed_any:
        raise last_error or BrouterError("Keine routbare Etappe.")
    return RoutedTrack(coords=coords, length_m=length_m, duration_s=duration_s)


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
    for i in range(1, max_iterations + 1):
        scaled_target = target_km * scale
        iter_candidates = candidates_fn(scaled_target) if candidates_fn is not None else candidates
        wps = select_loop_waypoints(start_lat, start_lon, scaled_target, iter_candidates, vias=vias)
        # ETAPPENWEISE routen (jede Via-zu-Via-Etappe eigene Anfrage): bleibt unter
        # dem Pi-Watchdog UND bläht die Länge nicht auf (siehe _route_loop_legs).
        track = _route_loop_legs([(start_lat, start_lon), *wps, (start_lat, start_lon)], route)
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
