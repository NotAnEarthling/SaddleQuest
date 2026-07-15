"""Tests für Erkundungs-Quests (§10 Typ 4) — der verifizierbare Gravel-Moat.

Kernversprechen: NEUER Schotter zählt, bekannter nicht, Asphalt nie — und die
Historie ist ride-übergreifend stabil (Keine Selbstauskunft, kein Cheese).
"""

from datetime import datetime, timedelta, timezone

import pytest

from saddlequest.core.constants import EXPLORATION_MIN_NEW_GRAVEL_M, Surface
from saddlequest.core.exploration import cell_of, gravel_exploration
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
