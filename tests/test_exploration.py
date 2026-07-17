"""Tests für Erkundungs-Quests (§10 Typ 4) — der verifizierbare Gravel-Moat.

Kernversprechen: NEUER Schotter zählt, bekannter nicht, Asphalt nie — und die
Historie ist ride-übergreifend stabil (Keine Selbstauskunft, kein Cheese).
"""

from datetime import datetime, timedelta, timezone

import pytest

from saddlequest.core.constants import EXPLORATION_MIN_NEW_GRAVEL_M, Surface
from saddlequest.core.exploration import (
    RideTrace,
    cell_of,
    gravel_cells,
    gravel_exploration,
    new_gravel_by_ride,
)
from saddlequest.core.models import TrackPoint
from saddlequest.core.quests import QuestType, exploration_quest

BASE = datetime(2026, 7, 15, 8, 0, tzinfo=timezone.utc)


def _line(n, *, lat=50.0, lon0=8.0, dlon=0.001):
    """Eine Linie aus n Punkten; 0,001° Länge ≈ 71 m bei 50° Breite,
    also je Segment eine neue 50-m-Zelle."""
    return tuple(
        TrackPoint(
            time=BASE + timedelta(seconds=i),
            latitude_deg=lat,
            longitude_deg=lon0 + i * dlon,
        )
        for i in range(n)
    )


# --- Neuheit: neuer Schotter zählt, Erfüllung ab Schwelle -------------------------


def test_neuer_schotter_wird_gezaehlt_und_erfuellt():
    points = _line(10)  # ~9 × 71 m ≈ 644 m neuer Schotter
    surfaces = [Surface.GRAVEL_COMPACTED] * len(points)
    result = gravel_exploration(points, surfaces, visited=())
    assert result.new_gravel_m > EXPLORATION_MIN_NEW_GRAVEL_M
    assert result.completed is True
    assert len(result.discovered_cells) == len(points) - 1  # jeder Startpunkt eine Zelle


def test_zu_kurzer_neuer_schotter_erfuellt_nicht():
    points = _line(4)  # ~3 × 71 m ≈ 214 m < Schwelle
    surfaces = [Surface.GRAVEL_COMPACTED] * len(points)
    result = gravel_exploration(points, surfaces, visited=())
    assert 0 < result.new_gravel_m < EXPLORATION_MIN_NEW_GRAVEL_M
    assert result.completed is False


@pytest.mark.parametrize("surface", [Surface.GRAVEL_COMPACTED, Surface.GRAVEL_ROUGH, Surface.TRAIL])
def test_alle_unbefestigten_klassen_zaehlen_als_gravel(surface):
    points = _line(10)
    result = gravel_exploration(points, [surface] * len(points), visited=())
    assert result.new_gravel_m > 0


# --- Nur verifizierbarer Untergrund zählt (kein Cheese) ---------------------------


def test_asphalt_zaehlt_nicht():
    points = _line(10)
    result = gravel_exploration(points, [Surface.ASPHALT] * len(points), visited=())
    assert result.new_gravel_m == 0.0
    assert result.completed is False
    assert result.discovered_cells == frozenset()


def test_kein_weg_zugeordnet_zaehlt_nicht():
    # None = kein OSM-Weg in Reichweite → nicht verifizierbar → keine Erkundung.
    points = _line(10)
    result = gravel_exploration(points, [None] * len(points), visited=())
    assert result.new_gravel_m == 0.0


def test_nur_die_gravel_segmente_zaehlen():
    points = _line(10)
    # Erste 4 Startpunkte Gravel, Rest Asphalt.
    surfaces = [Surface.GRAVEL_COMPACTED] * 4 + [Surface.ASPHALT] * 6
    result = gravel_exploration(points, surfaces, visited=())
    assert len(result.discovered_cells) == 4


# --- Historie: bekannter Schotter zählt nicht erneut ------------------------------


def test_bekannter_schotter_zaehlt_nicht():
    points = _line(10)
    surfaces = [Surface.GRAVEL_COMPACTED] * len(points)
    first = gravel_exploration(points, surfaces, visited=())
    # Historie um die Funde ergänzt — zweite Fahrt über dieselbe Straße:
    second = gravel_exploration(points, surfaces, visited=first.discovered_cells)
    assert second.new_gravel_m == 0.0
    assert second.completed is False
    assert second.discovered_cells == frozenset()


def test_neues_terrain_zaehlt_trotz_bestehender_historie():
    known = _line(10, lat=50.0, lon0=8.0)
    surfaces = [Surface.GRAVEL_COMPACTED] * len(known)
    history = gravel_exploration(known, surfaces, visited=()).discovered_cells
    # Ganz andere Gegend, gleiche Historie im Gepäck:
    fresh = _line(10, lat=51.0, lon0=9.0)
    result = gravel_exploration(fresh, surfaces, visited=history)
    assert result.new_gravel_m > EXPLORATION_MIN_NEW_GRAVEL_M
    assert result.completed is True


