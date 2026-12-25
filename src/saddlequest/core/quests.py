"""Quest-Engine: die tägliche Coaching-Entscheidung als Gate-Logik (PROJECT.md §9/§10).

Eine Quest = echte Trainingseinheit in ein Spielziel verpackt. Die Engine ist
ein sauberes Zustandssystem, kein KI-Voodoo: Trainingswissenschaft liefert die
Regeln, die Spielsprache verbirgt sie.

Gates (§9), in dieser Reihenfolge geprüft:
1. Bereitschaft: Frische tief oder zwei harte Tage → harte Quests gesperrt,
   Erholung wird BELOHNT statt Streak gebrochen (Übertrainings-Bremse, §14).
2. Verteilung: ~80 % locker / 20 % hart. Gestern hart → heute zwingend locker.
3. Skalierung: gleiche Quest, individuelle Dosis nach Form-Stufe
   (Hügel-Boss: Neuling 3×3 min, Veteran 5×5 min).
4. Saison: Erholungswoche als „Rast-Saison" (Flag vom Aufrufer, V1-einfach).

Lieber EIN Quest-Typ, der sich wie echtes Coaching anfühlt, als zehn wie eine
Checkliste (§19) — deshalb drei Quest-Slots (Erholung/Grundlage/hart) plus
Aufnahmeprüfung; im harten Slot wählt die Fokus-Deklaration (§12) zwischen
Hügel-Boss und Sprint-Hinterhalt.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from enum import Enum

from .classification import FormStufe
from .constants import (
    BOSS_MANA_FLOOR,
    EXPLORATION_MIN_NEW_GRAVEL_M,
    FRESHNESS_BLOCK_THRESHOLD,
    HARD_DAY_SCORE,
    HARD_SHARE_TARGET,
    MIN_FRESHNESS_GATE_HISTORY_DAYS,
    ONBOARDING_RIDES,
    ZONE2_REQUIRED_SHARE,
    SkillTree,
)
from .pmc import current_fitness, mana_share
from .terrain import Terrain

#: Typ der übersetzbaren Interpolationswerte, die zu einem i18n-Schlüssel gehören.
QuestParams = dict[str, int | str | bool]


class QuestType(Enum):
    ONBOARDING = "onboarding"
    RECOVERY = "recovery"
    ZONE2_PATROL = "zone2_patrol"
    HILL_BOSS = "hill_boss"
    SPRINT_AMBUSH = "sprint_ambush"
    EXPLORATION = "exploration"


@dataclass(frozen=True, slots=True)
class Quest:
    """Eine Tages-Quest: Spielsprache außen, echtes Trainingsziel innen.

    Der deutsche Klartext (``title``/``narrative``/``workout``/``reason``) bleibt
    als Fallback und für die Kern-Tests erhalten; die ``*_key``-Felder plus
    ``params`` sind der i18n-Vertrag (Block B): Das Frontend rendert den Text aus
    Schlüssel + Zahlen, statt die deutsche Prosa anzuzeigen. Die Schlüssel sind
    semantische Bezeichner, keine UI-Prosa — der Kern bleibt damit übersetzungs-
    neutral (§3).
    """

    quest_type: QuestType
    title: str
    narrative: str  # was der Spieler liest
    workout: str  # das unverpackte Trainingsziel (fürs Info-Feld, §16)
    duration_min: int | None
    intervals: tuple[int, int] | None  # (Anzahl, Minuten je Intervall)
    reason: str  # warum die Engine so entschieden hat (Mana-Sprache)
    title_key: str = ""
    narrative_key: str = ""
    workout_key: str = ""
    reason_key: str = ""
    params: QuestParams = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class WeeklyQuest:
    """Wochen-Konsistenz-Quest (§10 Typ 2): wöchentlich statt täglich,
    damit Ruhetage Teil des Spiels bleiben."""

    title: str
    narrative: str
    rides_target: int
    hard_rides_target: int
    title_key: str = ""
    narrative_key: str = ""
    params: QuestParams = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class WeeklyProgress:
    rides_done: int
    hard_rides_done: int


@dataclass(frozen=True, slots=True)
class DailyRideFacts:
    """Was der Erfüllungs-Check einer Tages-Quest über EINE heutige Fahrt braucht.

    Bewusst nur wenige Felder statt der ganzen Fahrt: Der Kern bleibt so von
    SQLAlchemy/RideRow entkoppelt (Architektur-Grundsatz). `is_hard` rechnet der
    Aufrufer (er kennt die RPE-Kalibrierung), damit dieselbe „harter Tag"-Schwelle
    wie überall gilt (HARD_DAY_SCORE).

    `zone2_s` ist die GEMESSENE Zeit in Zone 2 (Powermeter oder Puls, core/zones);
    None heißt: keine Messdaten (reine GPS-Fahrt oder Bestandsfahrt) — dann gilt
    für Zonen-Quests nur die gekennzeichnete Näherung."""

    moving_time_s: float | None
    is_hard: bool
    zone2_s: float | None = None


class QuestBasis(Enum):
    """Worauf das „erledigt" einer Tages-Quest beruht (Transparenz, §15)."""

    MEASURED = "measured"  # echte Zonenprüfung mit Watt oder Puls
    ESTIMATED = "estimated"  # Näherung ohne Messdaten (Dauer + nicht hart)


