"""Tests für die Form-Stufen-Einstufung (Phase A, PROJECT.md §6)."""

import pytest

from saddlequest.core.classification import (
    FormStufe,
    age_grading_factor,
    classify_form_stufe,
    graded_wkg,
)
from saddlequest.core.constants import Sex


# --- Age-Grading-Faktoren (§6-Tabelle) ------------------------------------------


@pytest.mark.parametrize(
    ("age", "expected"),
    [
        (19, 0.98),
        (20, 1.00),
        (34, 1.00),
        (37, 1.02),
        (42, 1.05),
        (47, 1.08),
        (52, 1.12),
        (55, 1.16),
        (61, 1.21),
        (65, 1.27),
        (72, 1.27),  # 65+ bleibt 1,27
    ],
)
def test_age_grading_faktoren(age, expected):
    assert age_grading_factor(age) == pytest.approx(expected)


def test_ungueltiges_alter():
    with pytest.raises(ValueError):
        age_grading_factor(0)


# --- Das Beispiel aus PROJECT.md §6 direkt ---------------------------------------


def test_beispiel_55_jaehriger_wird_pfadfinder():
    # Real 3,0 W/kg (z. B. 210 W / 70 kg) → age-graded 3,48 → Pfadfinder.
    assert graded_wkg(210.0, 70.0, 55) == pytest.approx(3.48)
    assert classify_form_stufe(210.0, 70.0, Sex.MALE, 55) is FormStufe.PFADFINDER


def test_gleicher_fahrer_mit_30_ist_wanderer():
    # Ohne Altersbonus bleibt 3,0 W/kg im Wanderer-Band (2,5–3,1).
    assert classify_form_stufe(210.0, 70.0, Sex.MALE, 30) is FormStufe.WANDERER


# --- Bänder Männer/Frauen (§6) ----------------------------------------------------


@pytest.mark.parametrize(
    ("wkg", "expected"),
    [
        (2.49, FormStufe.NEULING),
        (2.5, FormStufe.WANDERER),  # Bandgrenze gehört zur höheren Stufe
        (3.0, FormStufe.WANDERER),
        (3.1, FormStufe.PFADFINDER),
        (4.0, FormStufe.VETERAN),
        (4.5, FormStufe.GRENZGAENGER),
        (5.2, FormStufe.LEGENDE),
    ],
)
def test_baender_maenner_referenzalter(wkg, expected):
    # 70-kg-Fahrer, 30 Jahre (Faktor 1,00): FTP = wkg · 70.
    assert classify_form_stufe(wkg * 70.0, 70.0, Sex.MALE, 30) is expected


def test_frauen_baender_15_prozent_niedriger():
    # 3,2 W/kg mit 30: Frau → Veteran (Band 3,1–3,7), Mann → Pfadfinder (3,1–3,7
    # beginnt erst bei 3,1; 3,2 liegt dort am Bandanfang).
    assert classify_form_stufe(3.2 * 60.0, 60.0, Sex.FEMALE, 30) is FormStufe.VETERAN
    assert classify_form_stufe(3.2 * 60.0, 60.0, Sex.MALE, 30) is FormStufe.PFADFINDER


def test_fairness_aelterer_fahrer_nie_schlechter_eingestuft():
    # Gleiche absolute Leistung: der Ältere darf nie schlechter dastehen (§3.1).
    for wkg in (2.0, 2.8, 3.5, 4.5):
        young = classify_form_stufe(wkg * 70.0, 70.0, Sex.MALE, 25)
        old = classify_form_stufe(wkg * 70.0, 70.0, Sex.MALE, 60)
        assert old >= young


# --- Validierung -------------------------------------------------------------------


def test_ungueltige_eingaben():
    with pytest.raises(ValueError):
        graded_wkg(0.0, 70.0, 30)
    with pytest.raises(ValueError):
        graded_wkg(200.0, 0.0, 30)
