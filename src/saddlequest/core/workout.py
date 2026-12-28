"""Tagesquest als strukturiertes Workout für Radcomputer und Trainings-Apps.

Die Quest sagt in Spielsprache, was heute dran ist; der Radcomputer braucht es
als Schrittfolge mit Dauer und Zielbereich: Aufwärmen, n × (Intervall, Pause),
Ausrollen. Dieses Modul baut daraus ein neutrales ``Workout`` und schreibt es
in mehrere Formate:

* **FIT-Workout** (``to_fit``): das Standardformat für Radcomputer — Garmin
  Edge (Datei nach ``Garmin/NewFiles``), Wahoo ELEMNT, Hammerhead Karoo,
  Bryton und andere. Ziele wahlweise als Pulsbereich (bpm aus der LTHR), als
  Wattbereich (aus der FTP) oder offen (nur Zeiten).
* **ZWO** (``to_zwo``): Zwift-Format, das auch viele andere Indoor-Apps lesen
  (MyWhoosh, TrainingPeaks Virtual, intervals.icu). Immer relativ zur FTP, die
  App setzt ihre eigene ein.
* **MRC / ERG** (``to_mrc``/``to_erg``): CompuTrainer-Textformat für TrainerRoad,
  Rouvy, Golden Cheetah, Kinomap & Co.; MRC in Prozent der FTP, ERG in Watt.

Reiner Kern (Architektur-Grundsatz): Quest rein → Bytes raus, kein FastAPI,
keine DB. Texte auf dem Gerät kommen als Schlüssel (``StepLabel``) heraus; der
Aufrufer übersetzt sie (``labels``), damit der Kern sprachneutral bleibt (§3).

Quest-Typen ohne feste Einheit (Aufnahmeprüfung, Erkundung, Tag X des
Saisonziels) haben bewusst kein Workout: ``build_workout`` gibt dort None.
"""

from __future__ import annotations

import struct
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import Enum
from xml.sax.saxutils import escape, quoteattr

from .constants import (
    WORKOUT_COOLDOWN_ENDURANCE_MIN,
    WORKOUT_COOLDOWN_INTERVALS_MIN,
    WORKOUT_ENDURANCE_SPLIT_MIN,
    WORKOUT_RECOVERY_HR_BAND,
    WORKOUT_RECOVERY_POWER_BAND,
    WORKOUT_SPRINT_POWER,
    WORKOUT_SPRINT_REST_MIN,
    WORKOUT_SPRINT_S,
    WORKOUT_SWEET_SPOT_HR_BAND,
    WORKOUT_SWEET_SPOT_POWER_BAND,
    WORKOUT_THRESHOLD_HR_BAND,
    WORKOUT_THRESHOLD_POWER_BAND,
    WORKOUT_VO2MAX_HR_BAND,
    WORKOUT_VO2MAX_POWER_BAND,
    WORKOUT_WARMUP_ENDURANCE_MIN,
    WORKOUT_WARMUP_HR_BAND,
    WORKOUT_WARMUP_INTERVALS_MIN,
    WORKOUT_WARMUP_POWER_BAND,
    ZONE2_HR_BAND,
    ZONE2_POWER_BAND,
)
from .quests import SWEET_SPOT_REST_MIN, Quest, QuestType

Band = tuple[float, float]


class Intensity(Enum):
    """Art eines Schritts (entspricht der FIT-``intensity``)."""

    WARMUP = "warmup"
    ACTIVE = "active"
    REST = "rest"
    COOLDOWN = "cooldown"


class StepLabel(Enum):
    """Sprachneutraler Name eines Schritts; der Aufrufer übersetzt ihn."""

    WARMUP = "warmup"
    COOLDOWN = "cooldown"
    ENDURANCE = "endurance"
    RECOVERY = "recovery"
    THRESHOLD = "threshold"
    SWEET_SPOT = "sweet_spot"
    VO2MAX = "vo2max"
    SPRINT = "sprint"
    EASY = "easy"


class Target(Enum):
    """Woran der Radcomputer den Zielbereich misst."""

    HR = "hr"  # Puls in bpm, aus der Schwellen-HF (LTHR)
    POWER = "power"  # Watt, aus der FTP
    NONE = "none"  # nur Zeiten, kein Zielbereich


