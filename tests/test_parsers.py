"""Tests für den FIT-/GPX-Parser (Schritt 1 des Domänen-Kerns)."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from saddlequest.core.parsers import parse_gpx, parse_ride

SAMPLE_GPX = Path(__file__).parent / "data" / "sample.gpx"


@pytest.fixture()
def ride():
    return parse_gpx(SAMPLE_GPX)


def test_alle_punkte_eingelesen(ride):
    assert len(ride.points) == 5
    assert ride.name == "Testfahrt Grunewald"
    assert ride.source_format == "gpx"


def test_erster_punkt_vollstaendig(ride):
    p = ride.points[0]
    assert p.time == datetime(2026, 7, 1, 10, 0, 0, tzinfo=timezone.utc)
    assert p.latitude_deg == pytest.approx(52.52)
    assert p.longitude_deg == pytest.approx(13.405)
    assert p.elevation_m == pytest.approx(34.0)


def test_zeiten_utc_und_chronologisch(ride):
    for p in ride.points:
        assert p.time.tzinfo is not None
        assert p.time.utcoffset().total_seconds() == 0
    times = [p.time for p in ride.points]
    assert times == sorted(times)
    assert ride.duration == timedelta(seconds=40)


def test_herzfrequenz_nur_wo_vorhanden(ride):
    # Die ersten drei Punkte tragen eine gpxtpx:hr-Extension, die letzten zwei nicht.
    assert [p.heart_rate_bpm for p in ride.points] == [120, 128, 134, None, None]
    assert ride.has_heart_rate


def test_power_fehlt_in_beispieldatei(ride):
    assert all(p.power_w is None for p in ride.points)
    assert not ride.has_power


def test_gpx_kennt_keine_geschwindigkeit(ride):
    # Geschwindigkeit wird erst im Physik-Modul aus Positionsdeltas abgeleitet.
    assert all(p.speed_mps is None for p in ride.points)


def test_parse_ride_dispatch_gpx():
    ride = parse_ride(SAMPLE_GPX)
    assert ride.source_format == "gpx"


def test_parse_ride_unbekanntes_format(tmp_path):
    bogus = tmp_path / "fahrt.kml"  # .gpx/.fit/.tcx sind unterstützt, .kml nicht
    bogus.write_text("<xml/>")
    with pytest.raises(ValueError, match="Nicht unterstütztes Dateiformat"):
        parse_ride(bogus)


# --- Sportart (PROJECT.md §3: Nicht-Rad aussortieren) --------------------------


def _gpx_mit_typ(trk_type: str | None, *, mit_link: bool = True) -> str:
    """GPX 1.1, wie Komoot sie exportiert.

    Die Reihenfolge ist die des GPX-1.1-Schemas: <link> steht VOR <type>.
    Genau daraus entsteht die Falle — der erste <type>-Treffer im Dokument ist
    der MIME-Typ des Links, nicht die Sportart.
    """
    link = (
        '<link href="https://www.komoot.de"><text>komoot</text>'
        "<type>text/html</type></link>"
        if mit_link
        else ""
    )
    typ = f"<type>{trk_type}</type>" if trk_type is not None else ""
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<gpx version="1.1" creator="komoot" '
        'xmlns="http://www.topografix.com/GPX/1/1">'
        f"<metadata>{link}</metadata>"
        f"<trk><name>Fahrradtour</name>{link}{typ}<trkseg>"
        '<trkpt lat="48.0" lon="8.0"><ele>100.0</ele>'
        "<time>2026-07-01T10:00:00Z</time></trkpt>"
        '<trkpt lat="48.0004" lon="8.0"><ele>101.0</ele>'
        "<time>2026-07-01T10:00:10Z</time></trkpt>"
        "</trkseg></trk></gpx>"
    )


@pytest.mark.parametrize("trk_type", ["racebike", "mtb_easy"])
def test_sportart_aus_trk_type(tmp_path, trk_type):
    path = tmp_path / "tour.gpx"
    path.write_text(_gpx_mit_typ(trk_type), encoding="utf-8")
    assert parse_gpx(path).sport == trk_type


def test_link_mime_typ_wird_nicht_als_sportart_gelesen(tmp_path):
    # Die Falle: <link><type>text/html</type> steht im Dokument VOR
    # <trk><type>. gpxpy bindet ihn an `track.link_type`, wir lesen
    # `track.type` — ein naives Suchen nach "type" läse hier "text/html".
    path = tmp_path / "tour.gpx"
    path.write_text(_gpx_mit_typ("racebike", mit_link=True), encoding="utf-8")
    assert parse_gpx(path).sport == "racebike"


def test_gpx_ohne_typ_hat_keine_sportart(tmp_path):
    path = tmp_path / "tour.gpx"
    path.write_text(_gpx_mit_typ(None), encoding="utf-8")
    assert parse_gpx(path).sport is None


def test_beispieldatei_ohne_sportart(ride):
    # sample.gpx trägt kein <type> — muss None sein, nicht "" oder "text/html".
    assert ride.sport is None
