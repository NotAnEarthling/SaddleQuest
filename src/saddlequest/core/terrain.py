"""Revier-Ableitung: In welchem Gelände fährt dieser Nutzer? (PROJECT.md §9/§12)

Der harte Quest-Slot ist physikalisch Schwellen-Intervall-Arbeit und damit
gelände-UNABHÄNGIG — dieselben Intervalle gehen am Berg, gegen den Wind oder auf
der langen Geraden. Nur die NARRATIVE nennt einen Anstieg. Damit sie nicht lügt
(§3 „ehrlicher Spiegel"), muss sie zum Revier passen: „hart am Anstieg" gehört
dahin, wo es Anstiege gibt; im flachen Brandenburg ist es fehl am Platz.

Das Revier ist eine BEOBACHTUNG aus den Fahrten, kein Profilfeld — es kann sich
ändern (Umzug, Urlaubswoche in den Bergen), also wird es rollend aus den letzten
Fahrten bestimmt. Maß ist Höhenmeter je Kilometer: robust gegen die absolute
Streckenlänge (eine kurze und eine lange Runde im selben Terrain liefern dasselbe
hm/km).

EHRLICHKEIT ÜBER DIE GRENZE (§3/§21): Es gibt nur ZWEI Zustände, FLACH und
HÜGELIG, getrennt von EINER Schwelle (constants.TERRAIN_FLAT_MAX_M_PER_KM). Die
flache Seite ist an echten Fahrten belegt; die hügelige nicht (bislang keine
Bergfahrt). „Hügelig" bündelt darum vorerst alles von wellig bis alpin — eine
zweite Grenze zu ziehen wäre eine Behauptung ohne Datenbasis. Fürs Verhalten
reicht der Split ohnehin: Wellig wie alpin bekommen dasselbe Anstiegs-Narrativ.

None-Revier heißt „unbekannt", nicht „flach": Wer keine Fahrt MIT Höhendaten hat
(reine Bestandsfahrten, oder ein brandneues Konto), hat kein ableitbares Revier.
Der Aufrufer behandelt „unbekannt" bewusst wie „kein Anstiegs-Grund" — die
vorsichtige Wahl, denn „am Anstieg" ist die Aussage, die schiefgehen kann.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from statistics import median

from .constants import (
    REVIER_WINDOW_RIDES,
    TERRAIN_FLAT_MAX_M_PER_KM,
    TERRAIN_HILLY_MIN_RELIEF_M,
)


class Terrain(Enum):
    """Das Revier eines Nutzers — bewusst nur zwei Zustände (siehe Modul-Docstring)."""

    FLACH = "flach"
    HUEGELIG = "huegelig"


@dataclass(frozen=True, slots=True)
class TerrainSample:
    """Was die Revier-Ableitung von einer Fahrt braucht — DB-frei (RideSummary-Muster).

    `ascent_m` None = keine Höhendaten (Bestandsfahrt oder Fahrt ohne Höhen);
    solche Fahrten tragen nichts zur Ableitung bei.
    """

    start_time: datetime
    ascent_m: float | None
    distance_m: float


@dataclass(frozen=True, slots=True)
class TerrainProfile:
    """Das abgeleitete Revier plus die Datenbasis, aus der es stammt.

    `terrain` None = unbekannt (keine Fahrt mit Höhendaten). `median_m_per_km`
    trägt dann ebenfalls None. `sample_size` ist die Zahl der tatsächlich
    verwendeten Fahrten (≤ REVIER_WINDOW_RIDES) — ehrlich zeigbar, wie schmal
    die Grundlage noch ist.
    """

    terrain: Terrain | None
    median_m_per_km: float | None
    sample_size: int


def ride_ascent_per_km(ascent_m: float | None, distance_m: float) -> float | None:
    """Höhenmeter je Kilometer einer Fahrt; None ohne Höhendaten oder Strecke.

    Getrennt herausgezogen, weil dasselbe Maß auch anderswo nützlich ist (z. B.
    eine Fahrt-Detailansicht) und der Nullstellen-Guard dann nur einmal steht.
    """
    if ascent_m is None or distance_m <= 0:
        return None
    return ascent_m / (distance_m / 1000.0)


def classify_terrain(
    samples: Sequence[TerrainSample], window: int = REVIER_WINDOW_RIDES
) -> TerrainProfile:
    """Das Revier aus den letzten `window` Fahrten MIT Höhendaten (§9/§12).

    Median der Höhenmeter/km statt Mittel: Eine einzelne Bergtour im flachen
    Alltag soll das Revier nicht kippen. Ein echter Wechsel ins Hügelland
    verschiebt den Median dagegen, sobald er die Mehrheit des Fensters stellt —
    genau die gewollte Trägheit.

    Fahrten ohne Höhendaten (ascent_m None) oder ohne Strecke fallen raus; das
    Fenster greift NACH dieser Filterung, damit „letzte 10 Fahrten" die letzten
    10 tatsächlich vermessenen meint und nicht von Bestandsfahrten verwässert
    wird. Ohne verwertbare Fahrt: Revier unbekannt (terrain None).
    """
    per_km = [
        pk
        for s in sorted(samples, key=lambda s: s.start_time, reverse=True)
        if (pk := ride_ascent_per_km(s.ascent_m, s.distance_m)) is not None
    ][:window]

    if not per_km:
        return TerrainProfile(terrain=None, median_m_per_km=None, sample_size=0)

    mid = median(per_km)
    terrain = Terrain.FLACH if mid <= TERRAIN_FLAT_MAX_M_PER_KM else Terrain.HUEGELIG
    return TerrainProfile(terrain=terrain, median_m_per_km=mid, sample_size=len(per_km))


def classify_location_terrain(relief_m: float) -> Terrain:
    """Revier aus dem Höhen-RELIEF um einen Ort (§9, standortbasiert).

    Ergänzt `classify_terrain` (das aus Fahrten ableitet) um einen VORAUS-
    schauenden Blick: die Geländespanne rund um eine Position sagt sofort, ob
    dort Anstiege warten — entscheidend für den Urlaubsort, an dem noch keine
    Fahrt vorliegt. Dieselben zwei Zustände, dieselbe Ehrlichkeit über die Grenze
    (siehe Modul-Docstring): unter der Reliefschwelle flach, sonst hügelig.
    """
    return Terrain.FLACH if relief_m < TERRAIN_HILLY_MIN_RELIEF_M else Terrain.HUEGELIG