@dataclass(frozen=True, slots=True)
class Step:
    """Ein Schritt mit fester Dauer und Zielbändern (Anteil der Schwelle).

    ``max_effort``: Vollsprint ohne Obergrenze (ZWO ``MaxEffort``, im FIT ein
    offener Zielbereich — ein Pulsband wäre bei 15 s ohnehin sinnlos)."""

    label: StepLabel
    duration_s: int
    intensity: Intensity
    power: Band
    hr: Band | None
    max_effort: bool = False


@dataclass(frozen=True, slots=True)
class Repeat:
    """``count`` Durchgänge von Belastung + Pause."""

    count: int
    work: Step
    rest: Step


@dataclass(frozen=True, slots=True)
class Workout:
    quest_type: QuestType
    items: tuple[Step | Repeat, ...]

    @property
    def total_s(self) -> int:
        total = 0
        for item in self.items:
            if isinstance(item, Repeat):
                total += item.count * (item.work.duration_s + item.rest.duration_s)
            else:
                total += item.duration_s
        return total


def _warmup(minutes: int) -> Step:
    return Step(
        StepLabel.WARMUP, minutes * 60, Intensity.WARMUP,
        WORKOUT_WARMUP_POWER_BAND, WORKOUT_WARMUP_HR_BAND,
    )


def _cooldown(minutes: int) -> Step:
    return Step(
        StepLabel.COOLDOWN, minutes * 60, Intensity.COOLDOWN,
        WORKOUT_RECOVERY_POWER_BAND, WORKOUT_RECOVERY_HR_BAND,
    )


def _easy(minutes: float) -> Step:
    return Step(
        StepLabel.EASY, round(minutes * 60), Intensity.REST,
        WORKOUT_RECOVERY_POWER_BAND, WORKOUT_RECOVERY_HR_BAND,
    )


def _endurance(minutes: int) -> tuple[Step, ...]:
    """Grundlage: Auf- und Abwärmen INNERHALB der Quest-Dauer, damit das Gerät
    genau die verlangte Zeit zeigt (die Quest zählt die ganze Fahrt)."""
    if minutes >= WORKOUT_ENDURANCE_SPLIT_MIN:
        main = minutes - WORKOUT_WARMUP_ENDURANCE_MIN - WORKOUT_COOLDOWN_ENDURANCE_MIN
        return (
            _warmup(WORKOUT_WARMUP_ENDURANCE_MIN),
            Step(StepLabel.ENDURANCE, main * 60, Intensity.ACTIVE, ZONE2_POWER_BAND, ZONE2_HR_BAND),
            _cooldown(WORKOUT_COOLDOWN_ENDURANCE_MIN),
        )
    return (
        Step(StepLabel.ENDURANCE, minutes * 60, Intensity.ACTIVE, ZONE2_POWER_BAND, ZONE2_HR_BAND),
    )


def _intervals(
    label: StepLabel, count: int, work_min: float, rest_min: float, power: Band, hr: Band
) -> tuple[Step | Repeat, ...]:
    work = Step(label, round(work_min * 60), Intensity.ACTIVE, power, hr)
    return (
        _warmup(WORKOUT_WARMUP_INTERVALS_MIN),
        Repeat(count, work, _easy(rest_min)),
        _cooldown(WORKOUT_COOLDOWN_INTERVALS_MIN),
    )


