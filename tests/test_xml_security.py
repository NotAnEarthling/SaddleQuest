"""Härtung der XML-Parser gegen bösartige Uploads (GPX/TCX).

GPX und TCX sind nutzergelieferte XML-Dokumente. Zwei klassische Einfallstore,
deren Status hier nachgemessen wurde (Python 3.14, gpxpy 1.6.2) statt geraten:

- **XML-Bombe** („billion laughs"): SCHARF. Standardbibliothek und gpxpy
  expandieren interne Entities tatsächlich — drei Ebenen ergeben 300 Zeichen,
  jede weitere verzehnfacht. Auf dem Pi (1 GB RAM) ist das ein Ausfall des
  ganzen Stacks aus einer 1-KB-Datei.
- **XXE** (`<!ENTITY x SYSTEM "file:///…">`): mit der Standardbibliothek nicht
  ausnutzbar, sie löst externe Entities nicht auf. Der Test bleibt trotzdem
  wertvoll, denn gpxpy nimmt lxml, sobald es installiert ist, und fällt nur
  ersatzweise auf die Standardbibliothek zurück. Ohne defusedxml hinge die
  Sicherheit daran, dass nie ein Paket lxml mitzieht; dieser Test hält den
  Deckel drauf, egal welcher Parser darunter liegt.

Die Tests prüfen zusätzlich, dass die Ablehnung als ValueError kommt: Daraus
macht die API ein 422 („deine Datei taugt nicht") statt eines 500 („mein
Server ist kaputt") — eine kaputte oder bösartige Datei ist kein Serverfehler.
"""

from __future__ import annotations

import pytest

from saddlequest.core.parsers import parse_ride

_KOEDER = "GEHEIM-KEIN-ECHTES-PASSWORT"


@pytest.fixture()
def koeder_datei(tmp_path):
    """Steht für alles, was der Server lesen kann (bei SQLite: die Fahrten-DB)."""
    path = tmp_path / "geheim.txt"
    path.write_text(_KOEDER, encoding="utf-8")
    return path


def _gpx_mit_xxe(koeder) -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<!DOCTYPE gpx [<!ENTITY xxe SYSTEM "file://{koeder.as_posix()}">]>'
        '<gpx version="1.1" xmlns="http://www.topografix.com/GPX/1/1">'
        "<trk><name>&xxe;</name><trkseg>"
        '<trkpt lat="48.0" lon="8.0"><time>2026-07-01T10:00:00Z</time></trkpt>'
        "</trkseg></trk></gpx>"
    )


def _tcx_mit_xxe(koeder) -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<!DOCTYPE TrainingCenterDatabase "
        f'[<!ENTITY xxe SYSTEM "file://{koeder.as_posix()}">]>'
        "<TrainingCenterDatabase "
        'xmlns="http://www.garmin.com/xmlschemas/TrainingCenterDatabase/v2">'
        '<Activities><Activity Sport="&xxe;"><Lap><Track>'
        "<Trackpoint><Time>2026-07-01T10:00:00Z</Time><Position>"
        "<LatitudeDegrees>48.0</LatitudeDegrees>"
        "<LongitudeDegrees>8.0</LongitudeDegrees></Position></Trackpoint>"
        "</Track></Lap></Activity></Activities></TrainingCenterDatabase>"
    )


_BILLION_LAUGHS = (
    '<?xml version="1.0"?>'
    "<!DOCTYPE lolz ["
    '<!ENTITY lol "lol">'
    '<!ENTITY lol2 "&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;">'
    '<!ENTITY lol3 "&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;">'
    '<!ENTITY lol4 "&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;">'
    '<!ENTITY lol5 "&lol4;&lol4;&lol4;&lol4;&lol4;&lol4;&lol4;&lol4;&lol4;&lol4;">'
    "]>"
    '<gpx version="1.1" xmlns="http://www.topografix.com/GPX/1/1">'
    "<trk><name>&lol5;</name></trk></gpx>"
)


@pytest.mark.parametrize("suffix", [".gpx", ".tcx"])
def test_xxe_wird_abgelehnt(tmp_path, koeder_datei, suffix):
    bauer = _gpx_mit_xxe if suffix == ".gpx" else _tcx_mit_xxe
    path = tmp_path / f"angriff{suffix}"
    path.write_text(bauer(koeder_datei), encoding="utf-8")
    with pytest.raises(ValueError) as exc:
        parse_ride(path)
    # Die Ablehnung darf den Köder nicht selbst ausplaudern.
    assert _KOEDER not in str(exc.value)


@pytest.mark.parametrize("suffix", [".gpx", ".tcx"])
def test_xxe_inhalt_landet_nie_in_der_fahrt(tmp_path, koeder_datei, suffix):
    # Der eigentliche Schaden wäre nicht der Absturz, sondern die stille
    # Übernahme: Der Dateiinhalt darf unter keinen Umständen als Fahrtname
    # oder Sportart durchkommen.
    bauer = _gpx_mit_xxe if suffix == ".gpx" else _tcx_mit_xxe
    path = tmp_path / f"angriff{suffix}"
    path.write_text(bauer(koeder_datei), encoding="utf-8")
    try:
        ride = parse_ride(path)
    except ValueError:
        return  # abgelehnt: genau richtig
    assert _KOEDER not in (ride.name or "")
    assert _KOEDER not in (ride.sport or "")


def test_xml_bombe_wird_abgelehnt(tmp_path):
    path = tmp_path / "bombe.gpx"
    path.write_text(_BILLION_LAUGHS, encoding="utf-8")
    with pytest.raises(ValueError):
        parse_ride(path)


@pytest.mark.parametrize("suffix", [".gpx", ".tcx"])
def test_kaputtes_xml_ist_dateifehler_kein_serverfehler(tmp_path, suffix):
    # ValueError -> 422. Vor der Härtung schlug hier gpxpys
    # GPXXMLSyntaxException bzw. ElementTrees ParseError als 500 durch.
    path = tmp_path / f"kaputt{suffix}"
    path.write_text(
        '<?xml version="1.0"?><gpx><trk><name>abgeschnitten', encoding="utf-8"
    )
    with pytest.raises(ValueError):
        parse_ride(path)


def test_harmlose_datei_parst_weiterhin(tmp_path):
    # Gegenprobe: Die Schleuse darf gutartige Dateien nicht mitreißen.
    path = tmp_path / "brav.gpx"
    path.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<gpx version="1.1" xmlns="http://www.topografix.com/GPX/1/1">'
        "<trk><name>Brave Runde</name><type>racebike</type><trkseg>"
        '<trkpt lat="48.0" lon="8.0"><time>2026-07-01T10:00:00Z</time></trkpt>'
        '<trkpt lat="48.0004" lon="8.0"><time>2026-07-01T10:00:10Z</time></trkpt>'
        "</trkseg></trk></gpx>",
        encoding="utf-8",
    )
    ride = parse_ride(path)
    assert ride.name == "Brave Runde"
    assert ride.sport == "racebike"
    assert len(ride.points) == 2