@dataclass(frozen=True, slots=True)
class DailyQuestCheck:
    done: bool
    #: None, solange nicht erledigt oder bei Quests ohne Zonenbezug (Boss/Sprint).
    basis: QuestBasis | None = None


def _zone2_check(need_s: float, rides_today: Sequence[DailyRideFacts]) -> DailyQuestCheck:
    """Grundlagen-Slot: gemessene Fahrten zählen echt, GPS-Fahrten als Näherung.

    Mit Messdaten (Entscheidung 18.12.2026) muss mindestens ZONE2_REQUIRED_SHARE der
    geforderten Dauer wirklich in Zone 2 liegen — eine lange, aber zu lockere oder
    zu harte Fahrt erfüllt die Quest dann NICHT, auch wenn die Dauer stimmt. Ohne
    Messdaten bleibt die bisherige Näherung (Dauer am Stück + nicht hart), aber als
    „geschätzt" gekennzeichnet. Eine echte Messung geht der Schätzung vor."""
    estimated = False
    for r in rides_today:
        if r.is_hard or (r.moving_time_s or 0.0) < need_s:
            continue
        if r.zone2_s is not None:
            if r.zone2_s >= ZONE2_REQUIRED_SHARE * need_s:
                return DailyQuestCheck(True, QuestBasis.MEASURED)
        else:
            estimated = True
    if estimated:
        return DailyQuestCheck(True, QuestBasis.ESTIMATED)
    return DailyQuestCheck(False)


def daily_quest_check(quest: Quest, rides_today: Sequence[DailyRideFacts]) -> DailyQuestCheck:
    """Ist die heutige Tages-Quest durch die heutigen Fahrten erfüllt — und wie sicher?

    Ehrlich gegen die echten Daten, konservativ dosiert:

    - **Grundlagen-Slot** (Zone 2, ``duration_min``): erfüllt, sobald EINE lockere
      Fahrt heute die geforderte Bewegungszeit erreicht UND — wenn Watt oder Puls
      gemessen wurden — genug davon wirklich in Zone 2 lag (_zone2_check). Zwei
      kurze Spins ersetzen keine durchgehende Grundlagen-Einheit, und eine zweite
      Einheit zählt nicht doppelt (§14 Übertrainings-Bremse). Eine HARTE Fahrt legt
      keine Grundlage, sie belastet; sie erfüllt den lockeren Slot darum nicht.
    - **Boss-/Sprint-Slot** (``intervals``): Intervalle werden nicht nachgemessen.
      Erfüllt gilt darum, wenn heute überhaupt eine harte Fahrt gefahren wurde.
    - **Onboarding/Erkundung/Rast**: kein Tages-Erledigt-Status. Die Aufnahme­prüfung
      hat ihren eigenen 3-Fahrten-Fortschritt, die Erkundung ihren Fund, und eine
      Rast-Quest lässt sich nicht am Ausbleiben einer Fahrt „abhaken".
    """
    if quest.intervals is not None:
        return DailyQuestCheck(any(r.is_hard for r in rides_today))
    if quest.quest_type is QuestType.ZONE2_PATROL and quest.duration_min is not None:
        return _zone2_check(quest.duration_min * 60, rides_today)
    return DailyQuestCheck(False)


def daily_quest_done(quest: Quest, rides_today: Sequence[DailyRideFacts]) -> bool:
    """Kurzform von daily_quest_check: nur „erledigt ja/nein"."""
    return daily_quest_check(quest, rides_today).done


#: Gold je erledigter Tages-Quest bzw. Wochen-Konsistenz-Bonus (Ausdrucks-
#: Ökonomie, §3/§11 — "Geld kauft Ausdruck, niemals Vorteil"). Bewusst grindy
#: dosiert (Nutzerwunsch 07.10.2026: "nicht allzu leicht verdienen"): ~1
#: Tages-Quest/Tag ⇒ günstigstes Rare-Kosmetikum (120 Gold, cosmetics.py) nach
#: ~30 Tagen, teuerstes Epic (300 Gold) nach ~75 Tagen. Der Wochen-Bonus zahlt
#: NUR außerhalb einer Kampagne (sonst zahlt der Kapitel-Abschluss, campaigns.py
#: CHAPTER_GOLD) — keine doppelte Vergütung für dieselbe Woche.
QUEST_DAILY_GOLD = 4
WEEKLY_CONSISTENCY_GOLD = 20


