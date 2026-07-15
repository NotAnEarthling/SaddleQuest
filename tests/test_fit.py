"""Regressionstests für den FIT-Pfad an iGPSPORT-BSC300T-Eigenheiten.

Der BSC300T (kein Garmin) zeichnet FIT auf und hat drei Eigenheiten, die hier
festgenagelt werden:

* Positionen als int32-**Semicircles** (Umrechnung in Grad),
* **enhanced_altitude/altitude** und **enhanced_speed/speed** parallel vorhanden,
* **power/heart_rate/cadence** werden in JEDEM record deklariert, sind aber leer
  (Invalid-Sentinel) → müssen als ``None`` ankommen, damit die Pipeline ehrlich
  auf die GPS-Physik zurückfällt statt Nullwatt als Messung zu deuten.

Die Test-FIT wird — wie die GPX-Bytes in ``test_api`` — im Code erzeugt (neutrale
Koordinaten, keine echten Standortdaten). Zusätzlich läuft ein optionaler
Integrationstest über jede echte ``tests/data/*.fit``, falls Nils dort eine ablegt
(gitignored, nicht Teil der CI).
"""

from __future__ import annotations

import struct
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from saddlequest.core.hr import has_usable_hr
from saddlequest.core.parsers import parse_ride
from saddlequest.core.sensors import has_usable_power

# --------------------------------------------------------------------------- #
# Minimaler FIT-Encoder (nur so viel, wie parse_fit liest) — bildet den BSC300T
# nach. Kein Produktivcode; bewusst hier bei den Tests.
# --------------------------------------------------------------------------- #

_FIT_EPOCH = 631065600  # 1989-12-31T00:00:00Z in Unix-Sekunden
_SEMI = 2**31 / 180.0

_CRC_TABLE = (0x0000, 0xCC01, 0xD801, 0x1400, 0xF001, 0x3C00, 0x2800, 0xE401,
              0xA001, 0x6C00, 0x7800, 0xB401, 0x5000, 0x9C01, 0x8801, 0x4400)

# record-Message (global msg num 20): (field_def_num, size, base_type_byte)
_RECORD_FIELDS = (
    (253, 4, 0x86),  # timestamp   uint32
    (0, 4, 0x85),    # position_lat  sint32 (semicircles)
    (1, 4, 0x85),    # position_long sint32 (semicircles)
    (78, 4, 0x86),   # enhanced_altitude uint32 (scale 5, offset 500)
    (2, 2, 0x84),    # altitude          uint16 (scale 5, offset 500)
    (73, 4, 0x86),   # enhanced_speed    uint32 (scale 1000)
    (6, 2, 0x84),    # speed             uint16 (scale 1000)
    (7, 2, 0x84),    # power       uint16 -> Invalid-Sentinel 0xFFFF
    (3, 1, 0x02),    # heart_rate  uint8  -> Invalid-Sentinel 0xFF
)


def _fit_crc(data: bytes) -> int:
    crc = 0
    for byte in data:
        tmp = _CRC_TABLE[crc & 0xF]
        crc = ((crc >> 4) & 0x0FFF) ^ tmp ^ _CRC_TABLE[byte & 0xF]
        tmp = _CRC_TABLE[crc & 0xF]
        crc = ((crc >> 4) & 0x0FFF) ^ tmp ^ _CRC_TABLE[(byte >> 4) & 0xF]
    return crc & 0xFFFF


def _definition_message() -> bytes:
    out = bytearray((0x40, 0x00, 0x00))      # def-header, reserved, arch=little
    out += struct.pack("<H", 20)             # global msg num = record
    out.append(len(_RECORD_FIELDS))
    for fdn, size, base in _RECORD_FIELDS:
        out += bytes((fdn, size, base))
    return bytes(out)


def _record_message(ts_unix: int, lat_deg: float, lon_deg: float,
                    alt_m: float, speed_mps: float) -> bytes:
    alt = int(round((alt_m + 500) * 5))
    spd = int(round(speed_mps * 1000))
    out = bytearray((0x00,))                 # data-header, local type 0
    out += struct.pack("<I", int(ts_unix - _FIT_EPOCH))
    out += struct.pack("<i", int(round(lat_deg * _SEMI)))
    out += struct.pack("<i", int(round(lon_deg * _SEMI)))
    out += struct.pack("<I", alt)            # enhanced_altitude
    out += struct.pack("<H", alt)            # altitude
    out += struct.pack("<I", spd)            # enhanced_speed
    out += struct.pack("<H", spd)            # speed
    out += struct.pack("<H", 0xFFFF)         # power       (invalid)
    out += struct.pack("<B", 0xFF)           # heart_rate  (invalid)
    return bytes(out)


