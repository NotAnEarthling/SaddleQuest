"""Workout-Export: die heutige Tagesquest als Datei für Radcomputer und Apps.

Verdrahtet den reinen Kern (core/workout) mit Nutzerdaten: welche Quest heute
gilt (festgeschrieben, ggf. getauscht), welche Schwellen bekannt sind (FTP,
LTHR) und ob überhaupt Wattmessung vorliegt. Die Schrittnamen auf dem Gerät
werden hier übersetzt; der Kern liefert nur Schlüssel.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime

from ...core.quests import Quest
from ...core.workout import (
    StepLabel,
    Target,
    build_workout,
    to_erg,
    to_fit,
    to_intervals_text,
    to_mrc,
    to_zwo,
)
from ...db.models import User as UserRow
from . import extern
from .progress import user_ftp_w, user_lthr
from .quests import user_quests

#: Schrittnamen je Sprache (Gerätedisplays sind schmal: kurz halten).
_LABELS: dict[str, dict[StepLabel, str]] = {
    "de": {
        StepLabel.WARMUP: "Aufwärmen", StepLabel.COOLDOWN: "Ausrollen",
        StepLabel.ENDURANCE: "Grundlage", StepLabel.RECOVERY: "Ganz locker",
        StepLabel.THRESHOLD: "Schwelle", StepLabel.SWEET_SPOT: "Sweet Spot",
        StepLabel.VO2MAX: "VO2max", StepLabel.SPRINT: "Vollsprint",
        StepLabel.EASY: "Locker",
    },
    "en": {
        StepLabel.WARMUP: "Warm-up", StepLabel.COOLDOWN: "Cool-down",
        StepLabel.ENDURANCE: "Endurance", StepLabel.RECOVERY: "Very easy",
        StepLabel.THRESHOLD: "Threshold", StepLabel.SWEET_SPOT: "Sweet spot",
        StepLabel.VO2MAX: "VO2max", StepLabel.SPRINT: "All-out sprint",
        StepLabel.EASY: "Easy",
    },
    "fr": {
        StepLabel.WARMUP: "Échauffement", StepLabel.COOLDOWN: "Retour au calme",
        StepLabel.ENDURANCE: "Endurance", StepLabel.RECOVERY: "Très facile",
        StepLabel.THRESHOLD: "Seuil", StepLabel.SWEET_SPOT: "Sweet spot",
        StepLabel.VO2MAX: "VO2max", StepLabel.SPRINT: "Sprint à fond",
        StepLabel.EASY: "Facile",
    },
    "es": {
        StepLabel.WARMUP: "Calentamiento", StepLabel.COOLDOWN: "Vuelta a la calma",
        StepLabel.ENDURANCE: "Fondo", StepLabel.RECOVERY: "Muy suave",
        StepLabel.THRESHOLD: "Umbral", StepLabel.SWEET_SPOT: "Sweet spot",
        StepLabel.VO2MAX: "VO2max", StepLabel.SPRINT: "Sprint a tope",
        StepLabel.EASY: "Suave",
    },
}


def _labels(lang: str) -> dict[StepLabel, str]:
    return _LABELS.get(lang.split("-")[0].lower(), _LABELS["en"])


def _has_power_meter(user: UserRow) -> bool:
    """Gibt es Fahrten mit echter Wattmessung (Powermeter oder Smart-Trainer)?
    Ohne sie zeigt der Radcomputer keine Watt an — dann bieten wir keine Wattziele."""
    return any(r.score_source == "power" for r in user.rides)


@dataclass(frozen=True, slots=True)
class WorkoutTargets:
    targets: list[str]  # angebotene FIT-Ziele, Reihenfolge = Empfehlung
    default: str


def workout_targets(user: UserRow) -> WorkoutTargets:
    """Welche Zielbereiche ein FIT-Workout für diesen Nutzer haben kann.

    Puls zuerst, wenn es eine Schwellen-HF gibt und keinen Powermeter (der
    häufigste Fall: Radcomputer + Brustgurt); mit Powermeter sind Watt genauer
    und reagieren sofort. „none" (nur Zeiten) geht immer."""
    rides = list(user.rides)
    has_hr = user_lthr(rides) is not None
    has_power = _has_power_meter(user) and user_ftp_w(rides) is not None
    targets = []
    if has_power:
        targets.append(Target.POWER.value)
    if has_hr:
        targets.append(Target.HR.value)
    targets.append(Target.NONE.value)
    return WorkoutTargets(targets=targets, default=targets[0])


def workout_formats(targets: WorkoutTargets) -> list[str]:
    """Dateiformate: FIT (Radcomputer), ZWO/MRC (Indoor-Apps, relativ zur FTP der
    App) und ERG (Watt) nur, wenn es eine gemessene FTP gibt."""
    formats = ["fit", "zwo", "mrc"]
    if Target.POWER.value in targets.targets:
        formats.append("erg")
    return formats


