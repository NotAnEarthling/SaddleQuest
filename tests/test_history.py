"""Tests für die Verlaufskurve (core/history.py, PROJECT.md §3/§5)."""

from datetime import date, timedelta

import pytest

from saddlequest.core.constants import SkillTree
from saddlequest.core.history import (
    Bucket,
    RideSummary,
    bucket_start,
    build_history,
    daily_load,
)

_MONTAG = date(2026, 6, 1)  # 1. Juni 2026 ist ein Montag


def _fahrt(day: date, score: float = 100.0, **kw) -> RideSummary:
    return RideSummary(
        day=day,
        effort_score=kw.get("effort_score", score),
        distance_m=kw.get("distance_m", 30_000.0),
        duration_s=kw.get("duration_s", 3600.0),
        best_20min_w=kw.get("best_20min_w", 200.0),
        normalized_power_w=kw.get("normalized_power_w", 150.0),
        moving_time_s=kw.get("moving_time_s", 3000.0),
        top_speed_mps=kw.get("top_speed_mps", 12.0),
        skill_points=kw.get(
            "skill_points",
            {SkillTree.CLIMBER: 20.0, SkillTree.SPRINTER: 20.0, SkillTree.ROULEUR: 60.0},
        ),
    )


# --- Verdichtung ---------------------------------------------------------------


def test_tages_bucket_ist_der_tag_selbst():
    assert bucket_start(date(2026, 6, 3), Bucket.DAY) == date(2026, 6, 3)


def test_wochen_bucket_beginnt_montags():
    assert bucket_start(date(2026, 6, 3), Bucket.WEEK) == _MONTAG  # Mittwoch
    assert bucket_start(_MONTAG, Bucket.WEEK) == _MONTAG
    assert bucket_start(date(2026, 6, 7), Bucket.WEEK) == _MONTAG  # Sonntag


def test_monats_bucket_beginnt_am_ersten():
    assert bucket_start(date(2026, 6, 30), Bucket.MONTH) == date(2026, 6, 1)


def test_monatssprung_ueber_februar_im_schaltjahr():
    # Der 28.+4-Tage-Trick muss auch im Schaltjahr tragen.
    punkte = build_history(
        [_fahrt(date(2024, 1, 15)), _fahrt(date(2024, 3, 15))],
        Bucket.MONTH,
        today=date(2024, 3, 20),
    )
    assert [p.day for p in punkte] == [
        date(2024, 1, 1),
        date(2024, 2, 1),
        date(2024, 3, 1),
    ]


# --- Ehrlichkeit ---------------------------------------------------------------


def test_ohne_fahrten_keine_kurve():
    assert build_history([], Bucket.DAY, today=_MONTAG) == []


def test_kurve_laeuft_bis_heute_und_zeigt_detraining():
    # Der Kern der Jahresansicht: Wer aufhoert, muss fallen sehen. Ohne
    # Auffuellen endete die Kurve bei der letzten Fahrt und behauptete ewig die
    # Form von damals (§3: „auch Rueckschlaege").
    punkte = build_history(
        [_fahrt(_MONTAG, score=300.0)],
        Bucket.DAY,
        today=_MONTAG + timedelta(days=120),
    )
    assert punkte[-1].day == _MONTAG + timedelta(days=120)
    assert punkte[0].fitness > punkte[-1].fitness
    assert punkte[-1].fitness < 1.0  # nach vier Monaten praktisch zerfallen
    assert punkte[-1].ride_count == 0


def test_pausen_werden_nicht_uebersprungen():
    # Eine Luecke ist Teil der Wahrheit — die Kurve darf sie nicht wegkuerzen.
    punkte = build_history(
        [_fahrt(_MONTAG), _fahrt(_MONTAG + timedelta(days=30))],
        Bucket.DAY,
        today=_MONTAG + timedelta(days=30),
    )
    assert len(punkte) == 31
    assert sum(1 for p in punkte if p.ride_count == 0) == 29


def test_leerer_zeitraum_behaelt_seinen_bestand():
    # Keine Fahrt in der Woche heisst nicht „keine Form" — nur keine neue Last.
    punkte = build_history(
        [_fahrt(_MONTAG)], Bucket.WEEK, today=_MONTAG + timedelta(days=14)
    )
    assert len(punkte) == 3
    assert punkte[2].ride_count == 0
    assert punkte[2].load == 0.0
    assert punkte[2].fitness > 0.0  # Form ist da, sie zerfaellt nur
    assert punkte[2].fitness < punkte[0].fitness


