"""Heimtrainer-Fahrten (Zwift, MyWhoosh, Rolle): Erkennung, Einlesen, Verbuchen.

Indoor zählt fürs Training (Watt/Puls sind gemessen), deckt aber nichts in der
echten Welt auf: keine Kacheln, kein Schotter, kein Wetter, keine Karte.
Die FIT-Dateien werden hier im Code erzeugt (minimaler Encoder wie in
test_fit.py), mit Watopia-artigen Koordinaten mitten im Pazifik.
"""

from __future__ import annotations

import struct
from datetime import datetime, timedelta, timezone

import pytest
from test_api import (  # noqa: F401  (Fixtures werden über den Namen gefunden)
    _hermetic_network,
    _long_gpx_bytes,
    _register,
    _upload,
    app,
    client,
)

from saddlequest.core.constants import WEAR_BRAKES, WEAR_DRIVETRAIN, WEAR_TIRES
from saddlequest.core.indoor import (
    INDOOR_PLACEHOLDER_DEG,
    RawSample,
    indoor_moving_time_s,
    indoor_points,
    is_indoor_declared,
)
from saddlequest.core.maintenance import RideWear, effective_km
from saddlequest.core.parsers import parse_ride

# --------------------------------------------------------------------------- #
# Minimaler FIT-Encoder: file_id, sport (mit sub_sport), records
# --------------------------------------------------------------------------- #

_FIT_EPOCH = 631065600
_SEMI = 2**31 / 180.0
_CRC_TABLE = (0x0000, 0xCC01, 0xD801, 0x1400, 0xF001, 0x3C00, 0x2800, 0xE401,
              0xA001, 0x6C00, 0x7800, 0xB401, 0x5000, 0x9C01, 0x8801, 0x4400)

#: Watopia liegt bei etwa -11,6° / 166,9° — Pazifik, Salomonen-Gegend.
WATOPIA = (-11.64, 166.95)
T0 = datetime(2026, 12, 20, 18, 0, 0, tzinfo=timezone.utc)


def _crc(data: bytes) -> int:
    crc = 0
    for byte in data:
        tmp = _CRC_TABLE[crc & 0xF]
        crc = ((crc >> 4) & 0x0FFF) ^ tmp ^ _CRC_TABLE[byte & 0xF]
        tmp = _CRC_TABLE[crc & 0xF]
        crc = ((crc >> 4) & 0x0FFF) ^ tmp ^ _CRC_TABLE[(byte >> 4) & 0xF]
    return crc & 0xFFFF


def _definition(local: int, global_num: int, fields) -> bytes:
    out = bytearray((0x40 | local, 0x00, 0x00))
    out += struct.pack("<H", global_num)
    out.append(len(fields))
    for fdn, size, base, _fmt in fields:
        out += bytes((fdn, size, base))
    return bytes(out)


def _data(local: int, fields, values) -> bytes:
    out = bytearray((local,))
    for (_fdn, _size, _base, fmt), value in zip(fields, values):
        out += struct.pack("<" + fmt, value)
    return bytes(out)


_FILE_ID = ((0, 1, 0x00, "B"), (1, 2, 0x84, "H"))  # type, manufacturer
_SPORT = ((0, 1, 0x00, "B"), (1, 1, 0x00, "B"))  # sport, sub_sport