def _int_param(quest: Quest, key: str) -> int | None:
    value = quest.params.get(key)
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def build_workout(quest: Quest) -> Workout | None:
    """Schrittfolge zur Quest — oder None, wenn sie keine feste Einheit ist.

    Getauschte Varianten (kürzer/leichter/länger) tragen ihre neue Dosis in
    ``intervals``/``duration_min``/``params``; darum wird nur daraus gelesen."""
    kind = quest.quest_type
    if kind in (QuestType.ZONE2_PATROL, QuestType.LONG_RIDE) and quest.duration_min:
        return Workout(kind, _endurance(quest.duration_min))
    if kind is QuestType.RECOVERY:
        minutes = quest.duration_min or 30
        return Workout(
            kind,
            (Step(StepLabel.RECOVERY, minutes * 60, Intensity.ACTIVE,
                  WORKOUT_RECOVERY_POWER_BAND, WORKOUT_RECOVERY_HR_BAND),),
        )
    if kind in (QuestType.HILL_BOSS, QuestType.SWEET_SPOT, QuestType.VO2MAX) and quest.intervals:
        count, minutes = quest.intervals
        if kind is QuestType.HILL_BOSS:
            items = _intervals(StepLabel.THRESHOLD, count, minutes, minutes,
                               WORKOUT_THRESHOLD_POWER_BAND, WORKOUT_THRESHOLD_HR_BAND)
        elif kind is QuestType.SWEET_SPOT:
            rest = _int_param(quest, "rest") or SWEET_SPOT_REST_MIN
            items = _intervals(StepLabel.SWEET_SPOT, count, minutes, rest,
                               WORKOUT_SWEET_SPOT_POWER_BAND, WORKOUT_SWEET_SPOT_HR_BAND)
        else:
            items = _intervals(StepLabel.VO2MAX, count, minutes, minutes,
                               WORKOUT_VO2MAX_POWER_BAND, WORKOUT_VO2MAX_HR_BAND)
        return Workout(kind, items)
    if kind is QuestType.SPRINT_AMBUSH:
        sprints = _int_param(quest, "sprints")
        if not sprints:
            return None
        sprint = Step(
            StepLabel.SPRINT, WORKOUT_SPRINT_S, Intensity.ACTIVE,
            (WORKOUT_SPRINT_POWER, WORKOUT_SPRINT_POWER), None, max_effort=True,
        )
        return Workout(
            kind,
            (
                _warmup(WORKOUT_WARMUP_INTERVALS_MIN),
                Repeat(sprints, sprint, _easy(WORKOUT_SPRINT_REST_MIN)),
                _cooldown(WORKOUT_COOLDOWN_INTERVALS_MIN),
            ),
        )
    return None


# --- FIT-Workout ------------------------------------------------------------------
# Spezifikation: Garmin FIT SDK, Profil „Workout File" (file_id + workout +
# workout_step). Little Endian, Protokoll 1.0 (größte Gerätekompatibilität).

_FIT_EPOCH_UNIX = 631065600  # 1989-12-31T00:00:00Z
_FIT_PROFILE_VERSION = 2132  # 21.32
_CRC_TABLE = (0x0000, 0xCC01, 0xD801, 0x1400, 0xF001, 0x3C00, 0x2800, 0xE401,
              0xA001, 0x6C00, 0x7800, 0xB401, 0x5000, 0x9C01, 0x8801, 0x4400)

# Base-Types (FIT SDK, Tabelle „Base Types")
_ENUM, _UINT16, _UINT32, _UINT32Z, _STRING = 0x00, 0x84, 0x86, 0x8C, 0x07

_FILE_WORKOUT = 5
_MANUFACTURER_DEVELOPMENT = 255
_SPORT_CYCLING = 2
_SUB_SPORT_ROAD = 7

# workout_step: duration_type / target_type / intensity
_DUR_TIME = 0  # duration_value in ms
_DUR_REPEAT_UNTIL_STEPS_CMPLT = 6
_TGT_HEART_RATE = 1
_TGT_OPEN = 2
_TGT_POWER = 4
_INTENSITY = {
    Intensity.ACTIVE: 0,
    Intensity.REST: 1,
    Intensity.WARMUP: 2,
    Intensity.COOLDOWN: 3,
}
#: Eigene Bereiche: bpm + 100 bzw. Watt + 1000 (0–100 / 0–1000 wären Prozent).
_HR_OFFSET = 100
_POWER_OFFSET = 1000

#: Längen der String-Felder [Byte, inkl. Nullbyte]. Geräte kürzen ohnehin.
_NAME_LEN = 32
_STEP_NAME_LEN = 24


def _crc(data: bytes, crc: int = 0) -> int:
    for byte in data:
        tmp = _CRC_TABLE[crc & 0xF]
        crc = ((crc >> 4) & 0x0FFF) ^ tmp ^ _CRC_TABLE[byte & 0xF]
        tmp = _CRC_TABLE[crc & 0xF]
        crc = ((crc >> 4) & 0x0FFF) ^ tmp ^ _CRC_TABLE[(byte >> 4) & 0xF]
    return crc


def _fit_string(text: str, size: int) -> bytes:
    """UTF-8, auf ``size`` Byte mit Nullbyte am Ende; kein halbes Zeichen."""
    raw = text.encode("utf-8")
    while len(raw) > size - 1:
        text = text[:-1]
        raw = text.encode("utf-8")
    return raw.ljust(size, b"\x00")