# --- Rasterzelle: deterministisch und ride-übergreifend stabil --------------------


def test_zelle_ist_deterministisch_und_lokal_stabil():
    # Zwei Koordinaten ~5 m auseinander landen in derselben 50-m-Zelle …
    assert cell_of(50.0, 8.0) == cell_of(50.0, 8.00007)
    # … eine ~200 m entfernte nicht.
    assert cell_of(50.0, 8.0) != cell_of(50.0, 8.003)


# --- Robustheit -------------------------------------------------------------------


def test_ungleiche_laengen_sind_ein_fehler():
    points = _line(3)
    with pytest.raises(ValueError):
        gravel_exploration(points, [Surface.GRAVEL_COMPACTED] * 2, visited=())


def test_leere_fahrt_ist_leer():
    result = gravel_exploration((), [], visited=())
    assert result.new_gravel_m == 0.0
    assert result.completed is False


# --- Die Quest selbst: nicht leistungsbasiert -------------------------------------


def test_erkundungs_quest_ist_leistungsunabhaengig():
    quest = exploration_quest()
    assert quest.quest_type is QuestType.EXPLORATION
    assert quest.duration_min is None
    assert quest.intervals is None  # keine Dosierung nach Form-Stufe


# --- Chronologie statt Upload-Reihenfolge (§10 Typ 4, §3) ----------------------------


def _trace(tag: int, punkte, surfaces) -> RideTrace:
    return RideTrace(
        start_time=datetime(2026, 5, tag, 10, 0, tzinfo=timezone.utc),
        cells=gravel_cells(punkte, surfaces),
    )


def test_gravel_cells_kennt_keine_historie():
    """Die Zellen einer Fahrt sind ihre Eigenschaft — unabhaengig von allem anderen."""
    punkte = _line(5)
    surfaces = (Surface.GRAVEL_COMPACTED,) * 5
    einmal = gravel_cells(punkte, surfaces)
    nochmal = gravel_cells(punkte, surfaces)
    assert einmal == nochmal
    assert sum(einmal.values()) > 0
    assert all(m > 0 for m in einmal.values())


def test_asphalt_liefert_keine_zellen():
    assert gravel_cells(_line(5), (Surface.ASPHALT,) * 5) == {}


def test_wer_zuerst_faehrt_entdeckt():
    """Der Kern: die frueher GEFAHRENE Fahrt bekommt das Neuland."""
    punkte = _line(5)
    surfaces = (Surface.GRAVEL_COMPACTED,) * 5
    mai = _trace(20, punkte, surfaces)
    juni = _trace(21, punkte, surfaces)  # dieselbe Strasse, spaeter

    mai_m, juni_m = new_gravel_by_ride([mai, juni])
    assert mai_m > 0  # war zuerst da
    assert juni_m == 0.0  # nichts Neues


def test_upload_reihenfolge_aendert_nichts():
    """Der eigentliche Fix (gefunden 16.07.2026 an Nils' echten Daten).

    Seine Mai-Fahrt bekam nur 922 m Neuland statt ihres vollen Anteils, weil er
    sie NACH den Juni-Fahrten hochlud — die hatten das Terrain schon fuer sich
    beansprucht. Dieselben Fahrten, andere Upload-Reihenfolge, anderes Ergebnis:
    das bricht §3 ("ehrlicher Spiegel"). Jetzt zaehlt nur noch, wann gefahren
    wurde.
    """
    punkte = _line(5)
    surfaces = (Surface.GRAVEL_COMPACTED,) * 5
    mai = _trace(20, punkte, surfaces)
    juni = _trace(21, punkte, surfaces)

    chronologisch = new_gravel_by_ride([mai, juni])
    verkehrt_herum = new_gravel_by_ride([juni, mai])

    # Gleiche Fahrten -> gleiches Ergebnis je Fahrt, egal in welcher Reihenfolge
    # sie in die Funktion gehen.
    assert chronologisch == [verkehrt_herum[1], verkehrt_herum[0]]


def test_teilweise_ueberlappung_zaehlt_nur_das_wirklich_neue():
    gravel = (Surface.GRAVEL_COMPACTED,) * 5
    kurz = _trace(20, _line(3), gravel[:3])  # Zellen A, B
    lang = _trace(21, _line(5), gravel)  # Zellen A, B, C, D — spaeter

    kurz_m, lang_m = new_gravel_by_ride([kurz, lang])
    assert kurz_m > 0
    assert lang_m > 0  # der verlaengerte Teil ist neu
    assert lang_m < sum(gravel_cells(_line(5), gravel).values())  # aber nicht alles


def test_einzelne_fahrt_ist_komplett_neu():
    punkte = _line(5)
    surfaces = (Surface.GRAVEL_COMPACTED,) * 5
    (nur_eine,) = new_gravel_by_ride([_trace(20, punkte, surfaces)])
    assert nur_eine == pytest.approx(sum(gravel_cells(punkte, surfaces).values()))


def test_ohne_fahrten_leere_liste():
    assert new_gravel_by_ride([]) == []
