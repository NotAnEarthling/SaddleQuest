"""Gewichts-Check-in: fällig-Logik für die sanfte Erinnerung (PROJECT.md §16).

Veraltetes Fahrergewicht verzerrt leise die Watt-Schätzung (`total_mass_kg`
geht direkt in Rollwiderstand UND Steigungsterm ein, §8). Eine ÜBERSPRINGBARE
Erinnerung statt eines Pflicht-Quest-Gates — §4 "Gesundes Coaching ist Pflicht"
verbietet Zwang rund um ein körperbild-sensibles Thema wie Wiegen. Reine
Datums-Arithmetik, kein Zustand, keine DB.
"""

from __future__ import annotations

from datetime import datetime

from .constants import WEIGHT_CHECKIN_INTERVAL_DAYS


def weight_checkin_due(last_confirmed_at: datetime | None, now: datetime) -> bool:
    """Ist eine Gewichts-Bestätigung fällig?

    `None` (noch nie bestätigt — Bestandskonto von vor dieser Funktion) gilt
    als fällig: wir wissen es schlicht nicht, also lieber einmal fragen als
    eine falsche Sicherheit vorzutäuschen (§3).
    """
    if last_confirmed_at is None:
        return True
    return (now - last_confirmed_at).days >= WEIGHT_CHECKIN_INTERVAL_DAYS
