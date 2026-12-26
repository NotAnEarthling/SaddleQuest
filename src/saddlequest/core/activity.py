"""Ist diese Aktivität überhaupt eine Radfahrt? (PROJECT.md §3 „ehrlicher Spiegel")

Saddlequest ist ein Radsport-Coach. Eine Wanderung als Fahrt zu verbuchen
bricht §3 an mehreren Stellen zugleich: Die Physik (§8) rechnet mit Rad,
Rollwiderstand und Luftwiderstand; die Aufnahmeprüfung (§7) liest aus den
besten Momenten eine Kapazität und macht daraus einen Rang; die Erkundung
(§10 Typ 4) schreibt befahrenes Terrain unwiderruflich in die Historie. Zu
Fuß erzeugte Daten machen aus all dem eine Aussage über einen Radfahrer, die
nie gefahren wurde.

Zwei voneinander unabhängige Prüfungen, weil keine allein genügt:

1. METADATEN — präzise, wo sie da sind, blind bei offenem Vokabular. Es gibt
   keinen Standard: FIT hat ein Sport-Enum, TCX ein Sport-Attribut, GPX gar
   nichts Genormtes (Komoot schreibt "racebike", Strava "running" oder blanke
   Zahlen, Garmin wieder anders). Darum wird ausschließlich auf SICHER
   erkennbares Nicht-Rad abgelehnt; Unbekanntes gilt als Rad.
2. TEMPO — vokabularfrei, aber stumpf. Deckt genau die Lücke, die (1) offen
   lässt: die Wander-GPX ohne <type>. Bewusst KEIN Klassifikator, sondern ein
   Unmöglichkeits-Check an einem Extremwert (siehe CYCLING_MIN_BEST_MINUTE_MPS):
   Ein Durchschnittstempo würde Schiebepassagen, technische Trails und Touren
   mit Kind treffen — die schnellste Minute nicht.

Beide Prüfungen sind konservativ in dieselbe Richtung: im Zweifel annehmen.
Eine durchgerutschte Laufdatei kostet eine Fahrt; eine abgewiesene echte
Radfahrt kostet den Nutzer das Vertrauen (§7 „konservativ einstufen").
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from enum import Enum

from .constants import (
    CYCLING_MIN_BEST_MINUTE_MPS,
    CYCLING_SPEED_CHECK_WINDOW_S,
    CYCLING_SPORT_KEYWORDS,
    EBIKE_SPORT_PREFIXES,
    EBIKE_SPORT_SUBSTRINGS,
    MAX_PLAUSIBLE_AVG_SPEED_MPS,
    NON_CYCLING_SPORT_KEYWORDS,
)
from .models import Ride, TrackPoint
from .speed import best_window_speed_mps


class SportVerdict(Enum):
    """Was die Metadaten über die Sportart hergeben."""

    CYCLING = "cycling"
    NON_CYCLING = "non_cycling"
    UNKNOWN = "unknown"  # keine Angabe oder unbekanntes Vokabular


def sport_verdict(sport: str | None) -> SportVerdict:
    """Deutet die rohe Sportart-Angabe einer Datei.

    Rad-Stichwörter schlagen Nicht-Rad-Stichwörter: Sonst würde ein Wert wie
    "e_mtb" zwar korrekt als Rad erkannt, ein zusammengesetzter Wert wie
    "bike_run_brick" aber fälschlich abgewiesen. Die Reihenfolge ist die
    konservative Richtung (§7).
    """
    if sport is None:
        return SportVerdict.UNKNOWN
    value = sport.strip().lower()
    if not value:
        return SportVerdict.UNKNOWN
    if any(keyword in value for keyword in CYCLING_SPORT_KEYWORDS):
        return SportVerdict.CYCLING
    if any(keyword in value for keyword in NON_CYCLING_SPORT_KEYWORDS):
        return SportVerdict.NON_CYCLING
    return SportVerdict.UNKNOWN


def is_ebike_sport(sport: str | None) -> bool:
    """Deklariert die Datei ein E-Bike? (§6/§8: „gefährlichster Cheese-Vektor")

    Bewusst NUR die Deklaration, kein Tempo-/Steigungs-Detektor (der steht in
    §8 als späterer Zusatz): Wer sein E-Bike ehrlich deklariert — und Komoot/
    Strava tun das im Export automatisch —, dessen Motorwatt dürfen nicht als
    Beinarbeit zählen. „e_" wird als PRÄFIX geprüft, nicht als Substring:
    "ride_easy" enthält „e_", ist aber keins.

    False heißt „nicht als E-Bike deklariert", nicht „sicher muskelbetrieben" —
    die Lücke (undeklariertes E-Bike) schließt erst der Plausibilitäts-Detektor.
    """
    if sport is None:
        return False
    value = sport.strip().lower()
    if any(value.startswith(prefix) for prefix in EBIKE_SPORT_PREFIXES):
        return True
    if any(sub in value for sub in EBIKE_SPORT_SUBSTRINGS):
        return True
    return bool(_EBIKE_WORD.search(value))


#: Die „eBike"-Wortfamilie MIT Wortgrenze davor: Stravas "EBikeRide" wird
#: kleingeschrieben zu "ebikeride" (Treffer am Wortanfang), "EMountainBikeRide"
#: zu "emountainbikeride". Die Grenze davor ist der Punkt der Übung: „racebike"
#: enthält "ebike" mitten im Wort (rac-EBIKE) und ist KEIN E-Bike — ein nackter
#: Substring-Test würde Komoots normales Rennrad zum E-Bike machen.
_EBIKE_WORD = re.compile(r"(?:^|[^a-z0-9])e[-_ ]?(?:bike|mtb|mountainbike)")


def best_minute_speed_mps(points: Sequence[TrackPoint]) -> float | None:
    """Schnellstes 60-s-Mittel der Fahrt [m/s]; None, wenn zu kurz zum Urteilen.

    Dieselbe Rechnung wie die Höchstgeschwindigkeit (speed.py), nur mit
    grobem Maßstab: Fünf Sekunden zeigen den Sprint, sechzig entlarven eine
    Wanderung. Liefert die Serie kein Urteil, wird angenommen statt abgewiesen
    (§7: im Zweifel für den Fahrer).
    """
    return best_window_speed_mps(points, CYCLING_SPEED_CHECK_WINDOW_S)


def implausible_avg_speed_mps(distance_m: float, duration_s: float) -> float | None:
    """Der zu hohe Brutto-Schnitt [m/s], falls die Fahrt unmöglich schnell ist —
    sonst None.

    Ein Unmöglichkeits-Check wie CYCLING_MIN_BEST_MINUTE_MPS, nur nach oben: Der
    Brutto-Schnitt (Distanz ÷ Gesamtdauer) übersteigt, was ein Mensch auf dem Rad
    je fährt → die Datei ist kaputt/fehlskaliert oder stammt von einem Fahrzeug.
    Ohne Dauer gibt es kein Urteil (dann wird angenommen, nicht abgewiesen, §7).
    """
    if duration_s <= 0:
        return None
    avg = distance_m / duration_s
    return avg if avg > MAX_PLAUSIBLE_AVG_SPEED_MPS else None


def non_cycling_reason(ride: Ride) -> str | None:
    """None = als Radfahrt annehmen. Sonst: Begründung der Ablehnung für den Nutzer.

    Sagen die Metadaten eindeutig „Rad", wird das Tempo NICHT mehr geprüft:
    Der Tempo-Riegel existiert allein, um die Lücke des offenen Vokabulars zu
    schließen. Wo eine belastbare Angabe vorliegt, wäre er nur eine zweite
    Chance auf einen Fehlalarm — etwa bei einer echten Fahrt mit langer
    Schiebepassage.
    """
    verdict = sport_verdict(ride.sport)
    if verdict is SportVerdict.NON_CYCLING:
        return (
            f"Die Datei deklariert die Sportart „{ride.sport}“ — das ist keine "
            "Radfahrt. Saddlequest verbucht nur Fahrten mit dem Rad, weil "
            "Einstufung und Quests sonst auf Werten beruhen würden, die nie "
            "erfahren wurden."
        )
    if verdict is SportVerdict.CYCLING:
        return None

    if ride.indoor and not any((p.speed_mps or 0.0) > 0 for p in ride.points):
        # Rolle ohne Tempo (reine Watt-/Puls-Aufzeichnung): Es gibt nichts, woran
        # der Tempo-Riegel urteilen könnte — 0 km/h hieße hier „nicht gemessen",
        # nicht „gewandert". Im Zweifel annehmen (§7).
        return None
    best = best_minute_speed_mps(ride.points)
    if best is not None and best < CYCLING_MIN_BEST_MINUTE_MPS:
        kmh = f"{best * 3.6:.1f}".replace(".", ",")  # deutsches Dezimalkomma
        return (
            f"Die Aktivität kommt in ihrer schnellsten Minute auf {kmh} km/h — "
            "das ist Schrittgeschwindigkeit, kein Radfahren. Sieht nach einer "
            "Wanderung oder einem Lauf aus; als Fahrt verbucht würde sie deine "
            "Einstufung verfälschen."
        )
    return None