# --- Bestand vs. Fluss ---------------------------------------------------------


def test_fluss_wird_summiert():
    punkte = build_history(
        [_fahrt(_MONTAG), _fahrt(_MONTAG + timedelta(days=2))],
        Bucket.WEEK,
        today=_MONTAG + timedelta(days=6),
    )
    assert len(punkte) == 1
    assert punkte[0].load == pytest.approx(200.0)
    assert punkte[0].distance_m == pytest.approx(60_000.0)
    assert punkte[0].duration_s == pytest.approx(7200.0)
    assert punkte[0].ride_count == 2


def test_bestand_ist_das_ende_des_zeitraums_nicht_das_mittel():
    # Ein Wochenmittel wuerde die Spitze wegbuegeln. Gefragt ist: Wo stand ich
    # am Ende dieser Woche?
    fahrten = [_fahrt(_MONTAG), _fahrt(_MONTAG + timedelta(days=2))]
    heute = _MONTAG + timedelta(days=6)
    tage = build_history(fahrten, Bucket.DAY, today=heute)
    woche = build_history(fahrten, Bucket.WEEK, today=heute)
    assert woche[0].fitness == pytest.approx(tage[-1].fitness)
    assert woche[0].fatigue == pytest.approx(tage[-1].fatigue)


def test_bestwert_ist_das_maximum_im_zeitraum():
    punkte = build_history(
        [
            _fahrt(_MONTAG, best_20min_w=180.0),
            _fahrt(_MONTAG + timedelta(days=1), best_20min_w=240.0),
            _fahrt(_MONTAG + timedelta(days=2), best_20min_w=200.0),
        ],
        Bucket.WEEK,
        today=_MONTAG + timedelta(days=6),
    )
    assert punkte[0].best_20min_w == pytest.approx(240.0)


def test_bestwert_darf_fallen():
    # DAS ist der Unterschied zur Schwelle (max ueber ALLE Fahrten, ein
    # Hoechststand). Pro Zeitraum gemessen darf die Staerke sinken — sonst
    # waere der Graph eine Treppe, die nie runtergeht.
    punkte = build_history(
        [
            _fahrt(_MONTAG, best_20min_w=250.0),
            _fahrt(_MONTAG + timedelta(days=7), best_20min_w=150.0),
        ],
        Bucket.WEEK,
        today=_MONTAG + timedelta(days=13),
    )
    assert punkte[0].best_20min_w == pytest.approx(250.0)
    assert punkte[1].best_20min_w == pytest.approx(150.0)


def test_ohne_lange_fahrt_kein_bestwert():
    punkte = build_history([_fahrt(_MONTAG, best_20min_w=None)], Bucket.DAY, today=_MONTAG)
    assert punkte[0].best_20min_w is None


def test_skillpunkte_sind_kumuliert_und_steigen_nur():
    punkte = build_history(
        [_fahrt(_MONTAG), _fahrt(_MONTAG + timedelta(days=7))],
        Bucket.WEEK,
        today=_MONTAG + timedelta(days=14),  # Montag der dritten Woche
    )
    assert punkte[0].skills[SkillTree.ROULEUR] == pytest.approx(60.0)
    assert punkte[1].skills[SkillTree.ROULEUR] == pytest.approx(120.0)
    # Dritte Woche ohne Fahrt: Die Stolz-Achse haelt (§5 „sinkt nie").
    assert punkte[2].ride_count == 0
    assert punkte[2].skills[SkillTree.ROULEUR] == pytest.approx(120.0)


# --- Tempo und Watt ------------------------------------------------------------


def test_spitze_ist_das_maximum_im_zeitraum():
    punkte = build_history(
        [
            _fahrt(_MONTAG, top_speed_mps=11.0),
            _fahrt(_MONTAG + timedelta(days=2), top_speed_mps=16.0),
        ],
        Bucket.WEEK,
        today=_MONTAG + timedelta(days=6),
    )
    assert punkte[0].top_speed_mps == pytest.approx(16.0)


