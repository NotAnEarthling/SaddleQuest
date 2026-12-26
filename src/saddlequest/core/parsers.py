"""Parser: FIT-/GPX-/TCX-Datei -> Ride (interne Datenstruktur).

Reines Einlesen ohne Interpretation: Geschwindigkeit/Herzfrequenz/Power/Sportart
werden nur übernommen, wenn die Datei sie enthält. Ableitungen (Geschwindigkeit
aus Positionsdeltas, Steigung, Watt) passieren bewusst NICHT hier, sondern im
Physik-Modul; ob die gelesene Sportart eine Radfahrt ist, entscheidet
core/activity.py — eine Verantwortung pro Modul.

XML-SICHERHEIT: GPX und TCX sind nutzergelieferte XML-Dokumente; jedes läuft
durch defusedxml, bevor es verarbeitet wird. Zwei Gründe, nachgemessen statt
vermutet (Python 3.14, gpxpy 1.6.2):

1. XML-BOMBEN SIND HEUTE SCHARF. Standardbibliothek und gpxpy expandieren
   interne Entities: `<!ENTITY lol2 "&lol;&lol;…">` über neun Ebenen macht aus
   1 KB rund 300 MB. Auf dem Pi mit 1 GB RAM reißt das Backend und nginx
   zusammen mit — ein Einzeiler als kompletter Ausfall.
2. XXE HÄNGT AN EINEM ZUFALL. `<!ENTITY x SYSTEM "file:///…">` läuft mit der
   Standardbibliothek ins Leere (sie löst externe Entities nicht auf), aber
   gpxpy nimmt lxml, SOBALD es installiert ist, und fällt nur ersatzweise auf
   die Standardbibliothek zurück (gpxpy/parser.py: try lxml / except ImportError).
   Unsere Sicherheit hinge damit daran, dass kein Paket je lxml mitzieht — und
   ein XXE läse bei SQLite die komplette Nutzerdatenbank aus, was die Zusage
   „Dritte dürfen nie Zugriff auf Fahrtdaten haben" unmittelbar bräche.
   defusedxml macht die Frage gegenstandslos.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from xml.etree.ElementTree import ParseError  # nur die Ausnahme, nicht der Parser

import defusedxml.ElementTree as DefusedET
import fitdecode
import gpxpy
from defusedxml.common import DefusedXmlException
from gpxpy.gpx import GPXException

from .indoor import RawSample, indoor_points, is_indoor_declared
from .models import Ride, TrackPoint

# FIT speichert Koordinaten als "semicircles" (int32); Umrechnung in Grad.
_SEMICIRCLES_TO_DEG = 180.0 / 2**31


def parse_ride(path: str | Path, *, force_indoor: bool = False) -> Ride:
    """Liest eine FIT-, GPX- oder TCX-Datei anhand der Dateiendung ein.

    `force_indoor`: Der Nutzer sagt beim Hochladen „Heimtrainer" — dann wird
    die Fahrt auch ohne Deklaration in der Datei ohne Weltposition gelesen
    (core/indoor.py, Stufe 3).
    """
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".gpx":
        return parse_gpx(path, force_indoor=force_indoor)
    if suffix == ".fit":
        return parse_fit(path, force_indoor=force_indoor)
    if suffix == ".tcx":
        return parse_tcx(path, force_indoor=force_indoor)
    raise ValueError(
        f"Nicht unterstütztes Dateiformat: {suffix!r} (erwartet .gpx, .fit oder .tcx)"
    )


def _build_ride(
    samples: list[RawSample],
    *,
    source_format: str,
    path: str | Path,
    name: str | None,
    sport: str | None,
    indoor: bool,
    what: str = "Trackpunkte",
) -> Ride:
    """Messpunkte → Ride, draußen wie drinnen (core/indoor.py).

    Draußen zählen nur Punkte MIT Position (ohne sind sie fürs Scoring wertlos
    — kurze GPS-Aussetzer). Hat die Datei gar keine Position, aber Messwerte,
    ist es eine Rolle ohne GPS (Stufe 2) — früher eine Ablehnung.
    """
    with_position = [s for s in samples if s.has_position]
    if not indoor and not with_position and any(s.has_measurement for s in samples):
        indoor = True
    if indoor:
        usable = [s for s in samples if s.has_measurement or s.has_position]
        if len(usable) < 2:
            raise ValueError(
                f"{source_format.upper()}-Datei enthält keine verwertbaren Messpunkte: {path}"
            )
        points, distance = indoor_points(usable)
        return Ride(
            points=points,
            name=name,
            source_format=source_format,
            sport=sport,
            indoor=True,
            indoor_distance_m=distance,
        )
    if not with_position:
        raise ValueError(
            f"{source_format.upper()}-Datei enthält keine verwertbaren {what}: {path}"
        )
    points = sorted(
        (
            TrackPoint(
                time=s.time,
                latitude_deg=s.lat,  # type: ignore[arg-type]
                longitude_deg=s.lon,  # type: ignore[arg-type]
                elevation_m=s.elevation_m,
                speed_mps=s.speed_mps,
                heart_rate_bpm=s.heart_rate_bpm,
                power_w=s.power_w,
            )
            for s in with_position
        ),
        key=lambda tp: tp.time,
    )
    return Ride(points=tuple(points), name=name, source_format=source_format, sport=sport)


def parse_gpx(path: str | Path, *, force_indoor: bool = False) -> Ride:
    """Liest eine GPX-Datei ein (alle Tracks/Segmente zu einer Fahrt zusammengefasst)."""
    xml = Path(path).read_text(encoding="utf-8")
    _reject_unsafe_xml(xml)
    try:
        gpx = gpxpy.parse(xml)
    except GPXException as exc:
        # Wohlgeformtes XML, aber kein brauchbares GPX (z. B. unlesbare Zeit):
        # ebenfalls ein Datei-, kein Serverfehler -> 422.
        raise ValueError(f"Die Datei ist kein gültiges GPX: {exc}") from exc

    samples: list[RawSample] = []
    name: str | None = None
    sport: str | None = None
    for track in gpx.tracks:
        if name is None and track.name:
            name = track.name
        # `track.type` ist <trk><type> — die Sportart (Komoot: "racebike",
        # "mtb_easy"). NICHT zu verwechseln mit <link><type>, das den
        # MIME-Typ "text/html" trägt und in vielen Dateien als erster
        # <type>-Treffer auftaucht: Wer den Baum naiv nach "type" durchsucht,
        # liest den falschen. gpxpy bindet ihn an das separate Attribut
        # `track.link_type` und macht die Falle damit gegenstandslos.
        if sport is None and track.type:
            sport = track.type
        for segment in track.segments:
            for p in segment.points:
                if p.time is None or p.latitude is None or p.longitude is None:
                    continue  # ohne Zeit/Position ist der Punkt fürs Scoring wertlos
                hr, power = _gpx_extension_values(p)
                samples.append(
                    RawSample(
                        time=_as_utc(p.time),
                        lat=p.latitude,
                        lon=p.longitude,
                        elevation_m=p.elevation,
                        speed_mps=None,  # GPX-Kern kennt keine Geschwindigkeit
                        heart_rate_bpm=hr,
                        power_w=power,
                    )
                )

    # GPX hat immer Positionen; indoor nur per Deklaration (Stravas
    # "VirtualRide") oder Nutzer-Schalter — dann sind die Koordinaten virtuell.
    return _build_ride(
        samples,
        source_format="gpx",
        path=path,
        name=name,
        sport=sport,
        indoor=force_indoor or is_indoor_declared(sport),
    )


def parse_fit(path: str | Path, *, force_indoor: bool = False) -> Ride:
    """Liest eine FIT-Datei ein (record-Messages + Sportart).

    Records OHNE Position werden mitgelesen (Zeit, Distanz, Watt, Puls): Sie
    sind die ganze Fahrt, wenn die Datei von der Rolle kommt (core/indoor.py).
    Draußen fallen sie in _build_ride weg wie bisher.
    """
    samples: list[RawSample] = []
    sport: str | None = None
    sub_sport: str | None = None
    manufacturer: str | None = None
    with fitdecode.FitReader(str(path)) as reader:
        for frame in reader:
            if not isinstance(frame, fitdecode.FitDataMessage):
                continue
            if manufacturer is None and frame.name == "file_id":
                value = _fit_value(frame, "manufacturer")
                if value is not None:
                    manufacturer = str(value)
            if sub_sport is None and frame.name in ("sport", "session"):
                value = _fit_value(frame, "sub_sport")
                if value is not None:
                    sub_sport = str(value)
            if sport is None and frame.name in ("sport", "session"):
                # FIT hat als einziges Format ein genormtes Sport-Feld (Enum,
                # z. B. "cycling"/"running"). Die sport-Message steht am Anfang
                # der Datei, die session-Message am Ende — die erste gewinnt.
                # Unbekannte Enum-Werte gibt fitdecode als Zahl zurück; str()
                # macht daraus einen Rohwert, den activity.py als „unbekannt"
                # behandelt und damit durchlässt.
                value = _fit_value(frame, "sport")
                if value is not None:
                    sport = str(value)
            if frame.name != "record":
                continue
            time = _fit_value(frame, "timestamp")
            if time is None:
                continue
            lat_sc = _fit_value(frame, "position_lat")
            lon_sc = _fit_value(frame, "position_long")
            has_pos = lat_sc is not None and lon_sc is not None
            elevation = _fit_value(frame, "enhanced_altitude", "altitude")
            speed = _fit_value(frame, "enhanced_speed", "speed")
            hr = _fit_value(frame, "heart_rate")
            power = _fit_value(frame, "power")
            distance = _fit_value(frame, "distance")
            samples.append(
                RawSample(
                    time=_as_utc(time),
                    lat=lat_sc * _SEMICIRCLES_TO_DEG if has_pos else None,
                    lon=lon_sc * _SEMICIRCLES_TO_DEG if has_pos else None,
                    elevation_m=float(elevation) if elevation is not None else None,
                    speed_mps=float(speed) if speed is not None else None,
                    heart_rate_bpm=int(hr) if hr is not None else None,
                    power_w=float(power) if power is not None else None,
                    distance_m=float(distance) if distance is not None else None,
                )
            )

    return _build_ride(
        samples,
        source_format="fit",
        path=path,
        name=None,
        sport=sport,
        indoor=force_indoor or is_indoor_declared(sport, sub_sport, manufacturer),
        what="record-Messages",
    )


def parse_tcx(path: str | Path, *, force_indoor: bool = False) -> Ride:
    """Liest eine TCX-Datei ein (Garmin Training Center XML, z. B. iGPSPORT-Export).

    Positionen stehen bereits in Grad (keine Semicircles). Geschwindigkeit/Power
    liegen — wie bei GPX — in den Trackpoint-Extensions (Garmin TPX: Speed, Watts).
    Die Sportart steht als Attribut am Activity-Element (`Sport="Biking"`).
    Namespace-tolerant über den lokalen Tag-Namen, unabhängig vom Präfix.
    """
    root = _safe_xml_root(Path(path).read_text(encoding="utf-8"))
    samples: list[RawSample] = []
    sport: str | None = None
    for elem in root.iter():
        tag = _local_tag(elem.tag)
        if tag == "Activity":
            # Das Sport-Attribut ist genormt (Biking/Running/Other), anders als
            # bei GPX. Erste Activity gewinnt — mehrere kämen nur in einer
            # zusammengefassten History-Datei vor.
            if sport is None:
                sport = elem.get("Sport")
        elif tag == "Trackpoint":
            sample = _tcx_trackpoint(elem)
            if sample is not None:
                samples.append(sample)

    return _build_ride(
        samples,
        source_format="tcx",
        path=path,
        name=None,
        sport=sport,
        indoor=force_indoor or is_indoor_declared(sport),
    )


def _safe_xml_root(xml: str):
    """Parst nutzergeliefertes XML mit defusedxml und liefert die Wurzel.

    Warum ein eigener Vorlauf statt eines ausgetauschten Parsers in gpxpy:
    gpxpy bindet sein XML-Modul beim Import fest (`gpxpy.parser.mod_etree` —
    hier die Standardbibliothek, da lxml nicht installiert ist) und ruft
    `mod_etree.XML(...)` direkt auf. Diesen Modulverweis zur Laufzeit zu
    überschreiben wäre globaler Zustand: Synchrone FastAPI-Endpunkte laufen
    unter uvicorn in einem Threadpool, das wäre also ein Rennen — und es hinge
    an gpxpy-Interna, die zwischen Versionen wandern.

    `parse_gpx` parst deshalb einmal hier und verwirft das Ergebnis: Kommt das
    Dokument durch, ist bewiesen, dass es weder DTD noch Entities enthält, und
    gpxpy darf denselben Text gefahrlos verarbeiten. Der Preis ist ein zweiter
    Durchlauf; der erste Baum wird sofort frei, der Speicher-Peak bleibt also
    bei einem Baum. Gegen die Minuten des OSM-Abgleichs fällt das nicht ins
    Gewicht, und das Größenlimit der API deckelt den Aufwand nach oben.
    `parse_tcx` nutzt den Baum direkt und parst nur einmal.
    """
    try:
        return DefusedET.fromstring(xml)
    except DefusedXmlException as exc:
        # DTD, Entity-Definitionen oder externe Referenzen: XML-Bombe oder XXE.
        raise ValueError(
            "Die Datei enthält XML-Konstrukte, die Saddlequest nicht annimmt "
            f"(DTD, Entities oder externe Referenzen): {exc}"
        ) from exc
    except ParseError as exc:
        # Kaputtes XML ist die Schuld der Datei, nicht des Servers — als
        # ValueError wird daraus ein 422 statt eines 500.
        raise ValueError(f"Die Datei ist kein gültiges XML: {exc}") from exc


def _reject_unsafe_xml(xml: str) -> None:
    """Sicherheits-Gate ohne Rückgabe (siehe `_safe_xml_root`)."""
    _safe_xml_root(xml)


def _tcx_trackpoint(elem) -> RawSample | None:
    """Ein <Trackpoint> -> RawSample; None ohne Zeit. Position optional (Rolle)."""
    time = lat = lon = None
    elevation = speed = power = distance = None
    hr: int | None = None
    for child in elem:
        tag = _local_tag(child.tag)
        if tag == "Time" and child.text:
            time = _parse_tcx_time(child.text)
        elif tag == "Position":
            for pos in child:
                ptag = _local_tag(pos.tag)
                if ptag == "LatitudeDegrees":
                    lat = _float_or_none(pos.text)
                elif ptag == "LongitudeDegrees":
                    lon = _float_or_none(pos.text)
        elif tag == "AltitudeMeters":
            elevation = _float_or_none(child.text)
        elif tag == "DistanceMeters":
            distance = _float_or_none(child.text)
        elif tag == "HeartRateBpm":
            for value in child:
                if _local_tag(value.tag) == "Value" and value.text:
                    hr = int(float(value.text))
        elif tag == "Extensions":
            # Garmin ActivityExtension (TPX): Speed [m/s] und Watts.
            for ext in child.iter():
                etag = _local_tag(ext.tag)
                if ext.text is None:
                    continue
                if speed is None and etag == "Speed":
                    speed = _float_or_none(ext.text)
                elif power is None and etag == "Watts":
                    power = _float_or_none(ext.text)

    if time is None:
        return None
    has_pos = lat is not None and lon is not None
    return RawSample(
        time=_as_utc(time),
        lat=lat if has_pos else None,
        lon=lon if has_pos else None,
        elevation_m=elevation,
        speed_mps=speed,
        heart_rate_bpm=hr,
        power_w=power,
        distance_m=distance,
    )


def _local_tag(tag: str) -> str:
    """Lokaler Tag-Name ohne Namespace ('{ns}Trackpoint' -> 'Trackpoint')."""
    return tag.rsplit("}", 1)[-1]


def _parse_tcx_time(text: str) -> datetime:
    """ISO-8601-Zeit; abschließendes 'Z' wird für fromisoformat normalisiert."""
    text = text.strip()
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    return datetime.fromisoformat(text)


def _float_or_none(text: str | None) -> float | None:
    if text is None or not text.strip():
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _as_utc(dt):
    """Normalisiert auf zeitzonen-bewusstes UTC (naive Zeiten gelten als UTC)."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _fit_value(frame: "fitdecode.FitDataMessage", *field_names: str):
    """Erster vorhandener, nicht-None-Wert aus einer Liste von Feldnamen."""
    for name in field_names:
        if frame.has_field(name):
            value = frame.get_value(name, fallback=None)
            if value is not None:
                return value
    return None


def _gpx_extension_values(point) -> tuple[int | None, float | None]:
    """Zieht Herzfrequenz/Power aus GPX-Extensions (z. B. Garmin gpxtpx:hr).

    Namespace-tolerant: es zählt der lokale Tag-Name (hr, power, watts),
    egal aus welchem Schema er stammt.
    """
    hr: int | None = None
    power: float | None = None
    for ext in point.extensions or []:
        for elem in ext.iter():
            local_tag = elem.tag.rsplit("}", 1)[-1].lower()
            if elem.text is None:
                continue
            if hr is None and local_tag == "hr":
                hr = int(float(elem.text))
            elif power is None and local_tag in ("power", "watts"):
                power = float(elem.text)
    return hr, power