def weekly_quest_done(progress: WeeklyProgress, quest: WeeklyQuest) -> bool:
    """Ist die Wochen-Konsistenz-Quest durch die bisherige Woche erfüllt?

    Reiner Vergleich gegen die schon berechnete `WeeklyProgress` — keine eigene
    Fahrten-Logik, damit Anzeige (user_quests) und Gold-Vergabe (services/quests.py)
    nie auseinanderlaufen können."""
    return progress.rides_done >= quest.rides_target and progress.hard_rides_done >= quest.hard_rides_target


# --- Gate 3: Dosierung nach Form-Stufe (tunebare Starttabellen, §9) -------------

#: Grundlagen-Patrouille: Zone-2-Dauer [min] je Form-Stufe.
ZONE2_DURATION_MIN: dict[FormStufe, int] = {
    FormStufe.NEULING: 45,
    FormStufe.WANDERER: 60,
    FormStufe.PFADFINDER: 75,
    FormStufe.VETERAN: 90,
    FormStufe.GRENZGAENGER: 90,
    FormStufe.LEGENDE: 90,
}

#: Hügel-Boss: (Intervalle, Minuten je Intervall) je Form-Stufe —
#: §9-Beispiel wörtlich: Neuling 3×3, Veteran 5×5.
HILL_BOSS_DOSAGE: dict[FormStufe, tuple[int, int]] = {
    FormStufe.NEULING: (3, 3),
    FormStufe.WANDERER: (4, 3),
    FormStufe.PFADFINDER: (4, 4),
    FormStufe.VETERAN: (5, 5),
    FormStufe.GRENZGAENGER: (5, 5),
    FormStufe.LEGENDE: (6, 5),
}

#: Sprint-Hinterhalt: Anzahl 15-s-Antritte je Form-Stufe (§10-Beispiel: 6×15 s).
SPRINT_DOSAGE: dict[FormStufe, int] = {
    FormStufe.NEULING: 4,
    FormStufe.WANDERER: 5,
    FormStufe.PFADFINDER: 6,
    FormStufe.VETERAN: 6,
    FormStufe.GRENZGAENGER: 8,
    FormStufe.LEGENDE: 8,
}


def recovery_gate_active(daily_load: Mapping[date, float], today: date) -> bool:
    """Zieht die Übertrainings-Bremse (§9 Gate 1) HEUTE tatsächlich an?

    Die EINE Wahrheit für „Rast nötig", geteilt von Quest-Engine und Spiegel: Der
    Boss-Gate (unten in daily_quest) und die Mana-Ansage im Spiegel fragen genau
    hier — sonst kann der Spiegel „Mana leer → Rast" sagen, während die Quest einen
    Boss anbietet (am echten Account bemerkt, 08.08.2026).

    Zwei Bedingungen, beide wie in Gate 1:
    - Genug Historie (≥ MIN_FRESHNESS_GATE_HISTORY_DAYS): davor starten die
      PMC-Kennzahlen bei 0/0, die Frische ist strukturell negativ und bedeutungslos
      — die Bremse ist bewusst noch nicht scharf.
    - Frische unter der Blockschwelle: dieselbe today-inklusive Momentaufnahme, die
      auch der Spiegel zeigt (current_fitness), damit beide nie auseinanderlaufen.
    """
    if not daily_load:
        return False
    history_days = (today - min(daily_load)).days + 1
    if history_days < MIN_FRESHNESS_GATE_HISTORY_DAYS:
        return False
    return current_fitness(daily_load, today).freshness < FRESHNESS_BLOCK_THRESHOLD


