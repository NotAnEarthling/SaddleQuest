"""Form-Stufen-Einstufung: W/kg an der Schwelle, geschlechts- und altersangepasst.

PROJECT.md §6: Sechs Stufen, hinterlegt mit Leistung pro Kilo an der Schwelle.
Geschlechts- und Altersanpassung sind NICHT verhandelbar (Prinzip §3.1) —
sonst werden fitte Frauen und ältere Fahrer fälschlich als „Neuling" gelabelt.

Altersanpassung als Mechanismus statt 20 Tabellen: die tatsächlichen W/kg
werden vor dem Bänder-Vergleich mit einem Age-Grading-Faktor multipliziert
(Referenz 20–34 Jahre = 1,00), wie in der Masters-Leichtathletik.

Wichtig (PROJECT.md §16): Das Alter zählt NUR hier für die Einstufung,
niemals im Watt-Modell. Und hier zählt das FAHRERgewicht allein —
das Physik-Modell rechnet dagegen mit dem Gesamtgewicht inkl. Rad.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum

from .constants import AGE_GRADING_FACTORS, FORM_STUFE_UPPER_BOUNDS_WKG, Sex


class FormStufe(IntEnum):
    """Die sechs Form-Stufen (§6). Namen sind Arbeitstitel; die Struktur zählt."""

    NEULING = 1
    WANDERER = 2
    PFADFINDER = 3
    VETERAN = 4
    GRENZGAENGER = 5
    LEGENDE = 6


def age_grading_factor(age_years: int) -> float:
    """Age-Grading-Faktor für den W/kg-Vergleich (Referenz 20–34 J. = 1,00)."""
    if age_years <= 0:
        raise ValueError(f"Alter muss positiv sein, war {age_years}")
    factor = AGE_GRADING_FACTORS[0][1]
    for min_age, f in AGE_GRADING_FACTORS:
        if age_years >= min_age:
            factor = f
    return factor


def graded_wkg(ftp_w: float, rider_weight_kg: float, age_years: int) -> float:
    """Age-graded W/kg an der Schwelle — die Vergleichsgröße für die Bänder."""
    if ftp_w <= 0:
        raise ValueError(f"FTP muss positiv sein, war {ftp_w}")
    if rider_weight_kg <= 0:
        raise ValueError(f"Fahrergewicht muss positiv sein, war {rider_weight_kg}")
    return ftp_w / rider_weight_kg * age_grading_factor(age_years)


def classify_form_stufe(
    ftp_w: float, rider_weight_kg: float, sex: Sex, age_years: int
) -> FormStufe:
    """Ordnet einen Fahrer anhand age-graded W/kg einer Form-Stufe zu.

    Beispiel aus §6: 55-Jähriger mit real 3,0 W/kg → 3,0 · 1,16 = 3,48
    → Pfadfinder statt Wanderer.
    """
    wkg = graded_wkg(ftp_w, rider_weight_kg, age_years)
    upper_bounds = FORM_STUFE_UPPER_BOUNDS_WKG[sex]
    for stufe, upper in zip(FormStufe, upper_bounds):
        if wkg < upper:
            return stufe
    return FormStufe.LEGENDE


@dataclass(frozen=True, slots=True)
class SubStufe:
    """Unterstufe innerhalb der Form-Stufe (§6): 18 sichtbare Schritte.

    `division` zählt absteigend wie in League/Rocket League: 3 = III
    (Einstieg in die Stufe), 1 = I (kurz vor dem Aufstieg). `progress`
    ist der Form-XP-Balken innerhalb der Unterstufe (0–1).
    """

    stufe: FormStufe
    division: int  # 3 | 2 | 1
    progress: float  # 0..1


def _band_bounds(stufe: FormStufe, sex: Sex) -> tuple[float, float]:
    """W/kg-Unter-/Obergrenze der Stufe. Randregeln (Startwerte, §21):
    Neuling beginnt bei 0; Legende (nach oben offen) bekommt einen
    synthetischen Deckel in der Breite des Grenzgänger-Bands, damit auch
    dort III→II→I erlebbar bleibt (darüber: Legende I, Balken voll)."""
    upper_bounds = FORM_STUFE_UPPER_BOUNDS_WKG[sex]
    lower = 0.0 if stufe is FormStufe.NEULING else upper_bounds[stufe - 2]
    if stufe is FormStufe.LEGENDE:
        upper = upper_bounds[-1] + (upper_bounds[-1] - upper_bounds[-2])
    else:
        upper = upper_bounds[stufe - 1]
    return lower, upper


def classify_sub_stufe(
    ftp_w: float, rider_weight_kg: float, sex: Sex, age_years: int
) -> SubStufe:
    """Stufe + Unterstufe + Form-XP-Balken — immer ein nahes nächstes Ziel (§6)."""
    stufe = classify_form_stufe(ftp_w, rider_weight_kg, sex, age_years)
    lower, upper = _band_bounds(stufe, sex)
    wkg = graded_wkg(ftp_w, rider_weight_kg, age_years)
    frac = min(1.0, max(0.0, (wkg - lower) / (upper - lower)))
    third = min(2, int(frac * 3))  # 0 | 1 | 2 innerhalb des Bands
    return SubStufe(
        stufe=stufe,
        division=3 - third,
        progress=min(1.0, frac * 3 - third),
    )
