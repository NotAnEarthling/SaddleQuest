"""Auto-Skilling: Skillpunkte fließen dahin, wo echte Leistung erbracht wurde (§12).

Der Charakter spiegelt, wer man wirklich ist: Climber-Punkte gibt es nur für
echte Kletterarbeit, Sprinter-Punkte nur für echte anaerobe Spitzen — grinden
ohne die Leistung ist unmöglich (Integrität, §12). Die Aufteilung ist
physik-ehrlich statt Etiketten-Raterei:

- **Climber:** Anteil der Hubarbeit (m·g·Höhenmeter) an der Gesamtarbeit.
- **Sprinter:** Anteil der Arbeit in Momenten über SPRINT_INTENSITY_FACTOR × FTP —
  aber nur in KURZEN Läufen (≤ SPRINT_MAX_RUN_S): ein Sprint ist anaerobe
  Kurzleistung, kein Dauerzustand.
- **Rouleur:** der Rest — ruhige, lange Arbeit ist genau sein Terrain.

Die Skillpunkte einer Fahrt = Effort-Score × Anteil, damit die Vergabe das
Anti-KOM-Prinzip erbt (§3.1: relativ zur eigenen Schwelle, nie absolut).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime

from .constants import (
    ASCENT_DEADBAND_M,
    GRAVITY_MPS2,
    SPRINT_INTENSITY_FACTOR,
    SPRINT_MAX_RUN_S,
    SPRINT_SMOOTHING_WINDOW_S,
    SkillTree,
)
from .models import TrackPoint
from .series import resample_1hz, rolling_mean


def total_ascent_m(points: Sequence[TrackPoint]) -> float:
    """Summe der Anstiege [m] mit Totband gegen GPS-Höhenrauschen.

    Ein Anstieg zählt erst, wenn er seit dem letzten lokalen Tiefpunkt
    ASCENT_DEADBAND_M übersteigt — sonst summiert Meter-Jitter Phantom-
    Höhenmeter zusammen. Punkte ohne Höhe werden übersprungen.
    """
    ascent = 0.0
    valley: float | None = None  # Tiefpunkt des laufenden Anstiegs
    peak: float | None = None  # Hochpunkt des laufenden Anstiegs
    climbing = True
    for point in points:
        ele = point.elevation_m
        if ele is None:
            continue
        if valley is None or peak is None:
            valley = peak = ele
            continue
        if climbing:
            if ele > peak:
                peak = ele
            elif peak - ele > ASCENT_DEADBAND_M:
                # Wende nach unten: den abgeschlossenen Anstieg verbuchen.
                if peak - valley > ASCENT_DEADBAND_M:
                    ascent += peak - valley
                climbing = False
                valley = ele
        else:
            if ele < valley:
                valley = ele
            elif ele - valley > ASCENT_DEADBAND_M:
                climbing = True  # Wende nach oben: neuer Anstieg ab `valley`.
                peak = ele
    if climbing and peak is not None and valley is not None and peak - valley > ASCENT_DEADBAND_M:
        ascent += peak - valley
    return ascent


def _sprint_work_j(smoothed_w: Sequence[float], threshold_w: float) -> float:
    """Sprint-Arbeit [J]: Summe der Läufe über der Schwelle, die KURZ genug sind.

    Ein Lauf = zusammenhängende Sekunden mit geglätteter Leistung über der
    Schwelle. Läufe länger als SPRINT_MAX_RUN_S zählen KOMPLETT nicht: Wer die
    „Sprint"-Leistung eine halbe Minute und länger hält, sprintet nicht — das
    ist Dauerarbeit oder (häufiger, §8) ein Rückenwind-Artefakt der windblinden
    GPS-Physik. Gemessen an echten Brandenburg-Fahrten: 46-s-„Sprints" auf
    Touren ohne einen einzigen Antritt. Konservativ den ganzen Lauf verwerfen
    statt nur den Überhang — ein 46-s-Lauf ist auch in seinen ersten 30
    Sekunden kein Antritt gewesen.
    """
    work = 0.0
    run: list[float] = []
    for w in smoothed_w:
        if w > threshold_w:
            run.append(w)
            continue
        if run and len(run) <= SPRINT_MAX_RUN_S:
            work += sum(run)
        run = []
    if run and len(run) <= SPRINT_MAX_RUN_S:
        work += sum(run)
    return work


def skill_shares(
    points: Sequence[TrackPoint],
    power_w: Sequence[float],
    times: Sequence[datetime],
    ftp_w: float,
    total_mass_kg: float,
) -> dict[SkillTree, float]:
    """Anteil jedes Trees an der Arbeit einer Fahrt (Summe = 1, sofern Arbeit da).

    `power_w`/`times` in der Konvention von `physics.estimate_ride_power`.
    Sprint-Arbeit wird über ein kurzes Fenster geglättet erkannt, damit echte
    Antritte zählen, einzelne GPS-Spitzen aber nicht.
    """
    if ftp_w <= 0:
        raise ValueError(f"FTP muss positiv sein, war {ftp_w}")
    if total_mass_kg <= 0:
        raise ValueError(f"Gesamtgewicht muss positiv sein, war {total_mass_kg}")

    per_second = resample_1hz(power_w, times)
    total_work_j = sum(per_second)
    if total_work_j <= 0:
        return {tree: 0.0 for tree in SkillTree}

    smoothed = rolling_mean(per_second, SPRINT_SMOOTHING_WINDOW_S)
    sprint_threshold_w = SPRINT_INTENSITY_FACTOR * ftp_w
    sprint_work_j = _sprint_work_j(smoothed, sprint_threshold_w)
    sprint_share = min(1.0, sprint_work_j / total_work_j)

    climb_work_j = total_mass_kg * GRAVITY_MPS2 * total_ascent_m(points)
    # Überschneidung (Sprint am Steilstück) geht an den Sprint — nie > 100 %.
    climb_share = min(climb_work_j / total_work_j, 1.0 - sprint_share)

    return {
        SkillTree.CLIMBER: climb_share,
        SkillTree.SPRINTER: sprint_share,
        SkillTree.ROULEUR: 1.0 - climb_share - sprint_share,
    }


def skill_points(effort_score: float, shares: dict[SkillTree, float]) -> dict[SkillTree, float]:
    """Skillpunkte einer Fahrt: Effort-Score × Anteil je Tree (§11: Verdienst)."""
    return {tree: effort_score * shares.get(tree, 0.0) for tree in SkillTree}


def suggested_focus(skills: Mapping[SkillTree, float]) -> SkillTree | None:
    """Der Tree, in den bisher die meiste Arbeit floss — als Fokus-Vorschlag (§12).

    BEOBACHTUNG, KEINE VORSCHRIFT. Der Fokus ist ein Wunsch („ich will …
    werden"), und Wünsche kann keine App messen — sie hinterlassen keine
    GPS-Spur. Messbar ist nur die Neigung: wohin die Arbeit bisher tatsächlich
    floss. Daraus wird ein Vorschlag, den der Nutzer bestätigt oder
    überstimmt — das erspart ihm das leere Formular, ohne ihm die Entscheidung
    abzunehmen.

    Ausdrücklich NICHT der schwächste Tree: Welche Schwäche man abstellen
    will, ist erst recht ein Wunsch. Und ausdrücklich nicht die
    Trainingsphase (Grundlage vs. Intensität) — die ist eine Zustandsfrage
    aus Form und Frische (§9), keine Deklaration.

    None, wenn es nichts zu beobachten gibt (keine Fahrten, keine Arbeit).
    Gleichstand geht an den ersten Tree in Enum-Reihenfolge, damit der
    Vorschlag deterministisch bleibt.
    """
    best: SkillTree | None = None
    best_points = 0.0
    for tree in SkillTree:
        points = skills.get(tree, 0.0)
        if points > best_points:
            best = tree
            best_points = points
    return best
