"""Parser: FIT-/GPX-Datei -> Ride (interne Datenstruktur).

Reines Einlesen ohne Interpretation: Geschwindigkeit/Herzfrequenz/Power werden
nur übernommen, wenn die Datei sie enthält. Ableitungen (Geschwindigkeit aus
Positionsdeltas, Steigung, Watt) passieren bewusst NICHT hier, sondern im
Physik-Modul — eine Verantwortung pro Modul.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

import fitdecode
import gpxpy

from .models import Ride, TrackPoint

# FIT speichert Koordinaten als "semicircles" (int32); Umrechnung in Grad.
_SEMICIRCLES_TO_DEG = 180.0 / 2**31


def parse_ride(path: str | Path) -> Ride:
    """Liest eine FIT- oder GPX-Datei anhand der Dateiendung ein."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".gpx":
        return parse_gpx(path)
    if suffix == ".fit":
        return parse_fit(path)
    if suffix == ".tcx":
        return parse_tcx(path)
    raise ValueError(
        f"Nicht unterstütztes Dateiformat: {suffix!r} (erwartet .gpx, .fit oder .tcx)"
    )


def parse_gpx(path: str | Path) -> Ride:
    """Liest eine GPX-Datei ein (alle Tracks/Segmente zu einer Fahrt zusammengefasst)."""
    with open(path, encoding="utf-8") as fh:
        gpx = gpxpy.parse(fh)

    points: list[TrackPoint] = []
    name: str | None = None
    for track in gpx.tracks:
        if name is None and track.name:
            name = track.name
        for segment in track.segments:
            for p in segment.points:
                if p.time is None or p.latitude is None or p.longitude is None:
                    continue  # ohne Zeit/Position ist der Punkt fürs Scoring wertlos
                hr, power = _gpx_extension_values(p)
                points.append(
                    TrackPoint(
                        time=_as_utc(p.time),
                        latitude_deg=p.latitude,
                        longitude_deg=p.longitude,
                        elevation_m=p.elevation,
                        speed_mps=None,  # GPX-Kern kennt keine Geschwindigkeit
                        heart_rate_bpm=hr,
                        power_w=power,
                    )
                )

    if not points:
        raise ValueError(f"GPX-Datei enthält keine verwertbaren Trackpunkte: {path}")
    points.sort(key=lambda tp: tp.time)
    return Ride(points=tuple(points), name=name, source_format="gpx")


def parse_fit(path: str | Path) -> Ride:
    """Liest eine FIT-Datei ein (record-Messages)."""
    points: list[TrackPoint] = []
    with fitdecode.FitReader(str(path)) as reader:
        for frame in reader:
            if not isinstance(frame, fitdecode.FitDataMessage) or frame.name != "record":
                continue
            time = _fit_value(frame, "timestamp")
            lat_sc = _fit_value(frame, "position_lat")
            lon_sc = _fit_value(frame, "position_long")
            if time is None or lat_sc is None or lon_sc is None:
                continue
            elevation = _fit_value(frame, "enhanced_altitude", "altitude")
            speed = _fit_value(frame, "enhanced_speed", "speed")
            hr = _fit_value(frame, "heart_rate")
            power = _fit_value(frame, "power")
            points.append(
                TrackPoint(
                    time=_as_utc(time),
                    latitude_deg=lat_sc * _SEMICIRCLES_TO_DEG,
                    longitude_deg=lon_sc * _SEMICIRCLES_TO_DEG,
                    elevation_m=float(elevation) if elevation is not None else None,
                    speed_mps=float(speed) if speed is not None else None,
                    heart_rate_bpm=int(hr) if hr is not None else None,
                    power_w=float(power) if power is not None else None,
                )
            )

    if not points:
        raise ValueError(f"FIT-Datei enthält keine verwertbaren record-Messages: {path}")
    points.sort(key=lambda tp: tp.time)
    return Ride(points=tuple(points), name=None, source_format="fit")


def parse_tcx(path: str | Path) -> Ride:
    """Liest eine TCX-Datei ein (Garmin Training Center XML, z. B. iGPSPORT-Export).

    Positionen stehen bereits in Grad (keine Semicircles). Geschwindigkeit/Power
    liegen — wie bei GPX — in den Trackpoint-Extensions (Garmin TPX: Speed, Watts).
    Namespace-tolerant über den lokalen Tag-Namen, unabhängig vom Präfix.
    """
    tree = ET.parse(path)
    points: list[TrackPoint] = []
    for elem in tree.getroot().iter():
        if _local_tag(elem.tag) != "Trackpoint":
            continue
        tp = _tcx_trackpoint(elem)
        if tp is not None:
            points.append(tp)

    if not points:
        raise ValueError(f"TCX-Datei enthält keine verwertbaren Trackpunkte: {path}")
    points.sort(key=lambda tp: tp.time)
    return Ride(points=tuple(points), name=None, source_format="tcx")


def _tcx_trackpoint(elem) -> TrackPoint | None:
    """Ein <Trackpoint> -> TrackPoint; None ohne Zeit/Position (fürs Scoring wertlos)."""
    time = lat = lon = None
    elevation = speed = power = None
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

    if time is None or lat is None or lon is None:
        return None
    return TrackPoint(
        time=_as_utc(time),
        latitude_deg=lat,
        longitude_deg=lon,
        elevation_m=elevation,
        speed_mps=speed,
        heart_rate_bpm=hr,
        power_w=power,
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