def build_fit(
    n: int = 1500,
    *,
    manufacturer: int = 1,  # 1 = garmin, 260 = zwift
    sub_sport: int = 0,  # 0 = generic, 58 = virtual_activity, 6 = indoor_cycling
    with_position: bool = False,
    with_speed: bool = True,
    with_distance: bool = True,
    watts: int | None = 200,
    bpm: int | None = 140,
    start: datetime = T0,
) -> bytes:
    """Rollen-FIT mit n Sekunden-Records (Radfahren, 1 Hz, 8,33 m/s)."""
    rec = [(253, 4, 0x86, "I")]
    if with_position:
        rec += [(0, 4, 0x85, "i"), (1, 4, 0x85, "i")]
    if with_distance:
        rec.append((5, 4, 0x86, "I"))  # distance, scale 100
    if with_speed:
        rec.append((6, 2, 0x84, "H"))  # speed, scale 1000
    rec.append((7, 2, 0x84, "H"))  # power
    rec.append((3, 1, 0x02, "B"))  # heart_rate

    body = bytearray()
    body += _definition(0, 0, _FILE_ID) + _data(0, _FILE_ID, (4, manufacturer))
    body += _definition(1, 12, _SPORT) + _data(1, _SPORT, (2, sub_sport))  # 2 = cycling
    body += _definition(2, 20, rec)
    ts0 = int(start.timestamp()) - _FIT_EPOCH
    speed = 8.333
    for i in range(n):
        vals: list = [ts0 + i]
        if with_position:
            vals += [
                int(round((WATOPIA[0] + i * 0.00007) * _SEMI)),
                int(round(WATOPIA[1] * _SEMI)),
            ]
        if with_distance:
            vals.append(int(round(i * speed * 100)))
        if with_speed:
            vals.append(int(round(speed * 1000)))
        vals.append(watts if watts is not None else 0xFFFF)
        vals.append(bpm if bpm is not None else 0xFF)
        body += _data(2, rec, vals)

    header = bytearray((0x0C, 0x20)) + struct.pack("<H", 2140)
    header += struct.pack("<I", len(body)) + b".FIT"
    blob = bytes(header) + bytes(body)
    return blob + struct.pack("<H", _crc(blob))


def _write(tmp_path, name: str, data: bytes):
    path = tmp_path / name
    path.write_bytes(data)
    return path


# --------------------------------------------------------------------------- #
# Kern: Erkennung
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    ("sport", "sub_sport", "manufacturer"),
    [
        ("cycling", "virtual_activity", None),
        ("cycling", "indoor_cycling", None),
        ("cycling", None, "zwift"),
        ("cycling", None, "mywhoosh"),
        ("VirtualRide", None, None),  # Strava-Export
        ("indoor_cycling", None, None),
    ],
)
def test_indoor_deklarationen(sport, sub_sport, manufacturer):
    assert is_indoor_declared(sport, sub_sport, manufacturer)


@pytest.mark.parametrize(
    ("sport", "sub_sport", "manufacturer"),
    [
        ("cycling", "road", "garmin"),
        ("racebike", None, None),
        (None, None, None),
        ("cycling", None, "tacx"),  # Tacx-Geräte zeichnen auch draußen auf
    ],
)
def test_draussen_bleibt_draussen(sport, sub_sport, manufacturer):
    assert not is_indoor_declared(sport, sub_sport, manufacturer)


def test_indoor_points_ohne_position_tempo_aus_distanz():
    samples = [
        RawSample(time=T0 + timedelta(seconds=i), distance_m=i * 10.0, power_w=250.0)
        for i in range(61)
    ]
    points, distance = indoor_points(samples)
    assert distance == pytest.approx(600.0)
    assert all(p.latitude_deg == INDOOR_PLACEHOLDER_DEG for p in points)
    assert points[10].speed_mps == pytest.approx(10.0)
    assert all(p.elevation_m is None for p in points)


def test_indoor_points_verwirft_virtuelle_koordinaten():
    samples = [
        RawSample(
            time=T0 + timedelta(seconds=i),
            lat=WATOPIA[0] + i * 0.0001,
            lon=WATOPIA[1],
            elevation_m=50.0 + i,
        )
        for i in range(11)
    ]
    points, distance = indoor_points(samples)
    # Distanz aus den virtuellen Koordinaten (~11 m je Schritt), Position weg.
    assert distance == pytest.approx(10 * 11.12, rel=0.02)
    assert {(p.latitude_deg, p.longitude_deg) for p in points} == {(0.0, 0.0)}
    assert points[5].speed_mps == pytest.approx(11.12, rel=0.02)