def workout_export_info(user: UserRow, quest: Quest) -> dict | None:
    """Für QuestsOut: Exportoptionen der heutigen Quest, oder None (kein Workout)."""
    workout = build_workout(quest)
    if workout is None:
        return None
    targets = workout_targets(user)
    return {
        "formats": workout_formats(targets),
        "targets": targets.targets,
        "default_target": targets.default,
        "total_min": round(workout.total_s / 60),
        "intervals_connected": bool(user.intervals_api_key),
    }


class WorkoutExportError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True, slots=True)
class WorkoutFile:
    content: bytes
    filename: str
    media_type: str


def export_daily_workout(
    session,
    user: UserRow,
    fmt: str,
    target: str,
    title: str,
    lang: str,
    today: date | None = None,
    now: datetime | None = None,
) -> WorkoutFile:
    """Die heutige (festgeschriebene, ggf. getauschte) Quest als FIT, ZWO, MRC oder ERG."""
    today = today or date.today()
    quest: Quest = user_quests(user, today, session=session)["daily"]
    workout = build_workout(quest)
    if workout is None:
        raise WorkoutExportError("no_workout")
    name = title.strip() or quest.title
    stem = f"saddlequest-{today.isoformat()}-{quest.quest_type.value.replace('_', '-')}"
    if fmt == "zwo":
        # Die Klartext-Beschreibung gibt es nur auf Deutsch (Fallback des Kerns).
        description = quest.workout if lang.lower().startswith("de") else ""
        return WorkoutFile(to_zwo(workout, name, description), f"{stem}.zwo", "application/xml")
    if fmt == "mrc":
        return WorkoutFile(to_mrc(workout, name), f"{stem}.mrc", "text/plain")
    if fmt == "erg":
        if "erg" not in workout_formats(workout_targets(user)):
            raise WorkoutExportError("target_unavailable")
        content = to_erg(workout, name, ftp_w=user_ftp_w(list(user.rides)) or 0.0)
        return WorkoutFile(content, f"{stem}.erg", "text/plain")
    if fmt != "fit":
        raise WorkoutExportError("unknown_format")
    try:
        tgt = Target(target)
    except ValueError as exc:
        raise WorkoutExportError("unknown_target") from exc
    if tgt.value not in workout_targets(user).targets:
        raise WorkoutExportError("target_unavailable")
    rides = list(user.rides)
    content = to_fit(
        workout,
        name,
        _labels(lang),
        target=tgt,
        ftp_w=user_ftp_w(rides) if tgt is Target.POWER else None,
        lthr_bpm=user_lthr(rides) if tgt is Target.HR else None,
        created=now or datetime.now(UTC),
    )
    return WorkoutFile(content, f"{stem}.fit", "application/vnd.ant.fit")


# --- intervals.icu (Entscheidung des Nutzers 28.12.2026) ------------------------
# Für Radcomputer ohne Datei-Import: Die Quest geht als geplantes Workout in den
# intervals.icu-Kalender, intervals.icu reicht sie an die Geräte weiter.


def connect_intervals(session, user: UserRow, api_key: str) -> str:
    """Schlüssel prüfen (wirft IntervalsError) und speichern; gibt den
    Athletennamen zurück."""
    name = extern.intervals_check_key(api_key)
    user.intervals_api_key = api_key
    session.commit()
    return name


def disconnect_intervals(session, user: UserRow) -> None:
    user.intervals_api_key = None
    session.commit()


def push_daily_workout_to_intervals(
    session, user: UserRow, target: str, title: str, lang: str, today: date | None = None
) -> None:
    """Die heutige Quest als geplantes Workout an intervals.icu senden.

    Ziele relativ zur Schwelle, die intervals.icu für den Nutzer kennt (FTP bzw.
    LTHR dort). Erneutes Senden am selben Tag ersetzt das Workout (upsert)."""
    if not user.intervals_api_key:
        raise WorkoutExportError("intervals_not_connected")
    today = today or date.today()
    quest: Quest = user_quests(user, today, session=session)["daily"]
    workout = build_workout(quest)
    if workout is None:
        raise WorkoutExportError("no_workout")
    try:
        tgt = Target(target)
    except ValueError as exc:
        raise WorkoutExportError("unknown_target") from exc
    # Die Quest-Erklärung gibt es als Klartext nur auf Deutsch (Fallback des Kerns).
    note = quest.workout if lang.lower().startswith("de") else ""
    description = to_intervals_text(workout, _labels(lang), target=tgt, note=note)
    extern.intervals_push_workout(
        user.intervals_api_key,
        today,
        title.strip() or quest.title,
        description,
        f"saddlequest-{today.isoformat()}",
    )