_FMT = {_ENUM: "B", _UINT16: "H", _UINT32: "I", _UINT32Z: "I"}


class _FitWriter:
    def __init__(self) -> None:
        self._records = bytearray()

    def message(self, local: int, global_num: int, fields: list[tuple[int, int, object]]) -> None:
        """Definition + Daten für eine Nachricht. ``fields``: (Feldnummer,
        Base-Type, Wert); Strings als bereits gepolsterte Bytes."""
        definition = bytearray(struct.pack("<BBBHB", 0x40 | local, 0, 0, global_num, len(fields)))
        data = bytearray(struct.pack("<B", local))
        for num, base, value in fields:
            if base == _STRING:
                assert isinstance(value, bytes)
                size = len(value)
                data += value
            else:
                fmt = _FMT[base]
                size = struct.calcsize(fmt)
                data += struct.pack("<" + fmt, value)
            definition += struct.pack("<BBB", num, size, base)
        self._records += definition + data

    def to_bytes(self) -> bytes:
        header = struct.pack(
            "<BBHI4s", 14, 0x10, _FIT_PROFILE_VERSION, len(self._records), b".FIT"
        )
        header += struct.pack("<H", _crc(header))
        body = header + bytes(self._records)
        return body + struct.pack("<H", _crc(body))


def _target_fields(step: Step, target: Target, ftp_w: float | None, lthr_bpm: float | None):
    """(target_type, low, high) für einen Schritt."""
    if step.max_effort or target is Target.NONE:
        return _TGT_OPEN, 0, 0
    if target is Target.HR:
        if step.hr is None or not lthr_bpm:
            return _TGT_OPEN, 0, 0
        low, high = (round(f * lthr_bpm) for f in step.hr)
        return _TGT_HEART_RATE, low + _HR_OFFSET, high + _HR_OFFSET
    if not ftp_w:
        return _TGT_OPEN, 0, 0
    low, high = (round(f * ftp_w) for f in step.power)
    return _TGT_POWER, low + _POWER_OFFSET, high + _POWER_OFFSET


def to_fit(
    workout: Workout,
    name: str,
    labels: Mapping[StepLabel, str],
    *,
    target: Target,
    ftp_w: float | None = None,
    lthr_bpm: float | None = None,
    created: datetime,
) -> bytes:
    """FIT-Workout-Datei. Fehlt die nötige Schwelle für ``target``, bleiben die
    Schritte offen (nur Zeiten) — lieber ehrlich ohne Ziel als mit erfundenem."""
    if target is Target.HR and not lthr_bpm:
        raise ValueError("Pulsziele brauchen eine Schwellen-HF (LTHR)")
    if target is Target.POWER and not ftp_w:
        raise ValueError("Wattziele brauchen eine FTP")

    # (Name, duration_type, duration_value, target_type, target_value, low, high, intensity)
    steps: list[tuple[str, int, int, int, int, int, int, int]] = []

    def add_step(step: Step) -> None:
        ttype, low, high = _target_fields(step, target, ftp_w, lthr_bpm)
        steps.append((labels[step.label], _DUR_TIME, step.duration_s * 1000, ttype, 0, low, high,
                      _INTENSITY[step.intensity]))

    for item in workout.items:
        if isinstance(item, Repeat):
            first = len(steps)
            add_step(item.work)
            add_step(item.rest)
            # Wiederholen: zurück zu Schritt `first`, bis `count` Durchgänge fertig sind.
            steps.append(("", _DUR_REPEAT_UNTIL_STEPS_CMPLT, first, _TGT_OPEN, item.count, 0, 0,
                          _INTENSITY[Intensity.ACTIVE]))
        else:
            add_step(item)

    created_utc = created.astimezone(UTC) if created.tzinfo else created.replace(tzinfo=UTC)
    fit_time = max(0, int(created_utc.timestamp()) - _FIT_EPOCH_UNIX)

    w = _FitWriter()
    w.message(0, 0, [  # file_id
        (0, _ENUM, _FILE_WORKOUT),
        (1, _UINT16, _MANUFACTURER_DEVELOPMENT),
        (2, _UINT16, 0),
        (3, _UINT32Z, (fit_time or 1) & 0xFFFFFFFF),  # serial_number: eindeutig genug
        (4, _UINT32, fit_time),
    ])
    w.message(1, 26, [  # workout
        (4, _ENUM, _SPORT_CYCLING),
        (11, _ENUM, _SUB_SPORT_ROAD),
        (6, _UINT16, len(steps)),
        (8, _STRING, _fit_string(name, _NAME_LEN)),
    ])
    for index, (sname, dtype, dval, ttype, tval, low, high, intensity) in enumerate(steps):
        w.message(2, 27, [  # workout_step
            (254, _UINT16, index),
            (0, _STRING, _fit_string(sname, _STEP_NAME_LEN)),
            (1, _ENUM, dtype),
            (2, _UINT32, dval),
            (3, _ENUM, ttype),
            (4, _UINT32, tval),
            (5, _UINT32, low),
            (6, _UINT32, high),
            (7, _ENUM, intensity),
        ])
    return w.to_bytes()


