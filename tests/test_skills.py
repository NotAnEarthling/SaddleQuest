"""Tests für Auto-Skilling: physik-ehrliche Tree-Zuordnung (PROJECT.md §12)."""

from datetime import datetime, timedelta, timezone

import pytest

from saddlequest.core.constants import GRAVITY_MPS2, SkillTree
from saddlequest.core.models import TrackPoint
from saddlequest.core.skills import (
    skill_points,
    skill_shares,
    suggested_focus,
    total_ascent_m,
)

T0 = datetime(2026, 7, 1, 10, 0, 0, tzinfo=timezone.utc)


def _points(elevations: list[float | None], dt_s: float = 1.0) -> list[TrackPoint]:
    return [
        TrackPoint(
            time=T0 + timedelta(seconds=i * dt_s),
            latitude_deg=52.0 + i * 1e-5,
            longitude_deg=13.0,
            elevation_m=ele,
        )
        for i, ele in enumerate(elevations)
    ]


def _steady(duration_s: int, watts: float) -> tuple[list[float], list[datetime]]:
    """Konstante Watt-Serie in der estimate_ride_power-Konvention (1-s-Segmente)."""
    times = [T0 + timedelta(seconds=i) for i in range(duration_s + 1)]
    return [watts] * len(times), times


# --- Höhenmeter mit Totband -----------------------------------------------------


def test_hoehenjitter_zaehlt_nicht():
    # ±1-m-Rauschen (ganzzahlige Komoot-Höhen) bleibt unter dem Totband.
    wobble = [30.0, 31.0, 30.0, 31.0, 30.0, 31.0, 30.0] * 20
    assert total_ascent_m(_points(wobble)) == 0.0


def test_echter_anstieg_zaehlt_voll():
    climb = [30.0 + i for i in range(51)]  # 50 m am Stück
    assert total_ascent_m(_points(climb)) == pytest.approx(50.0)


def test_zwei_anstiege_mit_abfahrt_dazwischen():
    up1 = [0.0 + i for i in range(21)]  # +20 m
    down = [20.0 - i for i in range(21)]  # -20 m
    up2 = [0.0 + i for i in range(31)]  # +30 m
    assert total_ascent_m(_points(up1 + down + up2)) == pytest.approx(50.0)


def test_punkte_ohne_hoehe_werden_uebersprungen():
    assert total_ascent_m(_points([None, None, None])) == 0.0


# --- Tree-Anteile -----------------------------------------------------------------


def test_flache_ruhige_fahrt_ist_rouleur():
    watts, times = _steady(1800, 150.0)
    shares = skill_shares(_points([30.0] * len(times)), watts, times, ftp_w=200.0, total_mass_kg=80.0)
    assert shares[SkillTree.ROULEUR] == pytest.approx(1.0)
    assert shares[SkillTree.CLIMBER] == 0.0
    assert shares[SkillTree.SPRINTER] == 0.0


def test_kletterarbeit_geht_an_den_climber():
    duration, watts_val, mass, gain = 1000, 200.0, 80.0, 100.0
    watts, times = _steady(duration, watts_val)
    elevations = [30.0 + gain * i / duration for i in range(len(times))]
    shares = skill_shares(_points(elevations), watts, times, ftp_w=200.0, total_mass_kg=mass)
    expected = (mass * GRAVITY_MPS2 * gain) / (watts_val * duration)
    assert shares[SkillTree.CLIMBER] == pytest.approx(expected, rel=0.02)
    assert shares[SkillTree.SPRINTER] == 0.0
    assert shares[SkillTree.ROULEUR] == pytest.approx(1.0 - shares[SkillTree.CLIMBER])


def test_anaerobe_spitzen_gehen_an_den_sprinter():
    # 30 min locker mit einem 20-s-Antritt weit über 1,5 x FTP.
    duration, ftp = 1800, 200.0
    times = [T0 + timedelta(seconds=i) for i in range(duration + 1)]
    watts = [100.0] * len(times)
    for i in range(900, 920):
        watts[i] = 600.0
    shares = skill_shares(_points([30.0] * len(times)), watts, times, ftp_w=ftp, total_mass_kg=80.0)
    assert shares[SkillTree.SPRINTER] > 0.0
    assert shares[SkillTree.CLIMBER] == 0.0
    assert sum(shares.values()) == pytest.approx(1.0)


def test_dauerarbeit_ueber_der_schwelle_ist_kein_sprint():
    # 60 s am Stück über 1,5×FTP: physiologisch kein Antritt (anaerobe
    # Kurzleistung endet bei ~30 s), praktisch meist ein Rückenwind-Artefakt
    # der windblinden Physik (§8). Der ganze Lauf zählt nicht als Sprint.
    duration, ftp = 1800, 200.0
    times = [T0 + timedelta(seconds=i) for i in range(duration + 1)]
    watts = [100.0] * len(times)
    for i in range(900, 960):
        watts[i] = 400.0
    shares = skill_shares(_points([30.0] * len(times)), watts, times, ftp_w=ftp, total_mass_kg=80.0)
    assert shares[SkillTree.SPRINTER] == 0.0
    assert shares[SkillTree.ROULEUR] == pytest.approx(1.0)


