"""Tests für den TCX-Parser (Garmin Training Center XML, z. B. iGPSPORT-Export).

TCX ist — anders als FIT — Text-XML: Positionen stehen bereits in **Dezimalgrad**
(keine Semicircles), Geschwindigkeit/Power liegen wie bei GPX in den Trackpoint-
Extensions (Garmin ActivityExtension/TPX: ``Speed`` [m/s], ``Watts``). Herzfrequenz
steht im Kern (``HeartRateBpm/Value``), Cadence wird bewusst ignoriert (kein Feld
im Modell). Die Test-TCX wird — wie die GPX-Bytes in ``test_api`` — im Code erzeugt.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from saddlequest.core.parsers import parse_ride, parse_tcx

_TCX_HEAD = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<TrainingCenterDatabase '
    'xmlns="http://www.garmin.com/xmlschemas/TrainingCenterDatabase/v2" '
    'xmlns:ns3="http://www.garmin.com/xmlschemas/ActivityExtension/v2">'
    '<Activities><Activity Sport="Biking"><Id>2026-07-11T11:40:36Z</Id><Lap><Track>'
)
_TCX_TAIL = "</Track></Lap></Activity></Activities></TrainingCenterDatabase>"


def build_tcx(n: int = 5, *, start: datetime | None = None,
              lat0: float = 48.0, lon0: float = 8.0,
              with_hr: bool = False, with_power: bool = False,
              with_speed: bool = True) -> str:
    """iGPSPORT-artige TCX mit ``n`` Trackpoints und neutralen Koordinaten."""
    start = start or datetime(2026, 7, 11, 11, 40, 36, tzinfo=timezone.utc)
    parts = [_TCX_HEAD]
    for i in range(n):
        t = (start + timedelta(seconds=i)).strftime("%Y-%m-%dT%H:%M:%SZ")
        tp = [f"<Trackpoint><Time>{t}</Time>"
              f"<Position><LatitudeDegrees>{lat0 + i * 0.0004}</LatitudeDegrees>"
              f"<LongitudeDegrees>{lon0 + i * 0.0002}</LongitudeDegrees></Position>"
              f"<AltitudeMeters>{44.8 + i * 0.5}</AltitudeMeters>"
              f"<DistanceMeters>{i * 8.0}</DistanceMeters>"]
        if with_hr:
            tp.append("<HeartRateBpm><Value>138</Value></HeartRateBpm>")
        tp.append("<Cadence>82</Cadence>")  # muss ignoriert werden (kein Modell-Feld)
        ext = []
        if with_speed:
            ext.append("<ns3:Speed>3.305</ns3:Speed>")
        if with_power:
            ext.append("<ns3:Watts>210</ns3:Watts>")
        if ext:
            tp.append("<Extensions><ns3:TPX>" + "".join(ext) + "</ns3:TPX></Extensions>")
        tp.append("</Trackpoint>")
        parts.append("".join(tp))
    parts.append(_TCX_TAIL)
    return "".join(parts)


@pytest.fixture()
def tcx_path(tmp_path):
    path = tmp_path / "ride.tcx"
    path.write_text(build_tcx(5), encoding="utf-8")
    return path


def test_dispatch_und_alle_punkte(tcx_path):
    ride = parse_ride(tcx_path)
    assert ride.source_format == "tcx"
    assert len(ride.points) == 5


def test_positionen_in_grad_nicht_semicircles(tcx_path):
    # TCX liefert Dezimalgrad direkt — keine Semicircle-Umrechnung anwenden.
    ride = parse_ride(tcx_path)
    p0 = ride.points[0]
    assert p0.latitude_deg == pytest.approx(48.0, abs=1e-9)
    assert p0.longitude_deg == pytest.approx(8.0, abs=1e-9)


def test_hoehe_und_geschwindigkeit(tcx_path):
    ride = parse_ride(tcx_path)
    p0 = ride.points[0]
    assert p0.elevation_m == pytest.approx(44.8)
    assert p0.speed_mps == pytest.approx(3.305)  # aus ns3:TPX/Speed


def test_hf_und_power_wenn_vorhanden(tmp_path):
    path = tmp_path / "pm.tcx"
    path.write_text(build_tcx(4, with_hr=True, with_power=True), encoding="utf-8")
    ride = parse_tcx(path)
    assert [p.heart_rate_bpm for p in ride.points] == [138, 138, 138, 138]
    assert all(p.power_w == pytest.approx(210.0) for p in ride.points)
    assert ride.has_heart_rate
    assert ride.has_power


def test_ohne_sensoren_bleibt_none(tcx_path):
    # Fahrt ohne HF-Gurt/Powermeter: die Felder fehlen -> None, kein Raten.
    ride = parse_ride(tcx_path)
    assert all(p.heart_rate_bpm is None for p in ride.points)
    assert all(p.power_w is None for p in ride.points)
    assert not ride.has_heart_rate
    assert not ride.has_power


def test_trackpoint_ohne_position_uebersprungen(tmp_path):
    xml = (_TCX_HEAD
           + "<Trackpoint><Time>2026-07-11T11:40:36Z</Time>"
             "<Position><LatitudeDegrees>48.0</LatitudeDegrees>"
             "<LongitudeDegrees>8.0</LongitudeDegrees></Position></Trackpoint>"
           # zweiter Punkt ohne Position (z. B. vor GPS-Fix) -> muss entfallen
           + "<Trackpoint><Time>2026-07-11T11:40:37Z</Time>"
             "<AltitudeMeters>45.0</AltitudeMeters></Trackpoint>"
           + _TCX_TAIL)
    path = tmp_path / "gap.tcx"
    path.write_text(xml, encoding="utf-8")
    ride = parse_tcx(path)
    assert len(ride.points) == 1


def test_zeiten_utc_und_chronologisch(tcx_path):
    ride = parse_ride(tcx_path)
    for p in ride.points:
        assert p.time.tzinfo is not None
        assert p.time.utcoffset().total_seconds() == 0
    times = [p.time for p in ride.points]
    assert times == sorted(times)
    assert ride.start_time == datetime(2026, 7, 11, 11, 40, 36, tzinfo=timezone.utc)
    assert ride.duration == timedelta(seconds=4)


def test_leere_tcx_wirft(tmp_path):
    path = tmp_path / "leer.tcx"
    path.write_text(_TCX_HEAD + _TCX_TAIL, encoding="utf-8")
    with pytest.raises(ValueError, match="keine verwertbaren Trackpunkte"):
        parse_tcx(path)


def test_sportart_aus_activity_attribut(tcx_path):
    # TCX ist das einzige XML-Format mit genormtem Sport-Feld: ein Attribut
    # am Activity-Element, nicht ein Kind-Element wie bei GPX.
    assert parse_ride(tcx_path).sport == "Biking"


def test_tcx_ohne_sport_attribut(tmp_path):
    xml = build_tcx(3).replace(' Sport="Biking"', "")
    path = tmp_path / "ohne_sport.tcx"
    path.write_text(xml, encoding="utf-8")
    assert parse_tcx(path).sport is None