def daily_quest(
    daily_load: Mapping[date, float],
    today: date,
    stufe: FormStufe | None,
    rest_week: bool = False,
    focus: SkillTree | None = None,
    rides_done: int = 0,
    terrain: Terrain | None = None,
    windy_today: bool = False,
    base_phase: bool = False,
    ebike: bool = False,
) -> Quest:
    """Die tägliche Entscheidung: „Was soll ich heute tun?" (§9, schnelle Schleife).

    `daily_load`: Effort-Scores je Tag (heutige Fahrten zählen nicht in die
    Entscheidung). `stufe` None = noch nicht eingestuft → Aufnahmeprüfung (§7);
    `rides_done` ist dann der Fortschritt darin (verbuchte Fahrten).
    `focus` (§12): lenkt NUR den harten Quest-Slot — Sprinter-Fokus bekommt
    den Sprint-Hinterhalt, Climber den Hügel-Boss; Rouleur ebenfalls den
    Hügel-Boss (Schwellenarbeit hebt die FTP, sein eigentliches Terrain sind
    die langen Patrouillen). Die Gates selbst bleiben unantastbar: der Fokus
    ändert nie, OB hart gefahren wird — nur WAS.

    `terrain` (§9 Gelände-Boss): verpackt den harten Schwellen-Slot passend zum
    Revier — „am Anstieg" nur im hügeligen Revier ODER bei Climber-Fokus, sonst
    „gegen den Wind / lange Gerade". Das WORKOUT bleibt identisch (Schwellen-
    Intervalle sind gelände-unabhängig); nur die Narrative passt sich an. None =
    Revier unbekannt → wie flach behandelt (die vorsichtige Wahl). Ändert wie
    der Fokus nur das WAS/Wie-es-heißt, nie OB hart gefahren wird.

    `windy_today` (§9, standort-Wetter): weht es am Fahrort heute kräftig, nennt
    der Gegenwind-Boss den Wind wörtlich („heute steht er wirklich"). Wie Revier
    und Fokus ändert das NUR die Narrative — nie das OB. Die Gates bleiben rein
    trainingsgesteuert; das Wetter darf keine harte Einheit erzwingen (§3).

    `base_phase` (§10 Typ 3): In einer Aufbau-Etappe einer Kampagne zählt das
    aerobe Fundament — dann bleibt der harte Slot bewusst leer (Grundlagen-
    Patrouille statt Boss). Das ist echte Periodisierung, kein Aufweichen der
    Gates: Bereitschaft und 80/20 (Gates 1–2) greifen davor weiter; base_phase
    ersetzt nur den harten Slot (Gate 3) durch Grundlage. Erholungs-Etappen
    laufen über `rest_week`.
    """
    if stufe is None:
        return _onboarding(rides_done)

    yesterday = today - timedelta(days=1)
    past = {d: v for d, v in daily_load.items() if d < today}

    if rest_week:
        return _recovery(
            reason="Rast-Saison: Diese Woche zählt Erholung als Fortschritt (§9 Gate 4).",
            reason_key="questContent.reason.restSeason",
        )

    # Gate 1 — Bereitschaft (Übertrainings-Bremse, §9 „Sicherheitsventil").
    # Bewusst MIT der heutigen Last: Der Spiegel zeigt das Mana nach der heutigen
    # Fahrt (current_fitness). Entschiede die Quest ohne sie, könnte sie einen
    # Boss anbieten, während der Spiegel „Mana leer" sagt — der Widerspruch, der
    # das Sicherheitsventil aushebelt (bemerkt am echten Account). Dieselbe
    # Kennzahl wie der Spiegel → beide sind immer einig. Der Gate greift erst mit
    # genug Historie: die Kennzahlen starten bei 0/0, in den ersten Wochen wäre
    # die Frische strukturell negativ und würde alles sperren.
    if recovery_gate_active(daily_load, today):
        return _recovery(
            reason="Mana zu niedrig — erst regenerieren, dann kämpfen.",
            reason_key="questContent.reason.manaLow",
        )

    load_yesterday = past.get(yesterday, 0.0)
    load_day_before = past.get(yesterday - timedelta(days=1), 0.0)
    if load_yesterday >= HARD_DAY_SCORE and load_day_before >= HARD_DAY_SCORE:
        return _recovery(
            reason="Zwei harte Tage in Folge — der Held braucht ein Lager.",
            reason_key="questContent.reason.twoHardDays",
        )

    # E-Bike-Explorer (§13): kein harter Slot — der Motor macht Schwellen-
    # Intervalle sinnlos. Nach dem Bereitschafts-Gate (oben, gilt auch hier: nach
    # zwei großen Tagen Rast) bleibt es beim lockeren Grundlagen-Volumen. Die
    # Erkundung läuft additiv daneben (§10 Typ 4).
    if ebike:
        return _zone2(
            stufe,
            reason="E-Bike: heute locker Kilometer sammeln — Intervalle bringen mit Motor nichts.",
            reason_key="questContent.reason.ebikeBase",
        )

    # Gate 2 — Verteilung (~80/20).
    if load_yesterday >= HARD_DAY_SCORE:
        return _zone2(
            stufe,
            reason="Gestern war hart — heute zählt die Grundlage.",
            reason_key="questContent.reason.yesterdayHard",
        )

    last_week = [past.get(today - timedelta(days=i), 0.0) for i in range(1, 8)]
    active = [v for v in last_week if v > 0]
    hard = [v for v in active if v >= HARD_DAY_SCORE]
    if active and len(hard) / len(active) >= HARD_SHARE_TARGET:
        return _zone2(
            stufe,
            reason="Genug Härte diese Woche — 80/20 hält dich gesund.",
            reason_key="questContent.reason.enoughHard",
        )

    # Aufbau-Etappe einer Kampagne (§10 Typ 3): erst das Fundament, keine Bosse.
    # Steht NACH den Gates 1–2 (Bereitschaft/Verteilung) und ersetzt nur den
    # harten Slot — die Periodisierung, sichtbar gemacht.
    if base_phase:
        return _zone2(
            stufe,
            reason="Aufbau-Etappe deiner Kampagne: erst das aerobe Fundament — die Bosse kommen später.",
            reason_key="questContent.reason.basePhase",
        )

    # Weiche Bereitschafts-Bremse (§9): Ein Boss kommt nur, wenn du netto frisch
    # genug bist — gemessen an GENAU DEM Mana, das der Spiegel zeigt (mana_share).
    # Darunter Grundlage statt Intervalle. Das ist der Riegel gegen den Widerspruch
    # „Mana 16 %, aber ein Boss wartet": Gate 1 oben erzwingt erst bei tiefer Frische
    # Rast (absolute Schwelle) — bei niedriger Form fällt das Mana aber schon lange
    # vorher, ohne dass die harte Bremse greift. Diese Bremse schließt die Lücke.
    if daily_load and mana_share(current_fitness(daily_load, today)) < BOSS_MANA_FLOOR:
        return _zone2(
            stufe,
            reason="Mana noch nicht voll — heute Grundlage; der Boss kommt an einem frischen Tag.",
            reason_key="questContent.reason.manaNotFull",
        )

    # Gate 3 — frisch genug, Härteanteil frei: der harte Slot, gelenkt vom Fokus
    # (§12) und verpackt nach dem Revier (§9 Gelände-Boss). Der Fokus wählt WAS
    # (Sprint vs. Schwelle), das Revier nur, wie die Schwellen-Quest heißt.
    if focus is SkillTree.SPRINTER:
        return _sprint_ambush(
            stufe,
            reason="Frisch genug — dein Sprinter-Fokus ruft.",
            reason_key="questContent.reason.manaFullSprinter",
        )
    if focus is SkillTree.CLIMBER:
        return _hill_boss(
            stufe,
            reason="Frisch genug — dein Climber-Fokus ruft.",
            reason_key="questContent.reason.manaFullClimber",
            focus=focus,
            terrain=terrain,
            windy_today=windy_today,
        )
    return _hill_boss(
        stufe,
        reason="Frisch genug — der Boss wartet.",
        reason_key="questContent.reason.manaFullBoss",
        focus=focus,
        terrain=terrain,
        windy_today=windy_today,
    )


