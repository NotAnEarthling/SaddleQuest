"""Verlauf über Wochen, Monate, Jahre — der Spiegel als Zeitreihe (§3, §5).

Ein Verlaufsgraph ist die ehrlichste und die gefährlichste Ansicht zugleich:
Er verspricht „so hast du dich entwickelt". Deshalb gilt §3 hier besonders
streng — gezeigt wird nur, was über den Zeitraum auch wirklich eine Zeitreihe
IST.

WAS EHRLICH IST:
- Form und Ermüdung zerfallen exponentiell (pmc.py). Sie zeigen echte Aufbau-
  und Abbauphasen inklusive Detraining nach einer Pause — dafür wird bis
  `today` mit Last 0 aufgefüllt, sonst endete die Kurve bei der letzten Fahrt
  und behauptete Form, die längst zerfallen ist.
- Volumen (Distanz, Dauer, Last, Anzahl) sind Summen über echte Fahrten.
- Skillpunkte sind kumuliert und steigen nur. Das ist Absicht: Sie sind die
  Stolz-Achse (§5 „sinkt nie", §11 „verdient").
- Die beste 20-Minuten-Leistung JE ZEITRAUM ist eine Messung dieses Zeitraums.
  Sie darf fallen — genau das macht sie zur ehrlichen Stärke-Kurve.

WAS HIER BEWUSST FEHLT:
Die „Schwelle" (services.user_ftp_w) ist das Maximum über ALLE je hochgeladenen
Fahrten — ein Höchststand, keine Zeitreihe. Als Jahres-Linie wäre sie eine
Treppe, die nie runtergeht: Wer zwei Jahre pausiert, sähe weiter seinen alten
Bestwert. Das bräche §3 genau dort, wo der Graph am meisten verspricht. Deshalb
zeigt der Verlauf `best_20min_w` PRO ZEITRAUM (rohe Messung, darf fallen) statt
der abgeleiteten Schwelle. Ob die Schwelle selbst ein rollendes Fenster
bekommt, ist eine §5/§6-Grundsatzfrage — sie ändert den RANG, nicht nur ein
Bild — und bewusst nicht hier entschieden.

BESTANDS- VS. FLUSSGRÖSSEN bestimmen, wie verdichtet wird:
- Bestand (Form, Ermüdung, Mana, kumulierte Skillpunkte): Zustand am ENDE des
  Zeitraums. Ein Wochenmittel der Form würde Spitzen wegbügeln.
- Fluss (Last, Distanz, Dauer, Fahrten): SUMME über den Zeitraum.
- Bestwert (beste 20 Minuten): MAXIMUM im Zeitraum.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from enum import Enum

from .constants import HISTORY_DAYS_MONTHS, HISTORY_DAYS_WEEKS, SkillTree
from .pmc import fitness_history, mana_share


class Bucket(Enum):
    """Verdichtungsstufe: Wochen zeigen Tage, Jahre zeigen Monate."""

    DAY = "day"
    WEEK = "week"
    MONTH = "month"


class HistorySpan(Enum):
    """Zeitfenster, das der Nutzer wählt."""

    WEEKS = "weeks"
    MONTHS = "months"
    YEARS = "years"


#: Fenster -> (Tage zurück; None = alles, Verdichtung). Die Verdichtung wächst
#: mit dem Fenster, damit die Punktzahl beherrschbar bleibt: 84 Tage, 52 Wochen
#: oder ~12 Monate je Jahr — statt tausender Punkte über die Leitung zum Pi.
HISTORY_SPANS: dict[HistorySpan, tuple[int | None, Bucket]] = {
    HistorySpan.WEEKS: (HISTORY_DAYS_WEEKS, Bucket.DAY),
    HistorySpan.MONTHS: (HISTORY_DAYS_MONTHS, Bucket.WEEK),
    HistorySpan.YEARS: (None, Bucket.MONTH),
}


def span_window(span: HistorySpan, today: date) -> tuple[date | None, Bucket]:
    """Startdatum und Verdichtung für ein Zeitfenster; None = seit der ersten Fahrt."""
    days, bucket = HISTORY_SPANS[span]
    return (today - timedelta(days=days) if days is not None else None, bucket)


@dataclass(frozen=True, slots=True)
class RideSummary:
    """Was der Verlauf von einer verbuchten Fahrt braucht.

    Bewusst weder die DB-Zeile noch `models.Ride` mit allen Trackpunkten: Der
    Kern bleibt frei von SQLAlchemy, und für einen Jahresgraph wären die
    Rohpunkte aller Fahrten sinnlos teuer.
    """

    day: date
    effort_score: float | None
    distance_m: float
    duration_s: float
    best_20min_w: float | None
    skill_points: Mapping[SkillTree, float] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class HistoryPoint:
    """Ein Punkt der Verlaufskurve — benannt nach dem BEGINN seines Zeitraums."""

    day: date
    # Bestand: Stand am Ende des Zeitraums.
    fitness: float
    fatigue: float
    mana: float
    skills: Mapping[SkillTree, float]  # kumuliert bis Zeitraum-Ende
    # Fluss: Summe über den Zeitraum.
    load: float
    distance_m: float
    duration_s: float
    ride_count: int
    # Bestwert: Maximum im Zeitraum; None, wenn keine Fahrt lang genug war.
    best_20min_w: float | None


def bucket_start(day: date, bucket: Bucket) -> date:
    """Beginn des Zeitraums, in den `day` fällt (Woche = Montag)."""
    if bucket is Bucket.DAY:
        return day
    if bucket is Bucket.WEEK:
        return day - timedelta(days=day.weekday())
    return day.replace(day=1)


def _next_bucket(start: date, bucket: Bucket) -> date:
    if bucket is Bucket.DAY:
        return start + timedelta(days=1)
    if bucket is Bucket.WEEK:
        return start + timedelta(days=7)
    # Monatssprung ohne Kalender-Arithmetik: vom 28. vier Tage weiter landet
    # man immer im Folgemonat, auch im Februar eines Schaltjahres.
    return (start.replace(day=28) + timedelta(days=4)).replace(day=1)


def daily_load(rides: Sequence[RideSummary]) -> dict[date, float]:
    """Effort-Score-Summe je Kalendertag — Eingang der Formkurve."""
    load: dict[date, float] = {}
    for ride in rides:
        if ride.effort_score is not None:
            load[ride.day] = load.get(ride.day, 0.0) + ride.effort_score
    return load


def build_history(
    rides: Sequence[RideSummary],
    bucket: Bucket,
    today: date | None = None,
    since: date | None = None,
) -> list[HistoryPoint]:
    """Verlaufskurve über alle Fahrten, verdichtet auf `bucket`.

    Die Formkurve läuft IMMER über die volle Historie und wird bis `today`
    aufgefüllt — sonst wären Form und Ermüdung am Rand falsch: Beide sind
    Gedächtnisgrößen, die jeden vorherigen Tag brauchen. `since` schneidet erst
    die fertige Kurve ab, damit ein Wochen-Ausschnitt exakt dieselben Werte
    zeigt wie die Jahresansicht.

    Leere Zeiträume fallen NICHT weg: Eine Lücke im Training ist Teil der
    Wahrheit (§3), und eine Kurve, die Pausen überspringt, wäre eine Schönung.
    """
    today = today or date.today()
    load_per_day = daily_load(rides)
    if not load_per_day:
        return []

    padded = dict(load_per_day)
    padded.setdefault(today, 0.0)
    snapshots = {snap.day: snap for snap in fitness_history(padded)}

    rides_per_day: dict[date, list[RideSummary]] = {}
    for ride in rides:
        rides_per_day.setdefault(ride.day, []).append(ride)

    last_day = max(snapshots)
    points: list[HistoryPoint] = []
    running_skills: dict[SkillTree, float] = {tree: 0.0 for tree in SkillTree}
    start = bucket_start(min(snapshots), bucket)

    while start <= last_day:
        end = _next_bucket(start, bucket)
        days = [d for d in snapshots if start <= d < end]
        in_bucket = [r for d in days for r in rides_per_day.get(d, [])]

        for ride in in_bucket:
            for tree, value in ride.skill_points.items():
                running_skills[tree] = running_skills.get(tree, 0.0) + value

        snap = snapshots[max(days)]  # Bestand: letzter Tag des Zeitraums
        bests = [r.best_20min_w for r in in_bucket if r.best_20min_w is not None]
        points.append(
            HistoryPoint(
                day=start,
                fitness=snap.fitness,
                fatigue=snap.fatigue,
                mana=mana_share(snap),
                skills=dict(running_skills),
                load=sum(r.effort_score or 0.0 for r in in_bucket),
                distance_m=sum(r.distance_m for r in in_bucket),
                duration_s=sum(r.duration_s for r in in_bucket),
                ride_count=len(in_bucket),
                best_20min_w=max(bests) if bests else None,
            )
        )
        start = end

    if since is not None:
        cutoff = bucket_start(since, bucket)
        points = [p for p in points if p.day >= cutoff]
    return points