def build_igpsport_fit(n: int = 40, *, start: datetime | None = None,
                       lat0: float = 48.0, lon0: float = 8.0) -> bytes:
    """BSC300T-artige FIT mit ``n`` records und neutralen Koordinaten."""
    start = start or datetime(2026, 7, 11, 11, 40, 36, tzinfo=timezone.utc)
    ts0 = int(start.timestamp())
    body = bytearray(_definition_message())
    for i in range(n):
        body += _record_message(
            ts0 + i, lat0 + i * 0.0004, lon0 + i * 0.0002,
            44.8 + i * 0.5, 3.305 + (i % 5) * 0.4,
        )
    header = bytearray((0x0C, 0x20))         # header size 12, protocol 2.0
    header += struct.pack("<H", 2140)        # profile version
    header += struct.pack("<I", len(body))
    header += b".FIT"
    blob = bytes(header) + bytes(body)
    return blob + struct.pack("<H", _fit_crc(blob))


@pytest.fixture()
def fit_path(tmp_path) -> Path:
    path = tmp_path / "bsc300t.fit"
    path.write_bytes(build_igpsport_fit(40))
    return path


# --------------------------------------------------------------------------- #
# Tests am synthetischen BSC300T-FIT
# --------------------------------------------------------------------------- #

def test_dispatch_und_alle_records(fit_path):
    ride = parse_ride(fit_path)
    assert ride.source_format == "fit"
    assert len(ride.points) == 40


def test_semicircles_zu_grad(fit_path):
    ride = parse_ride(fit_path)
    p0 = ride.points[0]
    # Semicircle-Rücktransformation muss die neutralen Startkoordinaten treffen.
    assert p0.latitude_deg == pytest.approx(48.0, abs=1e-5)
    assert p0.longitude_deg == pytest.approx(8.0, abs=1e-5)
    lats = [p.latitude_deg for p in ride.points]
    assert lats == sorted(lats)  # monoton nordwärts wie konstruiert


def test_enhanced_hoehe_und_geschwindigkeit(fit_path):
    # enhanced_altitude/altitude bzw. enhanced_speed/speed: Wert + scale/offset.
    ride = parse_ride(fit_path)
    p0 = ride.points[0]
    assert p0.elevation_m == pytest.approx(44.8, abs=0.2)
    assert p0.speed_mps == pytest.approx(3.305, abs=1e-3)
    assert all(p.elevation_m is not None for p in ride.points)
    assert all(p.speed_mps is not None for p in ride.points)


def test_power_und_hf_deklariert_aber_leer(fit_path):
    # Kern-Regression BSC300T: Felder existieren in jedem record, tragen aber den
    # Invalid-Sentinel -> parse_fit MUSS None liefern (keine Nullwatt-"Messung").
    ride = parse_ride(fit_path)
    assert all(p.power_w is None for p in ride.points)
    assert all(p.heart_rate_bpm is None for p in ride.points)
    assert not ride.has_power
    assert not ride.has_heart_rate


def test_pipeline_faellt_ehrlich_auf_gps(fit_path):
    # Ohne echte Watt/HF darf die Quellenwahl (§15) nicht Power/HF vortäuschen.
    points = parse_ride(fit_path).points
    assert has_usable_power(points) is False
    assert has_usable_hr(points) is False


def test_zeitstempel_utc_und_chronologisch(fit_path):
    ride = parse_ride(fit_path)
    for p in ride.points:
        assert p.time.tzinfo is not None
        assert p.time.utcoffset().total_seconds() == 0
    times = [p.time for p in ride.points]
    assert times == sorted(times)
    assert ride.start_time == datetime(2026, 7, 11, 11, 40, 36, tzinfo=timezone.utc)
    assert ride.duration == timedelta(seconds=39)


def test_fit_ohne_records_wirft(tmp_path):
    path = tmp_path / "leer.fit"
    path.write_bytes(build_igpsport_fit(0))
    with pytest.raises(ValueError, match="keine verwertbaren record-Messages"):
        parse_ride(path)


# --------------------------------------------------------------------------- #
# Optionaler Integrationstest an echten Geräte-Dateien (gitignored, nicht in CI)
# --------------------------------------------------------------------------- #

_REAL_FITS = sorted((Path(__file__).parent / "data").glob("*.fit"))


@pytest.mark.skipif(not _REAL_FITS, reason="keine echte .fit in tests/data/ (gitignored)")
@pytest.mark.parametrize("real_fit", _REAL_FITS, ids=lambda p: p.name)
def test_echte_igpsport_datei(real_fit):
    ride = parse_ride(real_fit)
    assert ride.source_format == "fit"
    assert len(ride.points) > 0
    for p in ride.points:
        assert -90.0 <= p.latitude_deg <= 90.0
        assert -180.0 <= p.longitude_deg <= 180.0
        assert p.time.utcoffset().total_seconds() == 0
    times = [p.time for p in ride.points]
    assert times == sorted(times)