def weekly_quest(stufe: FormStufe) -> WeeklyQuest:
    """Wochen-Konsistenz-Quest, dosiert nach Stufe (§10: „3 Patrouillen + 1 Bossfight")."""
    rides = 3 if stufe <= FormStufe.WANDERER else 4
    return WeeklyQuest(
        title="Wochen-Feldzug",
        narrative=f"Bestreite {rides} Ausfahrten diese Woche — eine davon als Bossfight.",
        rides_target=rides,
        hard_rides_target=1,
        title_key="questContent.weekly.title",
        narrative_key="questContent.weekly.narrative",
        params={"rides": rides},
    )


def weekly_progress(
    daily_load: Mapping[date, float],
    today: date,
    hard_rides_by_day: Mapping[date, int] | None = None,
) -> WeeklyProgress:
    """Fortschritt der laufenden Woche (Montag bis heute).

    - `rides_done` = **Tage** mit Last: Konsistenz zählt Trainingstage, nicht jede
      Einzelfahrt (drei Spins an einem Tag sind ein Trainingstag).
    - `hard_rides_done` = Anzahl **einzelner harter Fahrten** (die „Bossfights").
      BEWUSST nicht mehr die Tages-*Summe*: drei lockere Fahrten summieren sich zwar
      über die Tages-Schwelle, sind aber kein Bossfight. Eine harte Einheit ist eine
      *einzelne* intensive Fahrt (Intensität, nicht gestapeltes Volumen). Welche
      Fahrt „hart" ist, entscheidet der Aufrufer (services._ride_is_hard, kalibrierter
      Effort ≥ HARD_DAY_SCORE) und reicht die Tages-Zähler in `hard_rides_by_day`."""
    monday = today - timedelta(days=today.weekday())
    week_loads = [v for d, v in daily_load.items() if monday <= d <= today and v > 0]
    hard_rides_done = 0
    if hard_rides_by_day:
        hard_rides_done = sum(n for d, n in hard_rides_by_day.items() if monday <= d <= today)
    return WeeklyProgress(rides_done=len(week_loads), hard_rides_done=hard_rides_done)


