"""Kampagnen-Engine: mehrwöchige Story-Bögen als Trainingsblöcke (PROJECT.md §10 Typ 3).

Eine Kampagne gibt den Tages-Quests ein WARUM, das über den Tag hinausreicht —
und ist zugleich die sichtbare Haut über der Periodisierung, die §9 im Hinter-
grund ohnehin vorsieht. Höchstens EINE Kampagne ist aktiv (optional).

Aufbau: 3–4 **Kapitel** = periodisierte Blöcke (Aufbau → spezifisch → Erholung →
Finale). Ein Kapitel schaltet **nach erreichtem Ziel** weiter, nicht nach
Kalender; bleibt es 4 Wochen offen, **wiederholt es sich** (echtes Detraining,
§9). Erholungs-Kapitel schalten zeitbasiert (Rast lässt sich nicht „erarbeiten").

Reiner Kern (Moat, §3): Dieses Modul kennt keine DB und kein Netz. Es bekommt
verdichtete Fahrten-Kennzahlen (`ChapterStats`) herein und gibt Fortschritt und
Zustandsübergänge zurück — der Fortschritt ist damit aus echten Fahrten
verifiziert, nichts wird behauptet. Die Gates (§9) bleiben unberührt: eine
Kampagne wählt Schwerpunkt und Erzählung, nie OB bei leerem Mana hart gefahren
wird — das entscheidet weiter die Quest-Engine.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum

from .classification import FormStufe
from .constants import SkillTree

# --- Tunebare Startwerte (§21) --------------------------------------------------

#: Bleibt ein (Nicht-Erholungs-)Kapitel so lange offen, wiederholt es sich — der
#: Fortschritt ist real abgebaut. 4 Wochen ≈ die Spanne, über die Anpassungen
#: ohne Reiz spürbar verblassen.
CHAPTER_TIMEOUT_DAYS = 28

#: Erholungs-Kapitel schalten rein zeitbasiert weiter (eine Rast-Woche).
RECOVERY_CHAPTER_DAYS = 7

#: Belohnungspunkte je abgeschlossenem Kapitel und der größere Finale-Bonus.
#: NEUTRAL benannt: WOHIN sie fließen (heilige Level-XP §5 vs. eigener
#: Kampagnen-Strang) entscheidet die Service-Schicht — hier wird nur der
#: verdiente Betrag gerechnet. Größenordnung an DAILY_XP_CAP (200) angelehnt.
CHAPTER_REWARD = 150.0
FINALE_REWARD_BONUS = 400.0

#: Gold je abgeschlossenem Kapitel und Finale-Bonus (Ausdrucks-Ökonomie, §3/§11
#: — "Geld kauft Ausdruck, niemals Vorteil"; bewusst grindy, Nutzerwunsch
#: 07.10.2026). Eine komplette 4-Kapitel-Kampagne zahlt 3×CHAPTER_GOLD +
#: (CHAPTER_GOLD + FINALE_GOLD_BONUS) = 300 Gold — genau ein teures Epic-
#: Kosmetikum (cosmetics.py CATALOG).
CHAPTER_GOLD = 50
FINALE_GOLD_BONUS = 100

#: Dosis-Faktor je Form-Stufe: Ein Neuling erreicht seine Kapitel mit weniger
#: Volumen/Intensität als eine Legende (das „Hybrid": Vorlage × deine Daten).
STUFE_FACTOR: dict[FormStufe, float] = {
    FormStufe.NEULING: 0.6,
    FormStufe.WANDERER: 0.8,
    FormStufe.PFADFINDER: 1.0,
    FormStufe.VETERAN: 1.2,
    FormStufe.GRENZGAENGER: 1.35,
    FormStufe.LEGENDE: 1.5,
}


class ChapterKind(Enum):
    BUILD = "build"  # Aufbau: Grundlage/aerobe Basis
    SPECIFIC = "specific"  # spezifische Arbeit (Schwelle/Antritte/Distanz)
    RECOVERY = "recovery"  # eingewobene Erholungswoche (§9 Gate 4)
    FINALE = "finale"  # der Abschluss-Effort


@dataclass(frozen=True, slots=True)
class ChapterGoal:
    """Verifizierbare Kapitel-Bedingung — ALLE gesetzten Felder müssen erfüllt sein.

    Die Werte sind BASISWERTE (Referenz-Stufe Pfadfinder) und werden je Form-
    Stufe skaliert. Aufteilung: die ersten Felder summieren über das Kapitel-
    Fenster, die `single_`-Felder sind Einzelfahrt-Bestwerte (fürs Finale).
    """

    min_rides: int | None = None
    min_hard_rides: int | None = None  # Fahrten mit Effort ≥ HARD_DAY_SCORE
    min_base_hours: float | None = None  # Bewegungszeit lockerer Fahrten [h]
    min_total_distance_km: float | None = None
    min_total_ascent_m: float | None = None
    min_single_distance_km: float | None = None  # längste EINE Fahrt
    min_single_ascent_m: float | None = None  # meiste Höhenmeter in EINER Fahrt
    min_single_top_speed_kmh: float | None = None  # Spitzenwert (Sprint-Finale)


@dataclass(frozen=True, slots=True)
class Chapter:
    key: str
    title: str
    narrative: str  # was der Spieler liest
    workout: str  # „Was steckt dahinter" — das Trainingsziel im Klartext (§16)
    kind: ChapterKind
    goal: ChapterGoal
    rides_target: int  # liefert das Wochen-Konsistenzziel (ersetzt weekly_quest)
    hard_rides_target: int


@dataclass(frozen=True, slots=True)
class Campaign:
    id: str
    title: str
    subtitle: str
    focus: SkillTree  # setzt den Fokus für die Dauer der Kampagne
    narrative: str
    title_reward: str  # der verdiente Titel (z. B. „Bergkönig")
    chapters: tuple[Chapter, ...]


@dataclass(frozen=True, slots=True)
class ChapterStats:
    """Verdichtete Fahrten-Kennzahlen im Kapitel-Fenster (von der Service-Schicht
    aus der echten Historie gerechnet). Alles seit `chapter_started_at`."""

    ride_count: int = 0
    hard_ride_count: int = 0
    base_hours: float = 0.0
    total_distance_km: float = 0.0
    total_ascent_m: float = 0.0
    best_single_distance_km: float = 0.0
    best_single_ascent_m: float = 0.0
    best_single_top_speed_kmh: float = 0.0


@dataclass(frozen=True, slots=True)
class GoalItem:
    label: str
    current: float
    target: float
    done: bool


@dataclass(frozen=True, slots=True)
class ChapterProgress:
    items: tuple[GoalItem, ...]
    done: bool
    fraction: float  # 0..1 über alle Teilziele gemittelt


@dataclass(frozen=True, slots=True)
class CampaignState:
    """Persistenter Kern-Zustand (die Service-Schicht legt ihn als JSON ab)."""

    campaign_id: str
    chapter_index: int
    chapter_started_at: datetime
    xp_granted_chapters: tuple[int, ...] = ()


@dataclass(frozen=True, slots=True)
class StepResult:
    """Ergebnis eines Zustands-Schritts. `state=None` ⇒ Kampagne abgeschlossen."""

    state: CampaignState | None
    reward_awarded: float = 0.0
    gold_awarded: int = 0
    chapter_completed: int | None = None
    chapter_reset: bool = False
    campaign_completed: bool = False
    title_awarded: str | None = None


def _scale(value: float, factor: float) -> float:
    return round(value * factor, 1)


def _scale_count(value: int, factor: float) -> int:
    # Mindestens 1, solange das Basisziel überhaupt eine Fahrt verlangt.
    return max(1, round(value * factor)) if value > 0 else 0


def evaluate_chapter(chapter: Chapter, stats: ChapterStats, stufe: FormStufe) -> ChapterProgress:
    """Fortschritt eines Ziel-Kapitels (nicht Erholung) aus den Kennzahlen.

    Erholungs-Kapitel haben kein erarbeitbares Ziel → leerer Fortschritt; ihr
    Abschluss ist zeitbasiert und wird in `step_campaign` entschieden.
    """
    if chapter.kind is ChapterKind.RECOVERY:
        return ChapterProgress(items=(), done=False, fraction=0.0)

    factor = STUFE_FACTOR.get(stufe, 1.0)
    g = chapter.goal
    items: list[GoalItem] = []

    def add(label: str, current: float, target: float) -> None:
        items.append(GoalItem(label=label, current=round(current, 1), target=target, done=current >= target))

    if g.min_rides is not None:
        add("Ausfahrten", stats.ride_count, _scale_count(g.min_rides, factor))
    if g.min_hard_rides is not None:
        add("Bossfights", stats.hard_ride_count, _scale_count(g.min_hard_rides, factor))
    if g.min_base_hours is not None:
        add("Grundlagen-Stunden", stats.base_hours, _scale(g.min_base_hours, factor))
    if g.min_total_distance_km is not None:
        add("Kilometer", stats.total_distance_km, _scale(g.min_total_distance_km, factor))
    if g.min_total_ascent_m is not None:
        add("Höhenmeter", stats.total_ascent_m, _scale(g.min_total_ascent_m, factor))
    if g.min_single_distance_km is not None:
        add("Längste Fahrt (km)", stats.best_single_distance_km, _scale(g.min_single_distance_km, factor))
    if g.min_single_ascent_m is not None:
        add("Höchste Fahrt (hm)", stats.best_single_ascent_m, _scale(g.min_single_ascent_m, factor))
    if g.min_single_top_speed_kmh is not None:
        add("Spitze (km/h)", stats.best_single_top_speed_kmh, _scale(g.min_single_top_speed_kmh, factor))

    if not items:
        return ChapterProgress(items=(), done=True, fraction=1.0)
    done = all(it.done for it in items)
    fraction = sum(min(1.0, it.current / it.target) if it.target > 0 else 1.0 for it in items) / len(items)
    return ChapterProgress(items=tuple(items), done=done, fraction=round(fraction, 3))


def step_campaign(
    campaign: Campaign,
    state: CampaignState,
    stats: ChapterStats,
    stufe: FormStufe,
    now: datetime,
) -> StepResult:
    """Ein Zustands-Schritt: Kapitel abschließen, weiterschalten oder zurücksetzen.

    `stats` gilt fürs AKTUELLE Kapitel-Fenster (seit state.chapter_started_at).
    Höchstens ein Übergang je Aufruf — nach dem Weiterschalten startet das neue
    Fenster leer, der nächste Aufruf prüft es frisch.
    """
    chapter = campaign.chapters[state.chapter_index]
    is_last = state.chapter_index == len(campaign.chapters) - 1
    elapsed = now - state.chapter_started_at

    if chapter.kind is ChapterKind.RECOVERY:
        done = elapsed >= timedelta(days=RECOVERY_CHAPTER_DAYS)
    else:
        done = evaluate_chapter(chapter, stats, stufe).done

    if done:
        # Belohnung je Kapitel nur EINMAL (Idempotenz gegen doppelte Gutschrift).
        first_time = state.chapter_index not in state.xp_granted_chapters
        reward = (CHAPTER_REWARD if first_time else 0.0) + (
            FINALE_REWARD_BONUS if (is_last and first_time) else 0.0
        )
        gold = (CHAPTER_GOLD if first_time else 0) + (
            FINALE_GOLD_BONUS if (is_last and first_time) else 0
        )
        if is_last:
            return StepResult(
                state=None,
                reward_awarded=reward,
                gold_awarded=gold,
                chapter_completed=state.chapter_index,
                campaign_completed=True,
                title_awarded=campaign.title_reward,
            )
        new_state = CampaignState(
            campaign_id=state.campaign_id,
            chapter_index=state.chapter_index + 1,
            chapter_started_at=now,
            xp_granted_chapters=tuple(sorted({*state.xp_granted_chapters, state.chapter_index})),
        )
        return StepResult(
            state=new_state, reward_awarded=reward, gold_awarded=gold, chapter_completed=state.chapter_index
        )

    # Nicht geschafft: 4-Wochen-Regel — dasselbe Kapitel wiederholt sich (Detraining).
    if chapter.kind is not ChapterKind.RECOVERY and elapsed >= timedelta(days=CHAPTER_TIMEOUT_DAYS):
        reset_state = CampaignState(
            campaign_id=state.campaign_id,
            chapter_index=state.chapter_index,
            chapter_started_at=now,
            xp_granted_chapters=state.xp_granted_chapters,
        )
        return StepResult(state=reset_state, chapter_reset=True)

    return StepResult(state=state)


def suggest_campaign(focus: SkillTree | None, terrain=None) -> Campaign:
    """Vorschlag passend zu Fokus (zuerst) bzw. Revier. Fällt auf Fernstraße
    zurück — die breiteste, für jeden sinnvolle Ausdauer-Kampagne."""
    from .terrain import Terrain

    if focus is SkillTree.CLIMBER:
        return CAMPAIGNS["bergkoenigreich"]
    if focus is SkillTree.SPRINTER:
        return CAMPAIGNS["hinterhalt"]
    if focus is SkillTree.ROULEUR:
        return CAMPAIGNS["fernstrasse"]
    if terrain is Terrain.HUEGELIG:
        return CAMPAIGNS["bergkoenigreich"]
    return CAMPAIGNS["fernstrasse"]


# --- Die drei Kampagnen (V1) — je 4 Kapitel, Startwerte tunebar (§21) -----------

_BERGKOENIGREICH = Campaign(
    id="bergkoenigreich",
    title="Das Bergkönigreich",
    subtitle="6 Wochen bis zum Gipfel",
    focus=SkillTree.CLIMBER,
    narrative=(
        "Ein Königreich in den Höhen ruft nach einem, der die Anstiege bezwingt. "
        "Vom Fundament in den Ausläufern bis zum Gipfelsturm — Kapitel für Kapitel "
        "arbeitest du dich nach oben."
    ),
    title_reward="Bergkönig",
    chapters=(
        Chapter(
            key="auslaeufer",
            title="Die Ausläufer",
            narrative="Noch geht es sanft bergan. Lege das aerobe Fundament, auf dem alles Weitere steht.",
            workout="Aerobe Basis: viel ruhige Grundlagen-Zeit (Zone 2), ohne harte Reize.",
            kind=ChapterKind.BUILD,
            goal=ChapterGoal(min_rides=3, min_base_hours=3.0),
            rides_target=3,
            hard_rides_target=0,
        ),
        Chapter(
            key="aufstieg",
            title="Der Aufstieg beginnt",
            narrative="Die Hänge werden steiler. Jetzt kommen die Bossfights am Berg dazu.",
            workout="Schwellen-Intervalle am Anstieg (Hügel-Bosse) plus gesammelte Höhenmeter.",
            kind=ChapterKind.SPECIFIC,
            goal=ChapterGoal(min_hard_rides=3, min_total_ascent_m=800.0),
            rides_target=4,
            hard_rides_target=2,
        ),
        Chapter(
            key="lager",
            title="Lager im Tal",
            narrative="Vor dem Gipfel schlägst du das Lager auf. Die Rast IST der Fortschritt.",
            workout="Erholungswoche: lockeres Ausrollen, kein harter Reiz (§9 Gate 4).",
            kind=ChapterKind.RECOVERY,
            goal=ChapterGoal(),
            rides_target=2,
            hard_rides_target=0,
        ),
        Chapter(
            key="gipfelsturm",
            title="Der Gipfelsturm",
            narrative="Das Finale: EINE große Bergfahrt, die alles zusammenbringt. Erobere die Krone.",
            workout="Eine Fahrt mit den meisten Höhenmetern deiner Kampagne — der Gipfel-Effort.",
            kind=ChapterKind.FINALE,
            goal=ChapterGoal(min_single_ascent_m=500.0),
            rides_target=3,
            hard_rides_target=1,
        ),
    ),
)

_FERNSTRASSE = Campaign(
    id="fernstrasse",
    title="Die Fernstraße",
    subtitle="6 Wochen bis zur großen Fahrt",
    focus=SkillTree.ROULEUR,
    narrative=(
        "Die Straße zieht sich bis zum Horizont. Wer sie meistern will, baut "
        "Ausdauer Meile um Meile — bis zur einen großen Fahrt am Ende."
    ),
    title_reward="Fernfahrer",
    chapters=(
        Chapter(
            key="erste_meilen",
            title="Erste Meilen",
            narrative="Der Grundstein jeder langen Reise: geduldige Kilometer im Grundlagentempo.",
            workout="Aerobe Basis: ruhige Ausdauer-Zeit (Zone 2) aufbauen.",
            kind=ChapterKind.BUILD,
            goal=ChapterGoal(min_rides=3, min_base_hours=3.0),
            rides_target=3,
            hard_rides_target=0,
        ),
        Chapter(
            key="ausdauer",
            title="Ausdauer schmieden",
            narrative="Jetzt wachsen die Distanzen. Sammle Kilometer und gewöhne den Körper ans Lange.",
            workout="Umfang: gesammelte Kilometer über mehrere Ausfahrten.",
            kind=ChapterKind.SPECIFIC,
            goal=ChapterGoal(min_rides=4, min_total_distance_km=150.0),
            rides_target=4,
            hard_rides_target=1,
        ),
        Chapter(
            key="rast",
            title="Rast an der Straße",
            narrative="Eine Woche durchatmen, bevor die große Fahrt ruft. Die Rast füllt dein Mana.",
            workout="Erholungswoche: lockeres Ausrollen, kein harter Reiz (§9 Gate 4).",
            kind=ChapterKind.RECOVERY,
            goal=ChapterGoal(),
            rides_target=2,
            hard_rides_target=0,
        ),
        Chapter(
            key="grosse_fahrt",
            title="Die große Fahrt",
            narrative="Das Finale: EINE lange Ausfahrt, weiter als je zuvor. Die Straße gehört dir.",
            workout="Eine Fahrt mit der größten Distanz deiner Kampagne — die Zielfahrt.",
            kind=ChapterKind.FINALE,
            goal=ChapterGoal(min_single_distance_km=80.0),
            rides_target=3,
            hard_rides_target=0,
        ),
    ),
)

_HINTERHALT = Campaign(
    id="hinterhalt",
    title="Der Hinterhalt",
    subtitle="6 Wochen bis zum Überfall",
    focus=SkillTree.SPRINTER,
    narrative=(
        "Nicht Ausdauer entscheidet hier, sondern der eine explosive Moment. "
        "Schärfe deine Antritte, bis du aus dem Nichts zuschlägst."
    ),
    title_reward="Wegelagerer",
    chapters=(
        Chapter(
            key="beine_wecken",
            title="Beine wecken",
            narrative="Auch der schnellste Angriff braucht ein Fundament. Erst Grundlage, dann Feuer.",
            workout="Aerobe Basis, damit die Spitzen später tragen.",
            kind=ChapterKind.BUILD,
            goal=ChapterGoal(min_rides=3, min_base_hours=2.5),
            rides_target=3,
            hard_rides_target=0,
        ),
        Chapter(
            key="antritte",
            title="Antritte üben",
            narrative="Jetzt zählt die Explosivität: kurze, volle Antritte aus dem Hinterhalt.",
            workout="Sprint-/Spitzenleistungs-Einheiten (anaerobe Kapazität).",
            kind=ChapterKind.SPECIFIC,
            goal=ChapterGoal(min_hard_rides=3),
            rides_target=4,
            hard_rides_target=2,
        ),
        Chapter(
            key="deckung",
            title="Deckung suchen",
            narrative="Vor dem großen Überfall: Ruhe. Frische Beine schlagen härter zu.",
            workout="Erholungswoche: lockeres Ausrollen, kein harter Reiz (§9 Gate 4).",
            kind=ChapterKind.RECOVERY,
            goal=ChapterGoal(),
            rides_target=2,
            hard_rides_target=0,
        ),
        Chapter(
            key="ueberfall",
            title="Der Überfall",
            narrative="Das Finale: ein einziger Spitzenwert, schneller als alles zuvor. Schlag zu.",
            workout="Eine Fahrt mit deiner höchsten Spitzengeschwindigkeit — der Antritt.",
            kind=ChapterKind.FINALE,
            goal=ChapterGoal(min_single_top_speed_kmh=45.0),
            rides_target=3,
            hard_rides_target=1,
        ),
    ),
)

#: Registry aller Kampagnen (Reihenfolge = Katalog-Reihenfolge).
CAMPAIGNS: dict[str, Campaign] = {
    _BERGKOENIGREICH.id: _BERGKOENIGREICH,
    _FERNSTRASSE.id: _FERNSTRASSE,
    _HINTERHALT.id: _HINTERHALT,
}