# --- ZWO (Zwift-Workout, XML) -------------------------------------------------------


def _pct(value: float) -> str:
    return f"{value:.2f}"


def _zwo_step(step: Step) -> str:
    if step.max_effort:
        return f'<MaxEffort Duration="{step.duration_s}"/>'
    low, high = step.power
    if step.intensity is Intensity.WARMUP:
        return f'<Warmup Duration="{step.duration_s}" PowerLow="{_pct(low)}" PowerHigh="{_pct(high)}"/>'
    if step.intensity is Intensity.COOLDOWN:
        # Ausrollen: von oben nach unten (PowerLow = Start, PowerHigh = Ende).
        return f'<Cooldown Duration="{step.duration_s}" PowerLow="{_pct(high)}" PowerHigh="{_pct(low)}"/>'
    return f'<SteadyState Duration="{step.duration_s}" Power="{_pct((low + high) / 2)}"/>'


def to_zwo(workout: Workout, name: str, description: str = "") -> bytes:
    """ZWO-Datei; Leistung als Anteil der FTP, die App setzt ihre eigene ein.
    Sprints werden ``MaxEffort`` (keine ERG-Sperre, freies Treten)."""
    lines = []
    for item in workout.items:
        if isinstance(item, Repeat) and not item.work.max_effort:
            on, off = item.work, item.rest
            lines.append(
                f'<IntervalsT Repeat="{item.count}" OnDuration="{on.duration_s}" '
                f'OffDuration="{off.duration_s}" OnPower="{_pct(sum(on.power) / 2)}" '
                f'OffPower="{_pct(sum(off.power) / 2)}"/>'
            )
        elif isinstance(item, Repeat):
            for _ in range(item.count):
                lines.append(_zwo_step(item.work))
                lines.append(_zwo_step(item.rest))
        else:
            lines.append(_zwo_step(item))
    body = "\n".join(f"    {line}" for line in lines)
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        "<workout_file>\n"
        "  <author>SaddleQuest</author>\n"
        f"  <name>{escape(name)}</name>\n"
        f"  <description>{escape(description)}</description>\n"
        "  <sportType>bike</sportType>\n"
        "  <tags>\n"
        f"    <tag name={quoteattr(workout.quest_type.value)}/>\n"
        "  </tags>\n"
        "  <workout>\n"
        f"{body}\n"
        "  </workout>\n"
        "</workout_file>\n"
    )
    return xml.encode("utf-8")


# --- ERG / MRC (Textformat, „CompuTrainer") ---------------------------------------
# Von fast allen Indoor-Apps und Trainer-Programmen gelesen (TrainerRoad, Rouvy,
# Golden Cheetah, Kinomap, Wahoo-App, intervals.icu …). Jede Zeile ist ein Punkt
# „Minute  Wert"; ein Schritt sind zwei Punkte (Anfang und Ende), gleiche Werte =
# Stufe, unterschiedliche = Rampe. MRC rechnet in Prozent der FTP, ERG in Watt.


def _flat_steps(workout: Workout) -> list[Step]:
    steps: list[Step] = []
    for item in workout.items:
        if isinstance(item, Repeat):
            for _ in range(item.count):
                steps.extend((item.work, item.rest))
        else:
            steps.append(item)
    return steps


def _step_levels(step: Step) -> tuple[float, float]:
    """(Anfang, Ende) als Anteil der FTP: Aufwärmen steigt, Ausrollen fällt."""
    low, high = step.power
    if step.max_effort:
        return WORKOUT_SPRINT_POWER, WORKOUT_SPRINT_POWER
    if step.intensity is Intensity.WARMUP:
        return low, high
    if step.intensity is Intensity.COOLDOWN:
        return high, low
    mid = (low + high) / 2
    return mid, mid


