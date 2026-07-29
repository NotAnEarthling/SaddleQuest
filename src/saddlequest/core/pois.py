"""POI-Erkundung: die zwei Wege zur Entdeckung, rein funktional (PROJECT.md §10.1).

Dieses Modul ist der Kern der interaktiven Entdecker-Karte und darf — wie der
Rest von `core/` — NICHTS von DB, FastAPI oder UI wissen: Koordinaten rein,
Entdeckungs-Urteil raus. Zwei Wege, dieselbe Frage „warst du hier?":

* **Live-Check-in** (`check_presence`): Das Gerät meldet Position + Genauigkeit,
  der Server rechnet den Abstand zum POI neu und entscheidet. Die gemeldete
  Genauigkeit wird als Toleranz abgezogen — aber nur bis zu einem Deckel
  (POI_MAX_ACCURACY_M), sonst wäre „ich orte halt sehr ungenau" ein Freifahrt-
  schein (§10: kein Cheese).
* **Fahrt-Track** (`pois_near_track`): Eine importierte Fahrt kam am POI vorbei —
  dieselbe Nähe-Idee wie in exploration.py, nur an Punkten statt an Zellen.

Warum der Server IMMER neu rechnet und nie dem Client-„bin nah dran" glaubt:
Der Client ist nicht vertrauenswürdig. Das Urteil gehört auf den Server, und
weil es eine reine Funktion ist, ist es hier voll testbar (der Moat).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from .constants import POI_DISCOVERY_RADIUS_M, POI_MAX_ACCURACY_M
from .models import TrackPoint
from .physics import haversine_m


@dataclass(frozen=True, slots=True)
class PresenceCheck:
    """Urteil einer Live-Check-in-Prüfung.

    `distance_m` ist der rohe Abstand Spieler↔POI (immer gesetzt, auch bei
    Ablehnung — die UI kann „noch 120 m" anzeigen). `within` ist die Entscheidung,
    `reason` ihr Grund: "ok" | "too_far" | "accuracy_too_poor".
    """

    distance_m: float
    within: bool
    reason: str


def check_presence(
    player_lat_deg: float,
    player_lon_deg: float,
    accuracy_m: float | None,
    poi_lat_deg: float,
    poi_lon_deg: float,
    *,
    radius_m: float = POI_DISCOVERY_RADIUS_M,
    max_accuracy_m: float = POI_MAX_ACCURACY_M,
) -> PresenceCheck:
    """Steht der Spieler nah genug am POI, um ihn zu entdecken?

    Akzeptiert, wenn ``Abstand − Toleranz ≤ radius_m``. Die Toleranz ist die vom
    Gerät gemeldete Genauigkeit (``accuracy_m``) — ein ehrliches Zugeständnis an
    GPS-Streuung. Ist die Genauigkeit aber schlechter als ``max_accuracy_m``,
    wird ohne weitere Rechnung mit "accuracy_too_poor" abgelehnt: Sonst würde
    eine gemeldete Riesen-Ungenauigkeit jeden Abstand auffressen (§10.1).

    ``accuracy_m`` darf None sein (Gerät meldet keine Genauigkeit) — dann zählt
    der rohe Abstand ohne Toleranz. Negative/near-zero Werte werden als „keine
    Toleranz" behandelt.
    """
    distance_m = haversine_m(player_lat_deg, player_lon_deg, poi_lat_deg, poi_lon_deg)

    if accuracy_m is not None and accuracy_m > max_accuracy_m:
        return PresenceCheck(distance_m=distance_m, within=False, reason="accuracy_too_poor")

    tolerance_m = accuracy_m if (accuracy_m is not None and accuracy_m > 0.0) else 0.0
    within = (distance_m - tolerance_m) <= radius_m
    return PresenceCheck(
        distance_m=distance_m,
        within=within,
        reason="ok" if within else "too_far",
    )


@dataclass(frozen=True, slots=True)
class PoiPoint:
    """Ein POI, so schlank wie der Kern ihn braucht: Identität + Ort + Radius.

    Bewusst von der DB-Tabelle entkoppelt — die API baut diese Punkte aus `Poi`,
    der Kern kennt nur Zahlen. `radius_m` None → globaler Default.
    """

    poi_id: int
    latitude_deg: float
    longitude_deg: float
    radius_m: float | None = None


def pois_near_track(
    points: Sequence[TrackPoint],
    pois: Iterable[PoiPoint],
    *,
    radius_m: float = POI_DISCOVERY_RADIUS_M,
) -> frozenset[int]:
    """IDs der POIs, an denen die Fahrt (irgendein Trackpunkt) vorbeikam.

    Ein POI gilt als erreicht, sobald ein einziger Trackpunkt innerhalb seines
    Radius liegt (POI-eigener Radius vor globalem Default). Reine Eigenschaft
    DIESER Fahrt — ob die Entdeckung „neu" ist, entscheidet erst der Abgleich mit
    der Entdeckungs-Historie in der DB-Schicht (wie new_gravel_by_ride).

    Naiv O(POIs × Punkte); für die Punktzahl einer verdichteten Fahrt und die
    POI-Dichte einer Region völlig ausreichend. Räumliche Indizes erst, wenn ein
    echtes Profil sie fordert (§21).
    """
    reached: set[int] = set()
    for poi in pois:
        limit = poi.radius_m if poi.radius_m is not None else radius_m
        for point in points:
            if (
                haversine_m(
                    point.latitude_deg,
                    point.longitude_deg,
                    poi.latitude_deg,
                    poi.longitude_deg,
                )
                <= limit
            ):
                reached.add(poi.poi_id)
                break
    return frozenset(reached)


# --- OSM-Herkunft: Tags → Kategorie (§10.1) ---------------------------------
# Analog zu core/surfaces.surface_from_tags: die Deutung von OSM-Tags ist
# Domänenwissen und gehört in den Kern; der Overpass-Adapter iteriert nur das
# JSON und ruft hier an. Die Kategorie steuert Icon und Erzählung, nicht die
# Physik — darum ein schlichter String, kein Enum-Zwang (das Vokabular wächst).

#: (OSM-Key, OSM-Value, Saddlequest-Kategorie) — der Reihenfolge nach geprüft,
#: erste Übereinstimmung gewinnt. Attraktion/Kunstwerk bewusst ZULETZT, damit ein
#: als „attraction" mitgetaggtes Schloss trotzdem als „castle" zählt.
_CATEGORY_BY_TAG: tuple[tuple[str, str, str], ...] = (
    ("tourism", "viewpoint", "viewpoint"),
    ("natural", "peak", "peak"),
    ("man_made", "observation_tower", "tower"),
    ("historic", "castle", "castle"),
    ("historic", "fort", "castle"),
    ("historic", "ruins", "ruins"),
    ("historic", "monument", "monument"),
    ("historic", "memorial", "monument"),
    ("natural", "waterfall", "waterfall"),
    ("waterway", "waterfall", "waterfall"),
    ("tourism", "artwork", "artwork"),
    ("tourism", "attraction", "attraction"),
)


def poi_category_from_tags(tags: Mapping[str, str]) -> str | None:
    """OSM-Tags → Saddlequest-Kategorie, oder None (kein POI, der uns interessiert).

    Sonderfall Turm: `man_made=tower` ist zu breit (Strommast, Wasserturm, …) —
    nur ein Aussichtsturm (`tower:type=observation`) zählt. Daneben deckt
    `man_made=observation_tower` (die neuere Schreibweise) die Tabelle ab.
    """
    if tags.get("man_made") == "tower" and tags.get("tower:type") == "observation":
        return "tower"
    for key, value, category in _CATEGORY_BY_TAG:
        if tags.get(key) == value:
            return category
    return None


@dataclass(frozen=True, slots=True)
class PoiCandidate:
    """Ein aus OSM gelesener POI, fertig zum Upsert in die `pois`-Tabelle.

    `osm_ref` ist die stabile OSM-Identität "typ/id" (z. B. "node/240109189");
    daran hängt die Deduplizierung, damit derselbe Punkt über mehrere Viewport-
    Abfragen hinweg nur einmal entsteht.
    """

    osm_ref: str
    category: str
    name: str | None
    latitude_deg: float
    longitude_deg: float