def test_indoor_bewegungszeit_ohne_tempo_aus_watt():
    samples = [
        RawSample(time=T0 + timedelta(seconds=i), power_w=0.0 if i > 50 else 180.0)
        for i in range(101)
    ]
    points, _ = indoor_points(samples)
    assert indoor_moving_time_s(points, 0.0) == pytest.approx(50.0)
    # Ohne Watt: ganze Dauer.
    hr_only = [RawSample(time=T0 + timedelta(seconds=i), heart_rate_bpm=120) for i in range(31)]
    pts, _ = indoor_points(hr_only)
    assert indoor_moving_time_s(pts, 0.0) == pytest.approx(30.0)


# --------------------------------------------------------------------------- #
# Parser
# --------------------------------------------------------------------------- #


def test_fit_ohne_gps_wird_indoor(tmp_path):
    ride = parse_ride(_write(tmp_path, "rolle.fit", build_fit(120)))
    assert ride.indoor
    assert len(ride.points) == 120
    assert ride.indoor_distance_m == pytest.approx(119 * 8.333, rel=1e-3)
    assert ride.has_power and ride.has_heart_rate


def test_zwift_fit_mit_watopia_koordinaten(tmp_path):
    data = build_fit(120, manufacturer=260, sub_sport=58, with_position=True)
    ride = parse_ride(_write(tmp_path, "zwift.fit", data))
    assert ride.indoor
    assert all(p.latitude_deg == 0.0 and p.longitude_deg == 0.0 for p in ride.points)
    # Distanz vom Trainer-Zähler, nicht aus Koordinaten.
    assert ride.indoor_distance_m == pytest.approx(119 * 8.333, rel=1e-3)


def test_fit_mit_gps_bleibt_draussen(tmp_path):
    ride = parse_ride(_write(tmp_path, "draussen.fit", build_fit(60, with_position=True)))
    assert not ride.indoor
    assert ride.points[0].latitude_deg == pytest.approx(WATOPIA[0], abs=1e-5)


def test_force_indoor_vom_nutzer(tmp_path):
    path = _write(tmp_path, "rouvy.fit", build_fit(60, with_position=True))
    ride = parse_ride(path, force_indoor=True)
    assert ride.indoor
    assert ride.points[0].latitude_deg == 0.0


def test_gpx_virtualride_von_strava(tmp_path):
    pts = "".join(
        f'<trkpt lat="{WATOPIA[0] + i * 0.0001:.6f}" lon="{WATOPIA[1]}">'
        f"<time>{(T0 + timedelta(seconds=i)).strftime('%Y-%m-%dT%H:%M:%SZ')}</time></trkpt>"
        for i in range(30)
    )
    gpx = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<gpx version="1.1" creator="StravaGPX" xmlns="http://www.topografix.com/GPX/1/1">'
        f"<trk><name>Zwift - Watopia</name><type>VirtualRide</type><trkseg>{pts}</trkseg></trk></gpx>"
    )
    ride = parse_ride(_write(tmp_path, "strava.gpx", gpx.encode()))
    assert ride.indoor
    assert ride.indoor_distance_m == pytest.approx(29 * 11.12, rel=0.02)


def test_tcx_ohne_position(tmp_path):
    tps = "".join(
        f"<Trackpoint><Time>{(T0 + timedelta(seconds=i)).strftime('%Y-%m-%dT%H:%M:%SZ')}</Time>"
        f"<DistanceMeters>{i * 9.0}</DistanceMeters><HeartRateBpm><Value>130</Value></HeartRateBpm>"
        "</Trackpoint>"
        for i in range(40)
    )
    tcx = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<TrainingCenterDatabase xmlns="http://www.garmin.com/xmlschemas/TrainingCenterDatabase/v2">'
        f'<Activities><Activity Sport="Biking"><Lap><Track>{tps}</Track></Lap></Activity>'
        "</Activities></TrainingCenterDatabase>"
    )
    ride = parse_ride(_write(tmp_path, "rolle.tcx", tcx.encode()))
    assert ride.indoor
    assert ride.indoor_distance_m == pytest.approx(39 * 9.0)


