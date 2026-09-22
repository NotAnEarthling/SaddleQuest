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


#: Maximale Länge eines Schleifen-Teilstücks [km], das in EINEM BRouter-Aufruf
#: liegt. Bewusst KLEINER als beim Punkt-zu-Punkt (dort 35 km): eine Rundtour
#: schickt Start + mehrere Vias + Rückweg in einer Anfrage, und auf dem schwachen
#: Pi 3 B+ kann ein langes, wenig eingegrenztes Teilstück BRouters
#: Thread-Priority-Watchdog (~3 s) reißen („operation killed"). Mehr, kürzere
#: Stützpunkte grenzen die Suche je Abschnitt eng ein → jede A*-Suche ist winzig
#: und schnell, die Gesamt-Anfrage bleibt unter dem Watchdog. Kürzere Segmente
#: folgen etwas direkter der Luftlinie zwischen den Vias — auf dem Pi der
#: richtige Tausch (verlässliche Route vor maximal kurviger).
LOOP_MAX_SEGMENT_KM = 9.0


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
    max_iterations: int = 4,
    tolerance: float = 0.12,
) -> RoutePlan:
    """Rundtour ~``target_km`` planen: Via-Wahl (Kern) + BRouter + Feinschliff.

    Weil echte Wege länger sind als die Luftlinie, weicht die erste BRouter-Länge
    von der Ziellänge ab. Wir skalieren dann die an den Kern übergebene Ziellänge
    (kleiner, wenn zu lang; größer, wenn zu kurz) und fragen erneut — wenige
    Iterationen genügen. ``router`` ist injizierbar (Default: fetch_route), damit
    die Schleife ohne laufenden BRouter testbar ist.

    Wirft BrouterError, wenn keine Route zustande kommt (z. B. fehlende Region).
    """
    if target_km <= 0:
        raise BrouterError("Ziel-Distanz ist 0 — keine Route möglich.")
    route = router if router is not None else (lambda pts: fetch_route(pts))

    scale = 1.0
    best: RoutedTrack | None = None
    iterations = 0
    for i in range(1, max_iterations + 1):
        iterations = i
        wps = select_loop_waypoints(start_lat, start_lon, target_km * scale, candidates, vias=vias)
        # Schleifen-Segmente in KURZE Abschnitte teilen (LOOP_MAX_SEGMENT_KM) —
        # sonst reißt eine lange, wenig eingegrenzte BRouter-Suche auf dem Pi den
        # 3-s-Watchdog (bei großen Ziel-Distanzen wie 60+ km beobachtet).
        points = densify_path(
            [(start_lat, start_lon), *wps, (start_lat, start_lon)],
            max_segment_km=LOOP_MAX_SEGMENT_KM,
        )
        track = route(points)
        best = track
        actual_km = track.length_m / 1000.0
        if actual_km <= 0:
            break
        if abs(actual_km - target_km) <= tolerance * target_km:
            break
        # Ziel-Skala nachziehen, gegen Ausreißer gedeckelt.
        scale = max(0.3, min(2.0, scale * (target_km / actual_km)))

    assert best is not None
    return RoutePlan(
        coords=best.coords,
        length_m=best.length_m,
        duration_s=best.duration_s,
        target_km=target_km,
        iterations=iterations,
    )
