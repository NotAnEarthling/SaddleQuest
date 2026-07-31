"""Charakter-Level & XP: die permanente Stolz-Achse (PROJECT.md §5).

Strikt getrennt von der Form-Stufe (classification.py): das Level wächst nur
und sinkt nie — Lebensleistung statt Tagesform. XP = Effort-Score-Punkte
(Verdienst-Ökonomie, §11: ausschließlich durch echtes Fahren, unkäuflich),
gedeckelt durch den Tages-XP-Cap (§14, Übertrainings-Bremse).

Bewusst NICHT gespeichert, sondern aus den verbuchten Fahrten abgeleitet
(wie alle Kennzahlen): Fahrten kommen nur hinzu, also kann das Level nie
sinken — die „sinkt nie"-Garantie ist strukturell, kein gepflegter Zustand.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date

from .constants import DAILY_XP_CAP, XP_LEVEL_BASE, XP_LEVEL_EXPONENT


@dataclass(frozen=True, slots=True)
class CharacterProgress:
    """Stand der permanenten Achse: Level + Fortschritt zum nächsten."""

    level: int  # startet für ALLE bei 1 (frische Heldenreise, §5)
    total_xp: float
    xp_into_level: float  # bereits gesammelt seit Erreichen des Levels
    xp_for_next_level: float  # Breite des aktuellen Level-Abschnitts


def daily_xp(daily_load: Mapping[date, float]) -> dict[date, float]:
    """XP je Kalendertag: Effort-Score-Summe, gedeckelt (§14 Tages-XP-Cap)."""
    return {d: min(score, DAILY_XP_CAP) for d, score in daily_load.items() if score > 0}


def xp_threshold(level: int) -> float:
    """Kumulierte XP, um `level` zu erreichen (Level 1 = 0 XP)."""
    if level < 1:
        raise ValueError(f"Level beginnt bei 1, war {level}")
    return XP_LEVEL_BASE * (level - 1) ** XP_LEVEL_EXPONENT


def level_for_xp(total_xp: float) -> int:
    """Level zu einem XP-Stand — Umkehrung der Kurve, dann abrunden."""
    if total_xp < 0:
        raise ValueError(f"XP können nicht negativ sein: {total_xp}")
    level = 1 + int((total_xp / XP_LEVEL_BASE) ** (1.0 / XP_LEVEL_EXPONENT))
    # Rundungskante der Potenz-Umkehr absichern: exakt auf der Schwelle zählt das Level.
    while xp_threshold(level + 1) <= total_xp:
        level += 1
    while level > 1 and xp_threshold(level) > total_xp:
        level -= 1
    return level


def character_progress(
    daily_load: Mapping[date, float], bonus_xp: float = 0.0
) -> CharacterProgress:
    """Fahrt-Historie rein → Level-Stand raus (für Status-Endpoint & Spiegel).

    `bonus_xp` ist eine bewusste §5-Ausnahme (Kampagnen-Meilenstein-Belohnung,
    §10 Typ 3): Sie kommt nicht direkt aus einer einzelnen Fahrt, ist aber nur
    durch verifiziertes Fahren verdienbar — ein Aufschlag auf echte Arbeit, kein
    Shortcut. Wächst nur, darum bleibt die „Level sinkt nie"-Garantie erhalten.
    """
    total = sum(daily_xp(daily_load).values()) + max(0.0, bonus_xp)
    level = level_for_xp(total)
    floor = xp_threshold(level)
    return CharacterProgress(
        level=level,
        total_xp=total,
        xp_into_level=total - floor,
        xp_for_next_level=xp_threshold(level + 1) - floor,
    )
