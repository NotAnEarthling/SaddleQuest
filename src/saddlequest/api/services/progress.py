"""Spiegel-Status: Level, FTP/LTHR, Aufnahmeprüfung, Belohnung je Fahrt.

Teil der Service-Schicht (api/services/, s. dortiges __init__.py)."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from datetime import date
from pathlib import Path


from ...core.classification import (
    classify_sub_stufe,
    graded_wkg,
)
from ...core.constants import (
    FITNESS_TIME_CONSTANT_DAYS,
    ONBOARDING_RIDES,
    QUEST_WINDY_DAY_MIN_MS,
    Sex,
)
from ...core.ftp import BestEfforts, estimate_ftp_w
from ...core.hr import (
    estimate_lthr,
)
from ...core.pmc import current_fitness, mana_share
from ...core.progression import character_progress
from ...core.quests import (
    recovery_gate_active,
)
from ...core.terrain import (
    Terrain,
    TerrainProfile,
    TerrainSample,
    classify_location_terrain,
    classify_terrain,
)
from ...db.models import Ride as RideRow
from ...db.models import User as UserRow

from .bikes import (
    user_is_ebike_only,
)
from .history import (
    _daily_load,
    _skill_totals,
    _suggested_focus,
    user_calibration,
)
from . import extern

logger = logging.getLogger(__name__)


def qualifying_rides(rides: Sequence[RideRow]) -> list[RideRow]:
    """Fahrten, die für die Aufnahmeprüfung zählen: mindestens 20 Minuten (§7).

    Die Quest verlangt wörtlich „Runden von je mindestens 20 Minuten", und §7
    stuft über die beste 5-/20-Min-Anstrengung ein. Drei Vier-Minuten-Runden
    ergeben keine 20-Min-Anstrengung und damit keine Kapazitäts-Aussage — sie
    dürfen die Prüfung nicht bestehen.

    `best_20min_w is None` heißt genau das: Die Fahrt war zu kurz für das
    20-Min-Fenster (core/scoring.best_effort_w). Kein zweiter Schwellenwert,
    der auseinanderlaufen könnte.

    Kurze Fahrten werden trotzdem verbucht und bringen XP, sobald eine Schwelle
    bekannt ist — eine 10-Minuten-Runde ist echtes Fahren (§5). Sie zählt nur
    nicht als Prüfungs-Fahrt.
    """
    return [r for r in rides if r.best_20min_w is not None]


def ftp_for_classification(rides: Sequence[RideRow]) -> float | None:
    """FTP für die EINSTUFUNG — None, solange die Aufnahmeprüfung läuft (§7).

    Die eine Stelle, an der die Prüfung „bestanden" entschieden wird: So können
    Spiegel (user_status) und Coach (user_quests) sich nicht widersprechen.

    Getrennt von `user_ftp_w`, weil die FTP zwei Aufgaben hat. Fürs SCORING
    wird sie ab der ersten Fahrt gebraucht — sonst gäbe es keinen Effort-Score
    und damit keine XP, und §5 verlangt die Stolz-Achse ab Fahrt eins. Für die
    EINSTUFUNG dagegen fordert §7 drei Fahrten à 20 Minuten: „konservativ
    einstufen, schnell befördern".
    """
    if len(qualifying_rides(rides)) < ONBOARDING_RIDES:
        return None
    return user_ftp_w(rides)


#: Gesamt-Dauer [s], ab der eine E-Bike-Fahrt für die (dauerbasierte)
#: Aufnahmeprüfung zählt — dieselben 20 Minuten wie die Watt-Prüfung (§7).
_EBIKE_ONBOARDING_MIN_DURATION_S = 20 * 60


def qualifying_ebike_rides(rides: Sequence[RideRow]) -> list[RideRow]:
    """E-Bike-Fahrten, die die Aufnahmeprüfung über die DAUER bestehen (§13).

    E-Bikes haben kein 20-Min-Watt (best_20min_w None) und würden nie über
    qualifying_rides bestehen. Hier zählt stattdessen die **Gesamt-Dauer** der
    Fahrt: ≥20 Min unterwegs — bewusst NICHT die Bewegungszeit, sonst würden
    Ampel-/Kreuzungs-Stopps eine echte >20-Min-Runde unter die Schwelle drücken.
    Damit verhält sich die E-Bike-Aufnahme wie die Muskelrad-Prüfung, deren
    20-Min-Fenster ebenfalls über die verstrichene Zeit läuft (nicht die Bewegung).
    Fallback auf moving_time_s nur, falls die Bruttodauer ausnahmsweise fehlt."""
    return [
        r
        for r in rides
        if (r.duration_s or r.moving_time_s or 0.0) >= _EBIKE_ONBOARDING_MIN_DURATION_S
    ]


def onboarding_done(user: UserRow, rides: Sequence[RideRow]) -> bool:
    """Aufnahmeprüfung bestanden? (§7). Muskelrad: eine Schwelle steht
    (ftp_for_classification). Reiner E-Bike-Stall (§13): drei Fahrten à ≥20 Min —
    ohne Watt gibt es keinen Fitness-Rang, aber die Prüfung darf nicht ewig hängen
    bleiben. Sobald ein Muskelrad im Stall steht, gilt die Watt-Prüfung (die
    E-Bike-Fahrten steuern dann bloß Volumen bei)."""
    if user_is_ebike_only(user):
        return len(qualifying_ebike_rides(rides)) >= ONBOARDING_RIDES
    return ftp_for_classification(rides) is not None


def user_level(user: UserRow) -> int:
    """Aktuelles Charakter-Level (§5) — Grundlage für erspielbare Kosmetik (earned)."""
    rides = list(user.rides)
    return character_progress(_daily_load(rides), user.campaign_bonus_xp or 0.0).level


def user_ftp_w(rides: Sequence[RideRow]) -> float | None:
    """FTP aus den gespeicherten Bestwerten aller Fahrten (§7); None ohne Datenbasis."""
    best_5 = max((r.best_5min_w for r in rides if r.best_5min_w is not None), default=None)
    best_20 = max((r.best_20min_w for r in rides if r.best_20min_w is not None), default=None)
    if best_5 is None and best_20 is None:
        return None
    return estimate_ftp_w(BestEfforts(best_5min_w=best_5, best_20min_w=best_20))


def user_lthr(rides: Sequence[RideRow]) -> float | None:
    """Schwellen-HF [bpm] aus der besten 20-Min-HF aller Fahrten (§15); None ohne HF."""
    best = max((r.best_20min_hr for r in rides if r.best_20min_hr is not None), default=None)
    return estimate_lthr(best) if best is not None else None


def _terrain_profile(rides: Sequence[RideRow]) -> TerrainProfile:
    """Revier aus den Fahrten mit Höhendaten (§9 Gelände-Boss) — eine Quelle für
    Spiegel und Quest. Bestandsfahrten tragen ascent_m=None und fallen in
    classify_terrain heraus; bleibt keine Fahrt mit Höhen, ist das Revier
    unbekannt (terrain None)."""
    return classify_terrain(
        [
            TerrainSample(start_time=r.start_time, ascent_m=r.ascent_m, distance_m=r.distance_m)
            for r in rides
        ]
    )


def availability_of(user: UserRow) -> list[bool]:
    """Wöchentliche Verfügbarkeit als 7 Flags Mo…So (§9).

    Nicht gesetzt (leer/ungültig) → „jeden Tag frei" ([True]*7): Wer nichts
    einträgt, wird nicht eingeschränkt.
    """
    av = user.availability
    if isinstance(av, list) and len(av) == 7:
        return [bool(x) for x in av]
    return [True] * 7


def user_status(user: UserRow, today: date | None = None) -> dict:
    """Beide Achsen (§5) plus Formkurve für den Status-Endpoint:
    Charakter-Level (permanent) und Form-Stufe/Schwelle (lebendig)."""
    today = today or date.today()
    rides = list(user.rides)
    # XP laufen über die ROHE Last: die Stolz-Achse darf durch eine
    # RPE-Nachkalibrierung nie rückwirkend schrumpfen (§5 „sinkt nie").
    # Plus die Kampagnen-Belohnungs-XP (bewusste §5-Ausnahme, nur durch
    # verifiziertes Fahren verdient — siehe models.User.campaign_bonus_xp).
    progress = character_progress(_daily_load(rides), user.campaign_bonus_xp or 0.0)
    calibration = user_calibration(rides)
    terrain = _terrain_profile(rides)
    status: dict = {
        "ride_count": len(rides),
        "ftp_w": None,
        "lthr_bpm": user_lthr(rides),
        "wkg_age_graded": None,
        "form_stufe": None,
        "form_division": None,
        "form_progress": None,
        "fitness": None,
        "fatigue": None,
        "freshness": None,
        "mana": None,
        # Ohne Fahrten keine Bremse: nichts zu erholen (bleibt False, s. u.).
        "recovery_advised": False,
        "level": progress.level,
        "total_xp": progress.total_xp,
        "xp_into_level": progress.xp_into_level,
        "xp_for_next_level": progress.xp_for_next_level,
        "rpe_calibration": calibration,
        # Einschwing-Hinweis (§3/§9): Form (τ=42 d) startet bei 0 — in den
        # ersten Wochen ist das Mana strukturell niedrig, ohne dass der Körper
        # „leer" wäre. Solange die Historie kürzer ist als die Form-Zeitkonstante,
        # sagt der Spiegel dem Nutzer ehrlich, dass sich die Werte noch
        # einschwingen — statt die Zahl zu schönen (Mana-Diagnose 2026-07-17:
        # Coaching-Algorithmus bewusst NICHT angefasst).
        "form_ramp_up": bool(
            rides
            and (today - min(r.start_time.date() for r in rides)).days
            < FITNESS_TIME_CONSTANT_DAYS
        ),
        "skills": _skill_totals(rides),
        "focus": user.focus,
        # Vorschlag statt leerem Formular (§12): wohin die Arbeit bisher floss.
        # Beobachtung, keine Vorschrift — der Nutzer überstimmt sie jederzeit.
        "suggested_focus": _suggested_focus(rides),
        # Revier (§9 Gelände-Boss): der Spiegel zeigt, was er über dich weiß —
        # nicht nur versteckt im Quest-Titel. Der Median-hm/km und die Zahl der
        # zugrunde liegenden Fahrten machen die Ableitung nachprüfbar (§3) und
        # helfen später, die HÜGELIG-Schwelle an echten Bergdaten zu justieren.
        # null = unbekannt (nur Bestandsfahrten ohne Höhendaten).
        "terrain": (terrain.terrain.value if terrain.terrain is not None else None),
        "terrain_median_m_per_km": (
            round(terrain.median_m_per_km, 1) if terrain.median_m_per_km is not None else None
        ),
        "terrain_sample_size": terrain.sample_size,
        "availability": availability_of(user),
        "calendar_connected": bool(user.calendar_ics_url),
        # E-Bike-Explorer (§13): kein Watt-Fitness-Rang, aber echte Progression aus
        # Fahrzeit. Der Spiegel zeigt „Entdecker" statt „noch nicht eingestuft" —
        # aber NUR, wenn der ganze Stall E-Bike ist. Mit einem Muskelrad dabei ist
        # es die normale Liga, die Form-Stufe kommt aus den Muskelrad-Fahrten.
        "is_ebike": user_is_ebike_only(user),
        # Aufnahmeprüfung bestanden? Muskelrad über die Schwelle, E-Bike über die
        # Dauer (3× ≥20 Min) — die eine Wahrheit für Guard und Spiegel.
        "onboarding_done": onboarding_done(user, rides),
    }

    # Die gemessene Schwelle ist ab der ersten Fahrt ehrlich zeigbar — sie ist
    # eine Messung, kein Rang.
    status["ftp_w"] = user_ftp_w(rides)

    # Der RANG dagegen erst nach der Aufnahmeprüfung (§7: die ersten 3 Fahrten).
    ftp = ftp_for_classification(rides)
    if ftp is not None:
        age_years = today.year - user.birth_year
        status["wkg_age_graded"] = graded_wkg(ftp, user.rider_weight_kg, age_years)
        sub = classify_sub_stufe(ftp, user.rider_weight_kg, Sex(user.sex), age_years)
        status["form_stufe"] = sub.stufe.name
        status["form_division"] = sub.division
        status["form_progress"] = round(sub.progress, 4)

    # Coaching-Kennzahlen über die RPE-kalibrierte Last (§8: RPE korrigiert
    # den GPS-Schätzfehler über die Zeit).
    daily_load = _daily_load(rides, calibration)
    if daily_load:
        # `today` mitgeben: sonst zeigt der Spiegel den Stand der LETZTEN Fahrt
        # statt den von heute — nach einer Pause also Ermuedung, die laengst
        # abgeklungen ist (§3 „ehrlicher Spiegel", §5 Detraining).
        snapshot = current_fitness(daily_load, today)
        status["fitness"] = snapshot.fitness
        status["fatigue"] = snapshot.fatigue
        status["freshness"] = snapshot.freshness
        # Die Frische wird nur als Anteil 0..1 gezeigt — roh sagt eine
        # Differenz wie „0,8" niemandem etwas (§9).
        status["mana"] = round(mana_share(snapshot), 4)
        # Zieht die Übertrainings-Bremse (Gate 1) HEUTE an? Dieselbe Wahrheit wie
        # die Quest (recovery_gate_active) — so kommandiert der Spiegel „Rast" nur,
        # wenn die Quest wirklich auf Erholung stellt. In den ersten Wochen (PMC
        # noch am Einschwingen) ist die Bremse dormant: dann zeigt der Balken zwar
        # niedriges Mana, aber der Spiegel befiehlt keine Rast (kein Widerspruch
        # zum angebotenen Boss, §3).
        status["recovery_advised"] = recovery_gate_active(daily_load, today)
    return status


def ride_reward(user: UserRow, ride: RideRow, today: date | None = None) -> dict:
    """Was diese eine Fahrt gebracht/gekostet hat (§8/§9) — für die Belohnungs-Karte.

    Macht den ehrlichen Tradeoff sichtbar, OHNE das Scoring zu ändern: XP = der
    marginale (cap-bewusste) Beitrag dieser Fahrt zur permanenten Achse; Mana =
    Frische VOR vs. NACH der Fahrt (eine harte Fahrt spikt die Ermüdung → Mana
    sinkt). Beide auf denselben Basen wie der Spiegel: XP über die ROHE Last (§5),
    Mana über die RPE-kalibrierte (§8). „Ohne diese Fahrt" = dieselbe Rechnung mit
    aus dem Tag herausgerechnetem Fahrt-Beitrag.
    """
    today = today or date.today()
    rides = list(user.rides)
    rides_without = [r for r in rides if r.id != ride.id]
    bonus = user.campaign_bonus_xp or 0.0

    # XP: rohe Last (§5), marginaler Beitrag — der Tages-Cap (§14) steckt bereits drin.
    xp_with = character_progress(_daily_load(rides), bonus)
    xp_without = character_progress(_daily_load(rides_without), bonus)
    xp_earned = max(0.0, xp_with.total_xp - xp_without.total_xp)

    # Mana: RPE-kalibrierte Last, exakt wie im Spiegel. Frische vor vs. nach.
    load_with = _daily_load(rides, user_calibration(rides))
    load_without = _daily_load(rides_without, user_calibration(rides_without))
    mana_after = mana_share(current_fitness(load_with, today)) if load_with else 1.0
    mana_before = mana_share(current_fitness(load_without, today)) if load_without else 1.0

    effort = ride.effort_score
    return {
        "xp_earned": round(xp_earned, 1),
        "effort_score": round(effort, 1) if effort is not None else None,
        # Das Tages-Limit (§14) hat gebremst: roh hätte die Fahrt mehr gegeben.
        "xp_capped": bool(effort is not None and effort - xp_earned > 0.5),
        "mana_before": round(mana_before, 3),
        "mana_after": round(mana_after, 3),
        "level": xp_with.level,
        "leveled_up": bool(xp_with.level > xp_without.level),
    }


def _location_terrain(location: tuple[float, float], cache_dir: Path) -> Terrain | None:
    """Revier aus dem Höhen-Relief am Ort (§9), best-effort.

    Netzfehler → None: der Aufrufer fällt dann auf die fahrtenbasierte Ableitung
    zurück, statt zu scheitern."""
    try:
        relief = extern.fetch_relief(location[0], location[1], cache_dir)
    except (OSError, ValueError) as exc:
        logger.warning("Orts-Relief übersprungen (%s): %s", type(exc).__name__, exc)
        return None
    return classify_location_terrain(relief)


def _windy_today(location: tuple[float, float], cache_dir: Path, today: date) -> bool:
    """Weht am Ort heute kräftig Wind? (§9, für den Gegenwind-Boss) — best-effort."""
    try:
        forecasts = extern.fetch_forecast(location[0], location[1], 2, cache_dir)
    except (OSError, ValueError) as exc:
        logger.warning("Wind-Check übersprungen (%s): %s", type(exc).__name__, exc)
        return False
    day = next((f for f in forecasts if f.day == today), forecasts[0] if forecasts else None)
    return bool(day and day.windspeed_max_ms is not None and day.windspeed_max_ms >= QUEST_WINDY_DAY_MIN_MS)


# --- Kampagnen (§10 Typ 3) ---------------------------------------------------
