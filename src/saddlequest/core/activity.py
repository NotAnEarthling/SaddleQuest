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

from collections.abc import Sequence
from enum import Enum

from .constants import (
    CYCLING_MIN_BEST_MINUTE_MPS,
    CYCLING_SPEED_CHECK_WINDOW_S,
    CYCLING_SPORT_KEYWORDS,
    MAX_PLAUSIBLE_SPEED_MPS,
    MAX_SEGMENT_GAP_S,
    NON_CYCLING_SPORT_KEYWORDS,
)

# best_effort_w ist trotz des Namens eine generische Bestwert-Funktion über ein
# rollendes Fenster (api/services.py nutzt sie bereits für Herzfrequenz) — sie
# resampelt auf 1 Hz und liefert None, wenn die Fahrt kürzer als das Fenster
# ist. Genau das ist hier der „zu kurz zum Urteilen"-Fall.
from .ftp import best_effort_w
from .models import Ride, TrackPoint
from .physics import haversine_m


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


def speed_series_mps(points: Sequence[TrackPoint]) -> list[float]:
    """Tempo je Trackpunkt [m/s] (Wert i beschreibt das Segment i-1 → i).

    Folgt der Konvention aus `physics.estimate_ride_power`: erster Punkt 0,
    Stopps und Zeitlücken > MAX_SEGMENT_GAP_S zählen 0 (nicht in Bewegung),
    Teleports über MAX_PLAUSIBLE_SPEED_MPS ebenfalls 0 — sonst bastelte ein
    einzelner GPS-Aussetzer eine schnelle Minute zusammen.

    Bewusst UNGEGLÄTTET: Der Aufrufer mittelt ohnehin über ein 60-s-Fenster,
    was den 1-Hz-Jitter (SPEED_JITTER_TOLERANCE_MPS: bis 4 m/s Scheintempo)
    vollständig wegmittelt. Eine zweite Glättung davor wäre wirkungslos.
    """
    speeds = [0.0]
    for prev, curr in zip(points, points[1:]):
        dt_s = (curr.time - prev.time).total_seconds()
        if dt_s <= 0 or dt_s > MAX_SEGMENT_GAP_S:
            speeds.append(0.0)
            continue
        if curr.speed_mps is not None:
            speed_mps = curr.speed_mps  # Gerätetempo (FIT/TCX) ist gefiltert
        else:
            speed_mps = (
                haversine_m(
                    prev.latitude_deg,
                    prev.longitude_deg,
                    curr.latitude_deg,
                    curr.longitude_deg,
                )
                / dt_s
            )
        speeds.append(0.0 if speed_mps > MAX_PLAUSIBLE_SPEED_MPS else speed_mps)
    return speeds


def best_minute_speed_mps(points: Sequence[TrackPoint]) -> float | None:
    """Schnellstes 60-s-Mittel der Fahrt [m/s]; None, wenn zu kurz zum Urteilen."""
    if len(points) < 2:
        return None
    times = [p.time for p in points]
    try:
        return best_effort_w(
            speed_series_mps(points), times, CYCLING_SPEED_CHECK_WINDOW_S
        )
    except ValueError:
        # resample_1hz wirft, wenn die Fahrt keine positive Dauer hat — dann
        # gibt es nichts zu beurteilen (§7: im Zweifel annehmen).
        return None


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