def _computrainer(workout: Workout, name: str, *, ftp_w: float | None) -> bytes:
    unit = "WATTS" if ftp_w else "PERCENT"
    clean = " ".join(name.split())  # keine Zeilenumbrüche im Kopf
    header = ["[COURSE HEADER]", "VERSION = 2", "UNITS = ENGLISH",
              f"DESCRIPTION = {clean}", f"FILE NAME = {clean}"]
    if ftp_w:
        header.append(f"FTP = {round(ftp_w)}")
    header += [f"MINUTES {unit}", "[END COURSE HEADER]", "[COURSE DATA]"]
    rows = []
    t = 0.0
    for step in _flat_steps(workout):
        start, end = _step_levels(step)
        if ftp_w:
            start, end = round(start * ftp_w), round(end * ftp_w)
        else:
            start, end = round(start * 100), round(end * 100)
        rows.append(f"{t:.2f}\t{start}")
        t += step.duration_s / 60
        rows.append(f"{t:.2f}\t{end}")
    lines = header + rows + ["[END COURSE DATA]", ""]
    return "\r\n".join(lines).encode("utf-8")


def to_mrc(workout: Workout, name: str) -> bytes:
    """MRC: Leistung in Prozent der FTP, die App setzt ihre eigene FTP ein."""
    return _computrainer(workout, name, ftp_w=None)


def to_erg(workout: Workout, name: str, *, ftp_w: float) -> bytes:
    """ERG: Leistung in Watt aus der FTP (für Smart-Trainer im ERG-Modus)."""
    if ftp_w <= 0:
        raise ValueError("ERG braucht eine FTP")
    return _computrainer(workout, name, ftp_w=ftp_w)


# --- intervals.icu-Textformat -------------------------------------------------------
# intervals.icu beschreibt Workouts als Text: je Schritt eine Zeile
# „- <Text> <Dauer> <Ziel>", Wiederholungen als „Nx"-Zeile vor ihrem Block,
# Blöcke durch Leerzeilen getrennt. Ziele relativ zur Schwelle, die intervals.icu
# selbst kennt: „95-105%" (FTP) oder „94-102% LTHR" (Schwellen-HF). Daraus baut
# intervals.icu das Gerät-Workout für Garmin, Wahoo, Coros, Karoo …


def _icu_duration(seconds: int) -> str:
    minutes, secs = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    parts = [f"{hours}h" if hours else "", f"{minutes}m" if minutes else "", f"{secs}s" if secs else ""]
    return "".join(parts) or "0s"


def _icu_pct(band: Band) -> str:
    low, high = (round(f * 100) for f in band)
    return f"{low}%" if low == high else f"{low}-{high}%"


def _icu_step(step: Step, labels: Mapping[StepLabel, str], target: Target) -> str:
    cue = " ".join(labels[step.label].split())
    duration = _icu_duration(step.duration_s)
    if target is Target.HR and step.hr is not None and not step.max_effort:
        goal = f"{_icu_pct(step.hr)} LTHR"
    elif step.intensity in (Intensity.WARMUP, Intensity.COOLDOWN):
        start, end = _step_levels(step)
        goal = f"ramp {round(start * 100)}-{round(end * 100)}%"
    else:
        goal = _icu_pct(step.power)
    return f"- {cue} {duration} {goal}"


def to_intervals_text(
    workout: Workout, labels: Mapping[StepLabel, str], *, target: Target, note: str = ""
) -> str:
    """Workout als intervals.icu-Beschreibung. ``target`` HR → Pulsbereiche (%
    LTHR), sonst Leistung (% FTP); Vollsprints immer als Leistung. ``note`` steht
    als Freitext oben (z. B. die Quest-Erklärung)."""
    blocks: list[str] = []
    if note.strip():
        # Freitext darf nicht wie ein Schritt aussehen.
        blocks.append("\n".join(line.lstrip("- ").strip() for line in note.strip().splitlines()))
    for item in workout.items:
        if isinstance(item, Repeat):
            blocks.append(
                f"{item.count}x\n"
                f"{_icu_step(item.work, labels, target)}\n"
                f"{_icu_step(item.rest, labels, target)}"
            )
        else:
            blocks.append(_icu_step(item, labels, target))
    return "\n\n".join(blocks) + "\n"
