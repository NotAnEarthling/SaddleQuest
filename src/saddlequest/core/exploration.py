"""Erkundungs-Quests: die Gravel-Seele als verifizierbares Abenteuer (PROJECT.md §10 Typ 4).

Anders als die Trainings-Quests (Erholung/Grundlage/Hügel-Boss/Sprint-Hinterhalt)
ist die Erkundungs-Quest NICHT leistungsbasiert: sie fragt nicht „wie hart?",
sondern „warst du schon hier?". Erfüllt wird sie, wenn eine Fahrt echten NEUEN
Schotter befährt — verifiziert gegen OSM (surface-Tag, core/surfaces.py) UND die
persönliche Historie (schon befahrene Rasterzellen). Beide Belege stammen aus den
Fahrtdaten: keine Selbstauskunft, kein Cheese (§10).

Dieses Modul ist REIN: Trackpunkte + zugeordnete Untergründe + besuchte Zellen
rein → Meter neuer Schotter + neu entdeckte Zellen raus. Das Speichern der
Historie ist Sache der DB-Schicht.

Das Raster ist bewusst ein FESTES GLOBALES Gitter (nicht die lokale Projektion
um den Fahrtstart aus surfaces.py): nur so ergibt dieselbe Straße über
verschiedene Fahrten hinweg denselben Zellschlüssel — Voraussetzung dafür, dass
„schon befahren" ride-übergreifend funktioniert.
"""

from __future__ import annotations

import math
from collections.abc import Collection, Sequence
from dataclasses import dataclass

from .constants import (
    EXPLORATION_CELL_M,
    EXPLORATION_MIN_NEW_GRAVEL_M,
    GRAVEL_SURFACES,
    Surface,
)
from .models import TrackPoint
from .physics import haversine_m

#: Meter pro Grad Breitengrad (wie in surfaces.py; hier für das globale Raster).
_M_PER_DEG_LAT = 111_320.0

#: Eine Rasterzelle des globalen Entdeckungs-Gitters (lat-Index, lon-Index).
Cell = tuple[int, int]


@dataclass(frozen=True, slots=True)
class ExplorationResult:
    """Ergebnis der Erkundungs-Prüfung einer Fahrt.

    `discovered_cells` sind die neu entdeckten Gravel-Zellen — die DB-Schicht
    vereinigt sie mit der bisherigen Historie, damit dieselbe Straße beim
    nächsten Mal nicht erneut als „neu" zählt.
    """

    new_gravel_m: float
    discovered_cells: frozenset[Cell]
    completed: bool


def cell_of(lat_deg: float, lon_deg: float, cell_m: float = EXPLORATION_CELL_M) -> Cell:
    """Absolute, ride-übergreifend stabile Rasterzelle einer Koordinate.

    Der Längengrad-Meter schrumpft mit dem Breitengrad; er wird pro Breitenband
    (aus dem lat-Index) bestimmt statt aus der Einzelkoordinate, damit die
    Abbildung (lat, lon) → Zelle eine reine, deterministische Funktion bleibt.
    """
    lat_step = cell_m / _M_PER_DEG_LAT
    lat_idx = math.floor(lat_deg / lat_step)
    band_lat = lat_idx * lat_step
    m_per_deg_lon = _M_PER_DEG_LAT * math.cos(math.radians(band_lat))
    lon_step = cell_m / max(m_per_deg_lon, 1.0)  # Guard nahe der Pole
    lon_idx = math.floor(lon_deg / lon_step)
    return (lat_idx, lon_idx)


def gravel_exploration(
    points: Sequence[TrackPoint],
    surfaces: Sequence[Surface | None],
    visited: Collection[Cell] = (),
    *,
    cell_m: float = EXPLORATION_CELL_M,
    min_new_gravel_m: float = EXPLORATION_MIN_NEW_GRAVEL_M,
) -> ExplorationResult:
    """Prüft eine Fahrt auf NEU befahrenen Schotter (§10 Typ 4).

    `surfaces` ist die Ausgabe von ``match_surfaces(points, ...)``: je Trackpunkt
    die OSM-Untergrundklasse oder None (kein Weg in Reichweite). `visited` sind
    die schon früher entdeckten Gravel-Zellen des Fahrers. Gezählt werden die
    Meter jener Segmente, deren Startpunkt auf Gravel liegt (GRAVEL_SURFACES)
    UND deren Rasterzelle noch nicht in `visited` steckt.
    """
    if len(points) != len(surfaces):
        raise ValueError("points und surfaces müssen gleich lang sein")

    visited_set = set(visited)
    new_gravel_m = 0.0
    discovered: set[Cell] = set()
    for start, end, surface in zip(points, points[1:], surfaces):
        if surface not in GRAVEL_SURFACES:
            continue
        cell = cell_of(start.latitude_deg, start.longitude_deg, cell_m)
        if cell in visited_set:
            continue
        new_gravel_m += haversine_m(
            start.latitude_deg, start.longitude_deg, end.latitude_deg, end.longitude_deg
        )
        discovered.add(cell)

    return ExplorationResult(
        new_gravel_m=new_gravel_m,
        discovered_cells=frozenset(discovered),
        completed=new_gravel_m >= min_new_gravel_m,
    )
