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
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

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


def gravel_cells(
    points: Sequence[TrackPoint],
    surfaces: Sequence[Surface | None],
    *,
    cell_m: float = EXPLORATION_CELL_M,
) -> dict[Cell, float]:
    """Schotter-Meter je Rasterzelle — eine reine Eigenschaft DIESER Fahrt.

    Kennt weder Historie noch andere Fahrten. Wer wann was zuerst befahren hat,
    entscheidet `new_gravel_by_ride`. Diese Trennung ist der Grund, warum
    Neuland nachträglich richtigstellbar ist: Die Zellen einer Fahrt ändern sich
    nie, die Antwort „war das neu?" schon.
    """
    if len(points) != len(surfaces):
        raise ValueError("points und surfaces müssen gleich lang sein")

    cells: dict[Cell, float] = {}
    for start, end, surface in zip(points, points[1:], surfaces):
        if surface not in GRAVEL_SURFACES:
            continue
        cell = cell_of(start.latitude_deg, start.longitude_deg, cell_m)
        cells[cell] = cells.get(cell, 0.0) + haversine_m(
            start.latitude_deg, start.longitude_deg, end.latitude_deg, end.longitude_deg
        )
    return cells


@dataclass(frozen=True, slots=True)
class RideTrace:
    """Was eine Fahrt zur Erkundung beiträgt: wann sie war, welche Zellen sie hat."""

    start_time: datetime
    cells: Mapping[Cell, float]


def new_gravel_by_ride(
    traces: Sequence[RideTrace], visited: Collection[Cell] = ()
) -> list[float]:
    """Neuland je Fahrt — nach FAHRT-Chronologie, nicht nach Upload-Reihenfolge.

    Liefert die Meter neuen Schotters je Fahrt in der Reihenfolge der Eingabe.
    Entdeckt hat eine Zelle, wer sie als Erster BEFAHREN hat; wer später über
    dieselbe Straße rollt, findet dort nichts Neues mehr.

    `visited` ist Terrain, das als „schon vor allem hier Gezeigten befahren"
    gilt. Gebraucht wird es für Fahrten aus der Zeit vor dieser Rechnung: Sie
    haben keine gespeicherten Zellen, ihr Gebiet steckt aber in der Historie des
    Fahrers. Ohne diesen Startwert würde deren Terrain erneut als Neuland zählen.

    Warum das eine eigene Funktion ist, statt beim Upload nebenbei zu passieren:
    Vorher wuchs die Historie in der Reihenfolge des HOCHLADENS. Wer seine
    Mai-Fahrt nach der Juni-Fahrt einspielte, bekam für den Mai fast kein
    Neuland — obwohl er dort zuerst war. Dieselben Fahrten ergaben je nach
    Upload-Reihenfolge verschiedene Ergebnisse; das bricht §3 („ehrlicher
    Spiegel"). Hier hängt das Ergebnis nur noch an den Fahrten selbst.

    Gleichstand der Startzeit ist ausgeschlossen: (Nutzer, Startzeit) ist
    eindeutig (§15.1).
    """
    reihenfolge = sorted(range(len(traces)), key=lambda i: traces[i].start_time)
    gesehen: set[Cell] = set(visited)
    result = [0.0] * len(traces)
    for i in reihenfolge:
        cells = traces[i].cells
        result[i] = sum(m for cell, m in cells.items() if cell not in gesehen)
        gesehen |= set(cells)
    return result


def gravel_exploration(
    points: Sequence[TrackPoint],
    surfaces: Sequence[Surface | None],
    visited: Collection[Cell] = (),
    *,
    cell_m: float = EXPLORATION_CELL_M,
    min_new_gravel_m: float = EXPLORATION_MIN_NEW_GRAVEL_M,
) -> ExplorationResult:
    """Prüft eine Fahrt auf NEU befahrenen Schotter gegen eine gegebene Historie.

    `surfaces` ist die Ausgabe von ``match_surfaces(points, ...)``: je Trackpunkt
    die OSM-Untergrundklasse oder None (kein Weg in Reichweite). `visited` sind
    schon entdeckte Gravel-Zellen. Gezählt werden die Meter auf Gravel
    (GRAVEL_SURFACES) in Zellen, die noch nicht in `visited` stecken.
    """
    cells = gravel_cells(points, surfaces, cell_m=cell_m)
    neu = {cell: m for cell, m in cells.items() if cell not in set(visited)}
    new_gravel_m = sum(neu.values())
    return ExplorationResult(
        new_gravel_m=new_gravel_m,
        discovered_cells=frozenset(neu),
        completed=new_gravel_m >= min_new_gravel_m,
    )
