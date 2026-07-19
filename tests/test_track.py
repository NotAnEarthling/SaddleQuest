"""Tests der Track-Verdichtung (core/track.py) — Karte + Kurven, §3.

Rein funktional, ohne Web/DB: Trackpunkte rein, verdichtete Samples raus.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from saddlequest.core.constants import MAX_TRACK_POINTS
from saddlequest.core.models import TrackPoint
from saddlequest.core.track import TrackSample, compress_track

T0 = datetime(2026, 7, 1, 10, 0, 0, tzinfo=timezone.utc)


def _points(
    n: int,
    *,
    step_s: int = 1,
    ele: bool = True,
    hr: bool = False,
) -> list[TrackPoint]:
    """n Punkte, ~5,6 m/s nach Norden (wie die GPX-Helfer in test_api)."""
    pts = []
    for i in range(n):
        pts.append(
            TrackPoint(
                time=T0 + timedelta(seconds=i * step_s),
                latitude_deg=52.0 + i * 0.00005,
                longitude_deg=13.0,
                elevation_m=(30.0 + i * 0.1) if ele else None,
                heart_rate_bpm=(120 + i) if hr else None,
            )
        )
    return pts


def test_leere_punkte_geben_leere_liste() -> None:
    assert compress_track([]) == []


def test_kurze_fahrt_behaelt_alle_punkte() -> None:
    samples = compress_track(_points(5, step_s=10))
    assert len(samples) == 5
    # t_s ist der Abstand zum Start, nicht die Uhrzeit.
    assert [s.t_s for s in samples] == [0, 10, 20, 30, 40]
    assert samples[0].lat == 52.0
    assert all(isinstance(s, TrackSample) for s in samples)


def test_hoehe_und_puls_werden_durchgereicht() -> None:
    samples = compress_track(_points(3, hr=True))
    assert samples[0].ele_m == 30.0
    assert samples[1].ele_m == 30.1
    assert [s.hr_bpm for s in samples] == [120, 121, 122]


def test_fehlende_hoehe_bleibt_none() -> None:
    samples = compress_track(_points(3, ele=False))
    assert all(s.ele_m is None for s in samples)
    # Puls war nie da -> None, nicht erfunden (§3).
    assert all(s.hr_bpm is None for s in samples)


def test_ohne_watt_kein_power() -> None:
    samples = compress_track(_points(4), watts=None)
    assert all(s.power_w is None for s in samples)


def test_mit_watt_wird_power_gerundet_gesetzt() -> None:
    pts = _points(4)
    watts = [0.0, 210.4, 209.6, 0.0]
    samples = compress_track(pts, watts)
    assert [s.power_w for s in samples] == [0, 210, 210, 0]


def test_watt_laenge_muss_passen() -> None:
    with pytest.raises(ValueError):
        compress_track(_points(4), watts=[1.0, 2.0])


def test_tempo_ist_immer_gesetzt() -> None:
    # speed_series_mps setzt den ersten Punkt auf 0, danach ~5,6 m/s.
    samples = compress_track(_points(3, step_s=1))
    assert samples[0].speed_mps == 0.0
    assert samples[1].speed_mps > 0.0


def test_lange_fahrt_wird_auf_max_gedeckelt() -> None:
    n = MAX_TRACK_POINTS * 5 + 3
    samples = compress_track(_points(n, step_s=1))
    assert len(samples) <= MAX_TRACK_POINTS
    # Erster und letzter Punkt bleiben erhalten — die Route reicht Anfang bis Ende.
    assert samples[0].t_s == 0
    assert samples[-1].t_s == (n - 1)


def test_deckel_ueber_parameter() -> None:
    samples = compress_track(_points(100, step_s=1), max_points=10)
    assert len(samples) <= 10
    assert samples[0].t_s == 0
    assert samples[-1].t_s == 99
    # t_s streng monoton steigend (keine doppelten Indizes durchgerutscht).
    ts = [s.t_s for s in samples]
    assert ts == sorted(set(ts))
