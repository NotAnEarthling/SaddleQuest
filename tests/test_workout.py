"""Workout-Export (core/workout): Tagesquest → Schrittfolge → FIT/ZWO.

Die FIT-Dateien werden mit fitdecode (derselbe Decoder wie beim Fahrt-Upload)
zurückgelesen, inklusive CRC-Prüfung — so ist das Format gegen eine unabhängige
Implementierung des FIT-Profils geprüft."""

from __future__ import annotations

import io
import xml.etree.ElementTree as ET
from datetime import UTC, datetime

import fitdecode
import pytest

from saddlequest.core.classification import FormStufe
from saddlequest.core.constants import (
    WORKOUT_SPRINT_REST_MIN,
    WORKOUT_SPRINT_S,
    WORKOUT_THRESHOLD_HR_BAND,
    WORKOUT_THRESHOLD_POWER_BAND,
    ZONE2_HR_BAND,
)
from saddlequest.core.quests import (
    SwapKind,
    _hill_boss,
    _interval_quest,
    _long_ride,
    _onboarding,
    _recovery,
    _sprint_ambush,
    _zone2,
    exploration_quest,
    quest_variant,
    QuestType,
)
from saddlequest.core.workout import (
    Repeat,
    Step,
    StepLabel,
    Target,
    build_workout,
    to_fit,
    to_zwo,
)

LABELS = {label: label.value for label in StepLabel}
CREATED = datetime(2026, 12, 25, 8, 0, tzinfo=UTC)


def _steps(data: bytes) -> tuple[dict, list[dict]]:
    workout: dict = {}
    steps: list[dict] = []
    with fitdecode.FitReader(io.BytesIO(data), check_crc=fitdecode.CrcCheck.RAISE) as reader:
        for frame in reader:
            if not isinstance(frame, fitdecode.FitDataMessage):
                continue
            values = {f.name: f.value for f in frame.fields}
            if frame.name == "workout":
                workout = values
            elif frame.name == "workout_step":
                steps.append(values)
            elif frame.name == "file_id":
                assert values["type"] == "workout"
    return workout, steps


# --- Schrittfolge ---------------------------------------------------------------


def test_grundlage_haelt_die_quest_dauer_genau_ein():
    """Auf- und Abwärmen liegen INNERHALB der Quest-Minuten (die Quest zählt die
    ganze Fahrt); der Hauptteil liegt in Zone 2."""
    workout = build_workout(_zone2(FormStufe.VETERAN, "x", minutes=90))
    assert workout is not None
    assert workout.total_s == 90 * 60
    labels = [s.label for s in workout.items]
    assert labels == [StepLabel.WARMUP, StepLabel.ENDURANCE, StepLabel.COOLDOWN]
    main = workout.items[1]
    assert isinstance(main, Step) and main.hr == ZONE2_HR_BAND


def test_kurze_grundlage_ohne_extra_schritte():
    workout = build_workout(_zone2(FormStufe.NEULING, "x", minutes=30))
    assert workout is not None
    assert len(workout.items) == 1 and workout.total_s == 30 * 60


def test_fernritt_und_erholung():
    long = build_workout(_long_ride(FormStufe.PFADFINDER, "x"))
    assert long is not None and long.total_s == 150 * 60
    rest = build_workout(_recovery("x"))
    assert rest is not None and rest.total_s == 30 * 60
    assert rest.items[0].label is StepLabel.RECOVERY


@pytest.mark.parametrize(
    ("quest", "label", "rest_min"),
    [
        (_hill_boss(FormStufe.VETERAN, "x"), StepLabel.THRESHOLD, None),
        (_interval_quest(QuestType.SWEET_SPOT, FormStufe.VETERAN, "x"), StepLabel.SWEET_SPOT, 5),
        (_interval_quest(QuestType.VO2MAX, FormStufe.VETERAN, "x"), StepLabel.VO2MAX, None),
    ],
)
def test_intervalle_wie_im_quest_text(quest, label, rest_min):
    """Anzahl, Länge und Pause entsprechen genau dem, was die Quest verspricht."""
    workout = build_workout(quest)
    assert workout is not None
    count, minutes = quest.intervals
    repeat = workout.items[1]
    assert isinstance(repeat, Repeat)
    assert repeat.count == count
    assert repeat.work.label is label and repeat.work.duration_s == minutes * 60
    assert repeat.rest.duration_s == (rest_min or minutes) * 60
    assert workout.items[0].label is StepLabel.WARMUP
    assert workout.items[2].label is StepLabel.COOLDOWN