def test_netto_schnitt_rechnet_ueber_den_ganzen_zeitraum():
    # Nicht das Mittel der Einzelschnitte: Sonst zaehlte eine 5-km-Runde so
    # viel wie eine 100-km-Tour.
    punkte = build_history(
        [
            _fahrt(_MONTAG, distance_m=10_000.0, moving_time_s=1000.0),  # 10 m/s
            _fahrt(_MONTAG + timedelta(days=1), distance_m=90_000.0, moving_time_s=9000.0),
        ],
        Bucket.WEEK,
        today=_MONTAG + timedelta(days=6),
    )
    assert punkte[0].avg_speed_mps == pytest.approx(10.0)
    assert punkte[0].moving_time_s == pytest.approx(10_000.0)


def test_bestandsfahrten_ohne_bewegungszeit_verfaelschen_den_schnitt_nicht():
    # Fahrten von vor der Einfuehrung haben keine Bewegungszeit. Wuerde ihre
    # Strecke trotzdem in den Zaehler fliessen, schoesse der Schnitt hoch —
    # eine erfundene Zahl (§3). Sie bleiben komplett draussen.
    punkte = build_history(
        [
            _fahrt(_MONTAG, distance_m=10_000.0, moving_time_s=1000.0),  # 10 m/s
            _fahrt(_MONTAG + timedelta(days=1), distance_m=90_000.0, moving_time_s=None),
        ],
        Bucket.WEEK,
        today=_MONTAG + timedelta(days=6),
    )
    assert punkte[0].avg_speed_mps == pytest.approx(10.0)


def test_ohne_bewegungszeit_kein_schnitt():
    punkte = build_history(
        [_fahrt(_MONTAG, moving_time_s=None, top_speed_mps=None)],
        Bucket.DAY,
        today=_MONTAG,
    )
    assert punkte[0].avg_speed_mps is None
    assert punkte[0].top_speed_mps is None


def test_watt_ist_das_mittel_der_fahrten():
    # Intensitaet: „wie hart waren meine Fahrten" — gemittelt, nicht summiert.
    punkte = build_history(
        [
            _fahrt(_MONTAG, normalized_power_w=100.0),
            _fahrt(_MONTAG + timedelta(days=2), normalized_power_w=200.0),
        ],
        Bucket.WEEK,
        today=_MONTAG + timedelta(days=6),
    )
    assert punkte[0].normalized_power_w == pytest.approx(150.0)


def test_leerer_zeitraum_hat_kein_tempo():
    punkte = build_history(
        [_fahrt(_MONTAG)], Bucket.WEEK, today=_MONTAG + timedelta(days=14)
    )
    assert punkte[2].avg_speed_mps is None
    assert punkte[2].top_speed_mps is None
    assert punkte[2].normalized_power_w is None
    assert punkte[2].moving_time_s == 0.0


# --- Ausschnitt ----------------------------------------------------------------


def test_ausschnitt_aendert_die_werte_nicht():
    # Die Formkurve ist eine Gedaechtnisgroesse: Wer sie erst ab `since`
    # rechnete, bekaeme am linken Rand falsche Werte. Der Ausschnitt darf
    # deshalb nur schneiden, nie neu rechnen.
    fahrten = [_fahrt(_MONTAG + timedelta(days=i * 7)) for i in range(8)]
    heute = _MONTAG + timedelta(days=56)
    voll = build_history(fahrten, Bucket.WEEK, today=heute)
    kurz = build_history(
        fahrten, Bucket.WEEK, today=heute, since=heute - timedelta(days=14)
    )

    assert len(kurz) < len(voll)
    for punkt in kurz:
        passend = next(p for p in voll if p.day == punkt.day)
        assert punkt.fitness == pytest.approx(passend.fitness)
        assert punkt.skills[SkillTree.ROULEUR] == pytest.approx(
            passend.skills[SkillTree.ROULEUR]
        )


# --- Tageslast -----------------------------------------------------------------


def test_tageslast_summiert_mehrere_fahrten():
    zwei = [_fahrt(_MONTAG, score=40.0), _fahrt(_MONTAG, score=60.0)]
    assert daily_load(zwei) == {_MONTAG: pytest.approx(100.0)}


def test_fahrt_ohne_score_zaehlt_nicht_zur_last():
    assert daily_load([_fahrt(_MONTAG, effort_score=None)]) == {}