def exploration_quest() -> Quest:
    """Die Erkundungs-Quest (§10 Typ 4): NICHT leistungsbasiert.

    Die Gravel-Seele als Abenteuer NEBEN dem Trainingsplan — sie konkurriert
    nicht mit dem harten Slot (Hügel-Boss/Sprint-Hinterhalt), weil sie nichts
    über Frische/Härte aussagt. Erfüllt wird sie leistungsunabhängig durch
    NEUEN Schotter; die Verifikation gegen OSM-Untergrund + Historie liegt in
    core/exploration.py (Keine Selbstauskunft, kein Cheese).

    Sie ist von der Form-Stufe unabhängig, aber NICHT von Anfang an sichtbar:
    Wer die Aufnahmeprüfung (§7) noch vor sich hat, bekommt genau EINEN
    Auftrag. Zwei Quests am ersten Tag verwässern den Einstieg — entschieden
    am 16.07.2026, nachdem der Neu-Account genau darüber stolperte. Das Gate
    sitzt in services.user_quests, nicht hier: die Quest selbst kennt keine
    Bedingungen.
    """
    meters = int(EXPLORATION_MIN_NEW_GRAVEL_M)
    return Quest(
        quest_type=QuestType.EXPLORATION,
        title="Terra incognita",
        narrative=(
            "Verlasse die bekannten Pfade: Befahre eine Schotterstraße, auf der "
            "du noch nie warst. Kein Tempo, keine Intervalle — nur Entdeckung. "
            f"Mindestens {meters} Meter unerforschtes Terrain zählen als Fund."
        ),
        workout=(
            f"≥ {meters} m unbefahrener Schotter, per OSM-Untergrund + Historie "
            "verifiziert (leistungsunabhängig, §10)."
        ),
        duration_min=None,
        intervals=None,
        reason="Die Gravel-Seele ruft — Abenteuer zählt hier so viel wie Leistung (§10).",
        title_key="questContent.exploration.title",
        narrative_key="questContent.exploration.narrative",
        workout_key="questContent.exploration.workout",
        reason_key="questContent.exploration.reason",
        params={"meters": meters},
    )


# --- Die vier Quests (Spielsprache außen, Trainingslehre innen) ------------------


def _onboarding(rides_done: int = 0) -> Quest:
    """Die Aufnahmeprüfung: §7 wörtlich „die ersten 3 Fahrten".

    Zählt sichtbar mit, statt nur „fahr mal": Wer weiß, dass noch zwei Fahrten
    fehlen, hat ein Ziel — und versteht, warum er noch keine Stufe hat.
    """
    offen = max(0, ONBOARDING_RIDES - rides_done)
    fortschritt = (
        f"Noch {offen} von {ONBOARDING_RIDES} Fahrten — es zählen nur Runden ab 20 Minuten."
        if offen > 1
        else "Noch eine Runde ab 20 Minuten — danach wirst du eingestuft."
    )
    return Quest(
        quest_type=QuestType.ONBOARDING,
        title="Die Aufnahmeprüfung",
        narrative=(
            f"Fahre {ONBOARDING_RIDES} Runden von je mindestens 20 Minuten — "
            "wie DU willst: gemütlich, sportlich oder mit allem, was du hast. "
            "Deine besten Momente zählen, nicht dein Durchschnitt. "
            f"({rides_done} von {ONBOARDING_RIDES} geschafft.) "
            "Kürzere Fahrten werden verbucht und bringen XP, zählen für die "
            "Prüfung aber nicht: Unter 20 Minuten lässt sich deine Schwelle "
            "nicht ablesen."
        ),
        workout=(
            f"{ONBOARDING_RIDES}× freie Fahrt ≥ 20 min; Einstufung über die beste "
            "5-/20-Min-Leistung aller drei (§7). Eine einzelne Fahrt zeigt das "
            "Tagestempo, drei zeigen die Kapazität."
        ),
        duration_min=20,
        intervals=None,
        reason=fortschritt,
        title_key="questContent.onboarding.title",
        narrative_key="questContent.onboarding.narrative",
        workout_key="questContent.onboarding.workout",
        reason_key=(
            "questContent.onboarding.reasonMany"
            if offen > 1
            else "questContent.onboarding.reasonLast"
        ),
        params={"rides_done": rides_done, "total": ONBOARDING_RIDES, "offen": offen},
    )


def _recovery(reason: str, reason_key: str = "") -> Quest:
    return Quest(
        quest_type=QuestType.RECOVERY,
        title="Rast am Lagerfeuer",
        narrative=(
            "Heute wird regeneriert: Ruhetag — oder höchstens 30 Minuten "
            "lockeres Ausrollen. Die Rast füllt dein Mana; sie IST der Fortschritt."
        ),
        workout="Ruhetag oder ≤ 30 min ganz locker (deutlich unter Zone 2).",
        duration_min=30,
        intervals=None,
        reason=reason,
        title_key="questContent.recovery.title",
        narrative_key="questContent.recovery.narrative",
        workout_key="questContent.recovery.workout",
        reason_key=reason_key,
    )