def test_fit_ohne_jede_messung_bleibt_fehler(tmp_path):
    data = build_fit(30, with_speed=False, with_distance=False, watts=None, bpm=None)
    with pytest.raises(ValueError, match="keine verwertbaren"):
        parse_ride(_write(tmp_path, "leer.fit", data))


# --------------------------------------------------------------------------- #
# Verschleiß
# --------------------------------------------------------------------------- #


def test_indoor_verschleiss_nur_antrieb():
    ride = RideWear(
        start_time=T0.replace(tzinfo=None),
        distance_m=30_000.0,
        moving_time_s=3600.0,
        surface_shares={},
        rain_m=None,
        indoor=True,
    )
    assert effective_km(ride, WEAR_DRIVETRAIN) == pytest.approx(30.0)
    assert effective_km(ride, WEAR_TIRES) == 0.0
    assert effective_km(ride, WEAR_BRAKES) == 0.0


# --------------------------------------------------------------------------- #
# API: Upload
# --------------------------------------------------------------------------- #


def _upload_params(client, filename: str, data: bytes, **params):
    return client.post(
        "/me/rides",
        params={"use_osm": "false", **params},
        files={"file": (filename, data, "application/octet-stream")},
    )


def test_upload_zwift_fit_zaehlt_ohne_karte(client):
    _register(client)
    resp = _upload_params(
        client, "zwift.fit", build_fit(1500, manufacturer=260, sub_sport=58, with_position=True)
    )
    assert resp.status_code == 201, resp.text
    ride = resp.json()
    assert ride["indoor"] is True
    assert ride["score_source"] == "power"
    assert ride["best_5min_w"] == pytest.approx(200.0)
    assert ride["best_20min_w"] == pytest.approx(200.0)
    assert ride["distance_m"] == pytest.approx(1499 * 8.333, rel=1e-3)
    assert ride["ascent_m"] is None
    assert ride["top_speed_mps"] is None
    assert ride["moving_time_s"] > 1400
    assert ride["effort_score"] is not None and ride["effort_score"] > 0

    # Nichts aufgedeckt — weder in Watopia noch irgendwo sonst.
    areas = client.get(
        "/me/areas", params={"south": -12.0, "west": 166.0, "north": -11.0, "east": 168.0}
    ).json()
    assert areas["total"] == 0

    track = client.get(f"/me/rides/{ride['id']}/track").json()
    assert track["available"] is True
    assert track["indoor"] is True
    assert track["lat"] == [] and track["lon"] == []
    assert track["power"] and track["hr"]


def test_upload_rolle_ohne_watt_und_puls_bekommt_zeit_score(client):
    _register(client)
    resp = _upload_params(client, "rolle.fit", build_fit(1800, watts=None, bpm=None))
    assert resp.status_code == 201, resp.text
    ride = resp.json()
    assert ride["indoor"] is True
    assert ride["score_source"] == "time"
    assert ride["best_5min_w"] is None
    assert ride["effort_score"] is not None and ride["effort_score"] > 0


def test_upload_schalter_heimtrainer_fuer_gpx(client):
    _register(client)
    resp = _upload_params(client, "rouvy.gpx", _long_gpx_bytes(), indoor="true")
    assert resp.status_code == 201, resp.text
    assert resp.json()["indoor"] is True
    assert client.get(
        "/me/areas", params={"south": 51.9, "west": 12.9, "north": 52.2, "east": 13.1}
    ).json()["total"] == 0


def test_indoor_km_zaehlen_nicht_in_erfolgen(client, app):
    from saddlequest.api import services
    from saddlequest.db.models import User as UserRow

    user = _register(client)
    assert _upload_params(client, "rolle.fit", build_fit(1500)).status_code == 201
    draussen = _upload(client, user["id"], "tour.gpx", _long_gpx_bytes())
    assert draussen.status_code == 201
    with app.state.session_factory() as session:
        row = session.get(UserRow, user["id"])
        stats = services.achievements._achievement_stats(session, row)
    assert stats.total_distance_km == pytest.approx(draussen.json()["distance_m"] / 1000.0)