def test_echter_antritt_zaehlt_scheinlauf_daneben_nicht():
    # Gemischte Fahrt: ein 15-s-Sprint (echt) und ein 60-s-Dauerlauf über der
    # Schwelle (Artefakt/Dauerarbeit) — nur der Sprint speist den Sprinter.
    duration, ftp = 1800, 200.0
    times = [T0 + timedelta(seconds=i) for i in range(duration + 1)]
    watts = [100.0] * len(times)
    for i in range(300, 315):  # echter Antritt
        watts[i] = 600.0
    for i in range(900, 960):  # Scheinlauf
        watts[i] = 400.0
    shares = skill_shares(_points([30.0] * len(times)), watts, times, ftp_w=ftp, total_mass_kg=80.0)

    nur_sprint = [100.0] * len(times)
    for i in range(300, 315):
        nur_sprint[i] = 600.0
    referenz = skill_shares(
        _points([30.0] * len(times)), nur_sprint, times, ftp_w=ftp, total_mass_kg=80.0
    )
    # Gleiche SPRINT-Arbeit wie ohne den Scheinlauf — nur der Nenner (Gesamt-
    # arbeit) ist größer, der Anteil also kleiner, nie größer.
    assert 0.0 < shares[SkillTree.SPRINTER] < referenz[SkillTree.SPRINTER]
    assert sum(shares.values()) == pytest.approx(1.0)


def test_fahrt_ohne_arbeit_liefert_null_anteile():
    watts, times = _steady(60, 0.0)
    shares = skill_shares(_points([30.0] * len(times)), watts, times, ftp_w=200.0, total_mass_kg=80.0)
    assert all(v == 0.0 for v in shares.values())


def test_ungueltige_eingaben():
    watts, times = _steady(60, 100.0)
    with pytest.raises(ValueError):
        skill_shares(_points([30.0] * len(times)), watts, times, ftp_w=0.0, total_mass_kg=80.0)
    with pytest.raises(ValueError):
        skill_shares(_points([30.0] * len(times)), watts, times, ftp_w=200.0, total_mass_kg=0.0)


# --- Skillpunkte -------------------------------------------------------------------


def test_skillpunkte_verteilen_den_effort_score():
    shares = {SkillTree.CLIMBER: 0.3, SkillTree.SPRINTER: 0.1, SkillTree.ROULEUR: 0.6}
    points = skill_points(80.0, shares)
    assert points[SkillTree.CLIMBER] == pytest.approx(24.0)
    assert points[SkillTree.SPRINTER] == pytest.approx(8.0)
    assert points[SkillTree.ROULEUR] == pytest.approx(48.0)
    assert sum(points.values()) == pytest.approx(80.0)


# --- Fokus-Vorschlag (§12) -----------------------------------------------------


def test_vorschlag_ist_der_staerkste_tree():
    # Nils' echte Runden: flach, gleichmaessig -> Rouleur dominiert deutlich.
    punkte = {SkillTree.CLIMBER: 12.0, SkillTree.SPRINTER: 8.0, SkillTree.ROULEUR: 44.0}
    assert suggested_focus(punkte) is SkillTree.ROULEUR


def test_vorschlag_ist_nicht_die_schwaeche():
    # Welche Schwaeche man abstellen will, ist ein Wunsch — den misst niemand.
    # Der Vorschlag beobachtet die Neigung, er erzieht nicht.
    punkte = {SkillTree.CLIMBER: 50.0, SkillTree.SPRINTER: 1.0, SkillTree.ROULEUR: 3.0}
    assert suggested_focus(punkte) is SkillTree.CLIMBER


def test_ohne_fahrten_kein_vorschlag():
    # Frischer Account: nichts beobachtet -> nichts vorschlagen (kein Raten).
    punkte = {SkillTree.CLIMBER: 0.0, SkillTree.SPRINTER: 0.0, SkillTree.ROULEUR: 0.0}
    assert suggested_focus(punkte) is None
    assert suggested_focus({}) is None


def test_gleichstand_bleibt_deterministisch():
    # Sonst spraenge der Vorschlag bei jedem Aufruf — der Nutzer haelt das fuer
    # einen Fehler, nicht fuer eine Beobachtung.
    punkte = {SkillTree.CLIMBER: 10.0, SkillTree.SPRINTER: 10.0, SkillTree.ROULEUR: 10.0}
    assert suggested_focus(punkte) is SkillTree.CLIMBER
    assert suggested_focus(punkte) is SkillTree.CLIMBER


def test_fehlende_trees_stuerzen_nicht_ab():
    assert suggested_focus({SkillTree.SPRINTER: 5.0}) is SkillTree.SPRINTER