def _zone2(
    stufe: FormStufe, reason: str, reason_key: str = "", *, minutes: int | None = None
) -> Quest:
    minutes = minutes if minutes is not None else ZONE2_DURATION_MIN[stufe]
    return Quest(
        quest_type=QuestType.ZONE2_PATROL,
        title="Grundlagen-Patrouille",
        narrative=(
            f"Patrouilliere {minutes} Minuten in ruhigem Tempo durch dein Revier — "
            "so, dass du dich noch unterhalten könntest. Unspektakulär? "
            "Genau davon werden Helden stark."
        ),
        workout=f"{minutes} min Zone 2 (Dauerleistung deutlich unter der Schwelle).",
        duration_min=minutes,
        intervals=None,
        reason=reason,
        title_key="questContent.zone2.title",
        narrative_key="questContent.zone2.narrative",
        workout_key="questContent.zone2.workout",
        reason_key=reason_key,
        params={"minutes": minutes},
    )


def _sprint_ambush(
    stufe: FormStufe, reason: str, reason_key: str = "", *, sprints: int | None = None
) -> Quest:
    sprints = sprints if sprints is not None else SPRINT_DOSAGE[stufe]
    return Quest(
        quest_type=QuestType.SPRINT_AMBUSH,
        title="Sprint-Hinterhalt",
        narrative=(
            f"Lauere unterwegs {sprints} Gegnern auf: {sprints}×15 Sekunden "
            "Vollsprint aus dem Hinterhalt, dazwischen mindestens 4 Minuten "
            "ganz locker rollen. Alles geben — kurz, dafür komplett."
        ),
        workout=(
            f"{sprints}×15 s maximaler Sprint, Pausen ≥ 4 min locker "
            "(anaerobe Kapazität; Gesamtbelastung bewusst klein)."
        ),
        duration_min=None,
        intervals=None,
        reason=reason,
        title_key="questContent.sprint.title",
        narrative_key="questContent.sprint.narrative",
        workout_key="questContent.sprint.workout",
        reason_key=reason_key,
        params={"sprints": sprints},
    )


def _hill_boss(
    stufe: FormStufe,
    reason: str,
    *,
    reason_key: str = "",
    focus: SkillTree | None = None,
    terrain: Terrain | None = None,
    windy_today: bool = False,
    dosage: tuple[int, int] | None = None,
) -> Quest:
    """Der harte Schwellen-Slot, verpackt nach Revier und Fokus (§9 Gelände-Boss).

    Der Kern ist IMMER derselbe: `count`×`minutes` Minuten nahe der Schwelle. Das
    ist gelände-unabhängige Intervallarbeit — man kann sie am Berg, gegen den
    Wind oder auf der Geraden fahren. Darum bleibt `quest_type`, Dosierung und
    `workout` gleich; nur Titel und Narrative nennen den passenden Schauplatz.

    „Am Anstieg" heißt es nur mit gutem Grund: hügeliges Revier ODER erklärter
    Climber-Fokus (Aspiration, §12 — wer Bergfahrer werden will, soll den Anstieg
    suchen). Sonst — flaches Revier, unbekanntes Revier, kein Climber-Fokus —
    nennt die Quest die lange Gerade / den Gegenwind, damit sie im flachen
    Brandenburg nicht nach einem Berg verlangt, den es nicht gibt (§3).
    """
    count, minutes = dosage if dosage is not None else HILL_BOSS_DOSAGE[stufe]
    workout = (
        f"{count}×{minutes} min nahe der Schwelle, Pausen {minutes} min locker "
        "(klassische Schwellen-Intervalle)."
    )
    am_anstieg = focus is SkillTree.CLIMBER or terrain is Terrain.HUEGELIG
    if am_anstieg:
        title = "Der Hügel-Boss"
        title_key = "questContent.hillBoss.titleHill"
        narrative_key = "questContent.hillBoss.narrativeHill"
        narrative = (
            f"Stelle dich dem Boss: {count}×{minutes} Minuten hart am Anstieg, "
            f"dazwischen je {minutes} Minuten verschnaufen. "
            "Er ist genau so stark, wie du heute sein kannst."
        )
    else:
        title = "Der Gegenwind-Boss"
        title_key = "questContent.hillBoss.titleHeadwind"
        narrative_key = (
            "questContent.hillBoss.narrativeHeadwindWindy"
            if windy_today
            else "questContent.hillBoss.narrativeHeadwindCalm"
        )
        wind_satz = (
            " Und heute steht der Wind wirklich — nutz ihn als deinen Anstieg."
            if windy_today
            else " Kein Anstieg nötig — die Schwelle ist überall gleich hart."
        )
        narrative = (
            f"Stelle dich dem Boss: {count}×{minutes} Minuten hart auf langer "
            f"Gerade oder gegen den Wind, dazwischen je {minutes} Minuten "
            f"verschnaufen.{wind_satz}"
        )
    return Quest(
        quest_type=QuestType.HILL_BOSS,
        title=title,
        narrative=narrative,
        workout=workout,
        duration_min=None,
        intervals=(count, minutes),
        reason=reason,
        title_key=title_key,
        narrative_key=narrative_key,
        workout_key="questContent.hillBoss.workout",
        reason_key=reason_key,
        params={"count": count, "minutes": minutes},
    )