def test_sprint_hinterhalt_vollsprints_ohne_obergrenze():
    quest = _sprint_ambush(FormStufe.WANDERER, "x")
    workout = build_workout(quest)
    assert workout is not None
    repeat = workout.items[1]
    assert isinstance(repeat, Repeat)
    assert repeat.count == quest.params["sprints"]
    assert repeat.work.max_effort and repeat.work.duration_s == WORKOUT_SPRINT_S
    assert repeat.rest.duration_s == WORKOUT_SPRINT_REST_MIN * 60


def test_getauschte_variante_wird_exportiert():
    """Kürzer getauscht → das Workout folgt der Variante, nicht dem Vorschlag."""
    boss = _hill_boss(FormStufe.VETERAN, "x")
    shorter = quest_variant(boss, SwapKind.SHORTER, FormStufe.VETERAN)
    assert shorter is not None
    repeat = build_workout(shorter).items[1]
    assert isinstance(repeat, Repeat)
    assert (repeat.count, repeat.work.duration_s // 60) == shorter.intervals


def test_quests_ohne_feste_einheit_haben_kein_workout():
    assert build_workout(_onboarding(1)) is None
    assert build_workout(exploration_quest()) is None


# --- FIT ------------------------------------------------------------------------


def test_fit_pulsziele_in_bpm_aus_der_lthr():
    """Eigene Pulsbereiche: bpm + 100 (FIT-Profil); Wiederholung als
    repeat_until_steps_cmplt zurück auf das erste Intervall."""
    quest = _hill_boss(FormStufe.VETERAN, "x")
    count, minutes = quest.intervals
    data = to_fit(build_workout(quest), "Der Hügel-Boss", LABELS,
                  target=Target.HR, lthr_bpm=160, created=CREATED)
    workout, steps = _steps(data)
    assert workout["wkt_name"] == "Der Hügel-Boss"
    assert workout["sport"] == "cycling"
    assert workout["num_valid_steps"] == len(steps) == 5
    work = steps[1]
    assert work["wkt_step_name"] == "threshold"
    assert work["duration_time"] == minutes * 60
    assert work["target_type"] == "heart_rate"
    low, high = (round(f * 160) for f in WORKOUT_THRESHOLD_HR_BAND)
    assert (work["custom_target_heart_rate_low"], work["custom_target_heart_rate_high"]) == (
        low + 100, high + 100,
    )
    repeat = steps[3]
    assert repeat["duration_type"] == "repeat_until_steps_cmplt"
    assert repeat["duration_step"] == 1
    assert repeat["repeat_steps"] == count


def test_fit_wattziele_aus_der_ftp():
    data = to_fit(build_workout(_hill_boss(FormStufe.VETERAN, "x")), "Boss", LABELS,
                  target=Target.POWER, ftp_w=250, created=CREATED)
    _, steps = _steps(data)
    work = steps[1]
    assert work["target_type"] == "power"
    low, high = (round(f * 250) for f in WORKOUT_THRESHOLD_POWER_BAND)
    assert (work["custom_target_power_low"], work["custom_target_power_high"]) == (
        low + 1000, high + 1000,
    )


def test_fit_sprint_bleibt_offen_auch_mit_puls():
    data = to_fit(build_workout(_sprint_ambush(FormStufe.VETERAN, "x")), "Sprint", LABELS,
                  target=Target.HR, lthr_bpm=160, created=CREATED)
    _, steps = _steps(data)
    assert steps[1]["wkt_step_name"] == "sprint"
    assert steps[1]["target_type"] == "open"
    assert steps[2]["target_type"] == "heart_rate"  # die Pause schon


def test_fit_ohne_ziele_nur_zeiten():
    data = to_fit(build_workout(_zone2(FormStufe.VETERAN, "x", minutes=60)), "Z2", LABELS,
                  target=Target.NONE, created=CREATED)
    _, steps = _steps(data)
    assert {s["target_type"] for s in steps} == {"open"}
    assert sum(s["duration_time"] for s in steps) == 60 * 60


def test_fit_braucht_die_passende_schwelle():
    workout = build_workout(_zone2(FormStufe.VETERAN, "x"))
    with pytest.raises(ValueError):
        to_fit(workout, "x", LABELS, target=Target.HR, created=CREATED)
    with pytest.raises(ValueError):
        to_fit(workout, "x", LABELS, target=Target.POWER, created=CREATED)


def test_fit_langer_name_wird_sauber_gekuerzt():
    """Umlaute werden nicht mitten im Zeichen abgeschnitten."""
    name = "Ä" * 40
    data = to_fit(build_workout(_recovery("x")), name, LABELS, target=Target.NONE, created=CREATED)
    workout, _ = _steps(data)
    assert workout["wkt_name"] == "Ä" * 15


# --- ZWO ------------------------------------------------------------------------


def test_zwo_intervalle_und_sprints():
    boss = _hill_boss(FormStufe.VETERAN, "x")
    count, minutes = boss.intervals
    root = ET.fromstring(to_zwo(build_workout(boss), "Boss & Co", "Text <3"))
    assert root.findtext("name") == "Boss & Co"
    assert root.findtext("sportType") == "bike"
    elems = list(root.find("workout"))
    assert [e.tag for e in elems] == ["Warmup", "IntervalsT", "Cooldown"]
    assert elems[1].get("Repeat") == str(count)
    assert elems[1].get("OnDuration") == str(minutes * 60)
    assert float(elems[1].get("OnPower")) == pytest.approx(1.0)

    sprint = _sprint_ambush(FormStufe.VETERAN, "x")
    root = ET.fromstring(to_zwo(build_workout(sprint), "Sprint"))
    tags = [e.tag for e in root.find("workout")]
    assert tags.count("MaxEffort") == sprint.params["sprints"]


# --- MRC / ERG ------------------------------------------------------------------


def _course(data: bytes) -> tuple[list[str], list[tuple[float, float]]]:
    text = data.decode()
    head, rest = text.split("[COURSE DATA]")
    body = rest.split("[END COURSE DATA]")[0]
    points = [tuple(float(x) for x in line.split("\t")) for line in body.strip().splitlines()]
    return head.splitlines(), points


def test_mrc_prozent_und_gesamtdauer():
    from saddlequest.core.workout import to_mrc

    boss = _hill_boss(FormStufe.VETERAN, "x")
    workout = build_workout(boss)
    head, points = _course(to_mrc(workout, "Boss"))
    assert "MINUTES PERCENT" in head
    assert points[0][0] == 0.0
    assert points[-1][0] == pytest.approx(workout.total_s / 60)
    # Zeiten steigen nie rückwärts, Schwelle bei ~100 %.
    assert all(b[0] >= a[0] for a, b in zip(points, points[1:]))
    assert 100.0 in {p[1] for p in points}


def test_erg_watt_aus_der_ftp_und_sprint_mit_zahl():
    from saddlequest.core.workout import to_erg

    sprint = build_workout(_sprint_ambush(FormStufe.VETERAN, "x"))
    head, points = _course(to_erg(sprint, "Sprint", ftp_w=200))
    assert "FTP = 200" in head and "MINUTES WATTS" in head
    assert 300.0 in {p[1] for p in points}  # 150 % von 200 W
    with pytest.raises(ValueError):
        to_erg(sprint, "x", ftp_w=0)


# --- intervals.icu --------------------------------------------------------------


def test_intervals_text_puls_und_leistung():
    from saddlequest.core.workout import to_intervals_text

    boss = _hill_boss(FormStufe.VETERAN, "x")
    count, minutes = boss.intervals
    text = to_intervals_text(build_workout(boss), LABELS, target=Target.HR, note="- Hinweis")
    blocks = text.strip().split("\n\n")
    assert blocks[0] == "Hinweis"  # Freitext ohne Schritt-Strich
    assert blocks[2].splitlines() == [
        f"{count}x",
        f"- threshold {minutes}m 94-102% LTHR",
        f"- easy {minutes}m 65-80% LTHR",
    ]
    sprint = to_intervals_text(build_workout(_sprint_ambush(FormStufe.VETERAN, "x")), LABELS,
                               target=Target.HR)
    assert "- sprint 15s 150%" in sprint  # Sprint immer als Leistung
    power = to_intervals_text(build_workout(_zone2(FormStufe.VETERAN, "x", minutes=90)), LABELS,
                              target=Target.POWER)
    assert "- warmup 10m ramp 50-70%" in power
    assert "- endurance 1h15m 56-75%" in power


def test_intervals_adapter_auth_und_upsert(monkeypatch):
    """Basic-Auth mit Benutzer API_KEY, Athlet 0, Bulk-Upsert mit external_id."""
    import base64
    import json
    from datetime import date

    from saddlequest.adapters import intervals_icu

    seen = {}

    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self):
            return b"[]"

    def fake_urlopen(req, timeout):
        seen["url"] = req.full_url
        seen["auth"] = req.get_header("Authorization")
        seen["body"] = json.loads(req.data)
        return _Resp()

    monkeypatch.setattr(intervals_icu.urllib.request, "urlopen", fake_urlopen)
    intervals_icu.push_planned_workout("k3y", date(2026, 12, 28), "Boss", "- 5m 95%", "sq-1")
    assert seen["url"].endswith("/athlete/0/events/bulk?upsert=true")
    assert base64.b64decode(seen["auth"].split()[1]) == b"API_KEY:k3y"
    event = seen["body"][0]
    assert event["category"] == "WORKOUT" and event["type"] == "Ride"
    assert event["start_date_local"] == "2026-12-28T00:00:00"
    assert event["external_id"] == "sq-1"