# --- Quest-Tausch: kürzer, leichter, länger (Stamina-Vergleich 25.12.2026) -------


class SwapKind(Enum):
    SHORTER = "shorter"
    EASIER = "easier"
    LONGER = "longer"


#: Grenzen der Tausch-Varianten. Kürzer geht nie unter eine Einheit, die noch
#: etwas bewirkt; länger nie über das, was die höchste Stufe ohnehin bekommt.
SWAP_ZONE2_MIN_MIN = 30
SWAP_ZONE2_MAX_MIN = 150
SWAP_BOSS_MIN_INTERVALS = 2
SWAP_BOSS_MAX_INTERVALS = 8
SWAP_SPRINT_MIN = 3
SWAP_SPRINT_MAX = 10

_SWAP_REASONS = {
    SwapKind.SHORTER: (
        "Von dir getauscht: kürzer. Weniger ist besser als gar nicht.",
        "questContent.reason.swappedShorter",
    ),
    SwapKind.EASIER: (
        "Von dir getauscht: leichter. Hör auf deinen Körper — das ist kluges Training.",
        "questContent.reason.swappedEasier",
    ),
    SwapKind.LONGER: (
        "Von dir getauscht: länger, bei gleicher Intensität. Härter wird es nur, wenn dein Mana es hergibt.",
        "questContent.reason.swappedLonger",
    ),
}


def _round5(minutes: float) -> int:
    return int(round(minutes / 5.0) * 5)


def quest_variant(quest: Quest, kind: SwapKind, stufe: FormStufe) -> Quest | None:
    """Die Tausch-Variante einer Tages-Quest, oder None, wenn es sie nicht gibt.

    Grundregel (§3.4, §9): Der Tausch darf die INTENSITÄT nie erhöhen. Die Gates
    haben entschieden, ob heute hart gefahren wird; „länger" verlängert nur die
    Einheit bei gleicher Intensität (Grundlage länger, ein Intervall mehr, zwei
    Antritte mehr). „Leichter" senkt die Intensität um eine Stufe (Boss/Sprint →
    Grundlage, Grundlage → Rast). „Kürzer" behält die Art, nimmt Umfang weg.
    Rast und Aufnahmeprüfung haben keine Varianten.
    """
    reason, reason_key = _SWAP_REASONS[kind]
    qt = quest.quest_type
    if qt is QuestType.ZONE2_PATROL:
        minutes = int(quest.params.get("minutes", quest.duration_min or ZONE2_DURATION_MIN[stufe]))
        if kind is SwapKind.EASIER:
            return _recovery(reason, reason_key)
        target = minutes * 2 / 3 if kind is SwapKind.SHORTER else minutes * 4 / 3
        new = min(SWAP_ZONE2_MAX_MIN, max(SWAP_ZONE2_MIN_MIN, _round5(target)))
        if new == minutes:
            return None
        return _zone2(stufe, reason, reason_key, minutes=new)
    if qt is QuestType.HILL_BOSS:
        if kind is SwapKind.EASIER:
            return _zone2(stufe, reason, reason_key)
        count, minutes = quest.intervals or HILL_BOSS_DOSAGE[stufe]
        new = count - 1 if kind is SwapKind.SHORTER else count + 1
        new = min(SWAP_BOSS_MAX_INTERVALS, max(SWAP_BOSS_MIN_INTERVALS, new))
        if new == count:
            return None
        hill = quest.title_key.endswith("titleHill")
        windy = quest.narrative_key.endswith("Windy")
        return _hill_boss(
            stufe,
            reason,
            reason_key=reason_key,
            focus=SkillTree.CLIMBER if hill else None,
            terrain=None,
            windy_today=windy,
            dosage=(new, minutes),
        )
    if qt is QuestType.SPRINT_AMBUSH:
        if kind is SwapKind.EASIER:
            return _zone2(stufe, reason, reason_key)
        sprints = int(quest.params.get("sprints", SPRINT_DOSAGE[stufe]))
        new = sprints - 2 if kind is SwapKind.SHORTER else sprints + 2
        new = min(SWAP_SPRINT_MAX, max(SWAP_SPRINT_MIN, new))
        if new == sprints:
            return None
        return _sprint_ambush(stufe, reason, reason_key, sprints=new)
    return None


def swap_options(quest: Quest, stufe: FormStufe) -> list[SwapKind]:
    """Welche Tausch-Varianten es für diese Quest gibt (in Anzeige-Reihenfolge)."""
    return [k for k in SwapKind if quest_variant(quest, k, stufe) is not None]
