"""Tests für die Quest-Engine (§9/§10) — jedes Gate einzeln verankert."""

from datetime import date, timedelta

from saddlequest.core.classification import FormStufe
from saddlequest.core.constants import ZONE2_REQUIRED_SHARE, SkillTree
from saddlequest.core.pmc import current_fitness, mana_share
from saddlequest.core.quests import (
    DailyRideFacts,
    QuestBasis,
    QuestType,
    WeeklyProgress,
    daily_quest,
    daily_quest_check,
    daily_quest_done,
    recovery_gate_active,
    weekly_progress,
    weekly_quest,
    weekly_quest_done,
)
from saddlequest.core.terrain import Terrain

TODAY = date(2026, 7, 6)
YESTERDAY = TODAY - timedelta(days=1)


def _loads(*pairs):
    return {TODAY - timedelta(days=offset): score for offset, score in pairs}


# --- Onboarding (§7) --------------------------------------------------------------


def test_ohne_schwelle_kommt_die_aufnahmepruefung():
    quest = daily_quest({}, TODAY, stufe=None)
    assert quest.quest_type is QuestType.ONBOARDING
    assert quest.duration_min == 20


# --- Gate 1: Bereitschaft / Übertrainings-Bremse (§9, §14) -------------------------


def test_tiefes_mana_sperrt_harte_quests():
    # 14 Tage Historie mit hartem Block: Ermüdung weit über Form → Mana tief.
    # (Lockere Tage <80 dazwischen, damit nicht schon die Zwei-harte-Tage-Regel greift.)
    loads = _loads(*[(i, 100.0 if i % 2 else 70.0) for i in range(1, 15)])
    quest = daily_quest(loads, TODAY, FormStufe.WANDERER)
    assert quest.quest_type is QuestType.RECOVERY
    assert "Mana" in quest.reason


def test_auslaugende_fahrt_heute_schaltet_die_bremse_scharf():
    """§9 Sicherheitsventil: Eine große Einheit HEUTE muss Gate 1 auslösen —
    auch wenn der Stand von gestern noch hart erlaubt hätte. Sonst bietet die
    Quest einen Boss an, während der Spiegel „Mana leer" zeigt (echter Bug).
    """
    # Ausgeruht bis gestern (Frische ~0), dann heute eine auslaugende Einheit.
    loads = _loads((25, 40.0), (18, 40.0), (0, 250.0))
    quest = daily_quest(loads, TODAY, FormStufe.WANDERER)
    assert quest.quest_type is QuestType.RECOVERY
    assert "Mana" in quest.reason


def test_kurze_historie_ohne_frische_gate():
    # Eine einzige moderate Fahrt gestern darf NICHT alles sperren — die
    # Frische ist am Anfang strukturell negativ und noch bedeutungslos.
    loads = _loads((1, 60.0))
    quest = daily_quest(loads, TODAY, FormStufe.WANDERER)
    assert quest.quest_type is not QuestType.RECOVERY


def test_recovery_gate_active_ist_die_eine_wahrheit_fuer_rast():
    """Der geteilte Helper (Spiegel + Quest fragen ihn) muss genau dann anziehen,
    wenn die Quest auf RECOVERY stellt — sonst widerspräche der Spiegel der Quest."""
    tief = _loads(*[(i, 100.0 if i % 2 else 70.0) for i in range(1, 15)])
    assert recovery_gate_active(tief, TODAY) is True
    assert daily_quest(tief, TODAY, FormStufe.WANDERER).quest_type is QuestType.RECOVERY


def test_junge_historie_haelt_die_harte_bremse_dormant():
    """Bei kurzer Historie bleibt die HARTE Bremse (Gate 1, erzwungene Rast) dormant
    — die PMC-Zahlen sind noch bedeutungslos. Der Spiegel kommandiert dann keine
    Rast (recovery_gate_active False). Niedriges Mana führt aber trotzdem nicht zum
    Boss: die weiche Bereitschafts-Bremse gibt Grundlage (kein Widerspruch)."""
    loads = _loads((1, 60.0))  # eine moderate Fahrt gestern → Historie 2 Tage
    assert mana_share(current_fitness(loads, TODAY)) < 0.5  # Mana niedrig
    assert recovery_gate_active(loads, TODAY) is False  # aber keine erzwungene Rast
    quest = daily_quest(loads, TODAY, FormStufe.WANDERER)
    assert quest.quest_type is QuestType.ZONE2_PATROL  # Grundlage, kein Boss


def test_zwei_harte_tage_erzwingen_rast():
    loads = _loads((1, 90.0), (2, 85.0))
    quest = daily_quest(loads, TODAY, FormStufe.WANDERER)
    assert quest.quest_type is QuestType.RECOVERY


def test_rast_saison_flag_gewinnt():
    quest = daily_quest({}, TODAY, FormStufe.VETERAN, rest_week=True)
    assert quest.quest_type is QuestType.RECOVERY
    assert "Rast-Saison" in quest.reason


# --- Fokus-Deklaration (§12): lenkt den harten Slot, nie die Gates -----------------


def test_sprinter_fokus_bekommt_den_hinterhalt():
    quest = daily_quest({}, TODAY, FormStufe.WANDERER, focus=SkillTree.SPRINTER)
    assert quest.quest_type is QuestType.SPRINT_AMBUSH
    assert "5×15" in quest.workout  # Dosierung nach Stufe (Wanderer: 5 Antritte)


def test_andere_foki_bekommen_den_boss():
    for focus in (SkillTree.CLIMBER, SkillTree.ROULEUR, None):
        quest = daily_quest({}, TODAY, FormStufe.WANDERER, focus=focus)
        assert quest.quest_type is QuestType.HILL_BOSS


def test_fokus_ueberstimmt_keine_gates():
    # Zwei harte Tage in Folge: auch ein Sprinter-Fokus erzwingt keine Härte.
    loads = _loads((1, 90.0), (2, 85.0))
    quest = daily_quest(loads, TODAY, FormStufe.WANDERER, focus=SkillTree.SPRINTER)
    assert quest.quest_type is QuestType.RECOVERY


# --- Gelände-Boss (§9): das Revier verpackt den harten Slot, ändert ihn nie --------


def test_flaches_revier_bekommt_den_gegenwind_boss():
    quest = daily_quest({}, TODAY, FormStufe.WANDERER, terrain=Terrain.FLACH)
    assert quest.quest_type is QuestType.HILL_BOSS
    assert quest.title == "Der Gegenwind-Boss"
    # Die Narrative darf den Anstieg ERWÄHNEN („Kein Anstieg nötig"), aber
    # nicht VERLANGEN — die Ortsangabe ist die Gerade/der Wind.
    assert "am Anstieg" not in quest.narrative
    assert "gegen den Wind" in quest.narrative


def test_huegeliges_revier_bekommt_den_huegel_boss():
    quest = daily_quest({}, TODAY, FormStufe.WANDERER, terrain=Terrain.HUEGELIG)
    assert quest.quest_type is QuestType.HILL_BOSS
    assert quest.title == "Der Hügel-Boss"
    assert "Anstieg" in quest.narrative


def test_wind_faerbt_den_gegenwind_boss():
    # Weht es am Fahrort, nennt der Gegenwind-Boss den Wind wörtlich.
    windig = daily_quest({}, TODAY, FormStufe.WANDERER, terrain=Terrain.FLACH, windy_today=True)
    still = daily_quest({}, TODAY, FormStufe.WANDERER, terrain=Terrain.FLACH, windy_today=False)
    assert windig.title == "Der Gegenwind-Boss"
    assert "heute steht der Wind wirklich" in windig.narrative
    assert "heute steht der Wind wirklich" not in still.narrative
    # Nur die Narrative ändert sich — das Trainingsziel bleibt identisch (§3).
    assert windig.workout == still.workout
    assert windig.intervals == still.intervals


def test_aufbau_etappe_ersetzt_den_boss_durch_grundlage():
    # Ausgeruht, kein harter Tag → normalerweise Boss. In der Aufbau-Etappe einer
    # Kampagne (§10 Typ 3) stattdessen die Grundlagen-Patrouille.
    boss = daily_quest({}, TODAY, FormStufe.WANDERER)
    base = daily_quest({}, TODAY, FormStufe.WANDERER, base_phase=True)
    assert boss.quest_type is QuestType.HILL_BOSS
    assert base.quest_type is QuestType.ZONE2_PATROL


def test_aufbau_etappe_hebt_die_gates_nicht_aus():
    # Zwei harte Tage → Erholung; base_phase ändert daran nichts (Gate 1 zuerst).
    loads = _loads((1, 100.0), (2, 100.0))
    q = daily_quest(loads, TODAY, FormStufe.WANDERER, base_phase=True)
    assert q.quest_type is QuestType.RECOVERY


def test_wind_erzwingt_niemals_eine_harte_quest():
    # Der Moat: Wetter ändert das WAS/Wie-es-heißt, nie das OB. Zwei harte Tage
    # in Folge → Erholungs-Quest, egal wie es weht.
    loads = _loads((1, 100.0), (2, 100.0))
    quest = daily_quest(loads, TODAY, FormStufe.WANDERER, windy_today=True)
    assert quest.quest_type is QuestType.RECOVERY


def test_climber_fokus_erzwingt_den_anstieg_auch_im_flachen():
    # Aspiration schlägt Revier (§12): Wer Bergfahrer werden will, sucht den
    # Anstieg — auch wenn der Alltag flach ist.
    quest = daily_quest(
        {}, TODAY, FormStufe.WANDERER, focus=SkillTree.CLIMBER, terrain=Terrain.FLACH
    )
    assert quest.title == "Der Hügel-Boss"


def test_unbekanntes_revier_wird_wie_flach_verpackt():
    # None = keine Fahrt mit Höhendaten. Die vorsichtige Wahl: „am Anstieg"
    # ist die Aussage, die schiefgehen kann.
    quest = daily_quest({}, TODAY, FormStufe.WANDERER, terrain=None)
    assert quest.title == "Der Gegenwind-Boss"


def test_verpackung_aendert_das_workout_nicht():
    # Schwellen-Intervalle sind gelände-unabhängig: gleiche Dosis, gleiches
    # Workout — nur die Narrative wechselt den Schauplatz.
    flach = daily_quest({}, TODAY, FormStufe.VETERAN, terrain=Terrain.FLACH)
    huegel = daily_quest({}, TODAY, FormStufe.VETERAN, terrain=Terrain.HUEGELIG)
    assert flach.workout == huegel.workout
    assert flach.intervals == huegel.intervals == (5, 5)
    assert flach.quest_type is huegel.quest_type is QuestType.HILL_BOSS


# --- Gate 2: Verteilung 80/20 ------------------------------------------------------


def test_gestern_hart_heute_grundlage():
    loads = _loads((1, 95.0))
    quest = daily_quest(loads, TODAY, FormStufe.WANDERER)
    assert quest.quest_type is QuestType.ZONE2_PATROL


def test_genug_haerte_in_der_woche_heisst_locker():
    # 1 harter + 3 lockere Tage → Härteanteil 25 % ≥ 20 % → Zone 2.
    loads = _loads((2, 90.0), (3, 40.0), (4, 40.0), (5, 40.0))
    quest = daily_quest(loads, TODAY, FormStufe.WANDERER)
    assert quest.quest_type is QuestType.ZONE2_PATROL
    assert "80/20" in quest.reason


def test_ausgeruht_und_nur_lockeres_training_dann_boss():
    # Aufgebaute Form aus lockeren Wochen, dann ausgeruht (Mana ≥ 50 %): nichts
    # Hartes → der Boss wartet. Der Kontrast steht unten (test_niedriges_mana_gibt_
    # grundlage_statt_boss): dieselbe „nur locker"-Lage bei tiefem Mana → Grundlage.
    loads = _loads(*[(i, 60.0) for i in range(9, 52)])  # locker aufgebaut, letzte 8 Tage Rast
    assert mana_share(current_fitness(loads, TODAY)) >= 0.5  # wirklich frisch
    quest = daily_quest(loads, TODAY, FormStufe.WANDERER)
    assert quest.quest_type is QuestType.HILL_BOSS


def test_sicherheit_stuft_eingefrorenen_boss_herunter():
    """§9 Gedächtnis, EINE Ausnahme: Ein festgeschriebener Boss, den die Bereit-
    schaft heute nicht mehr hergibt (frisch = Grundlage, z. B. nach einem Deploy),
    darf heruntergestuft werden — außer er ist schon erledigt. Nie umgekehrt."""
    from saddlequest.api.services import _should_downgrade_frozen

    boss = daily_quest({}, TODAY, FormStufe.WANDERER)  # leere Last → Boss
    base = daily_quest(
        _loads(*[(i, 50.0) for i in range(5, 20)]), TODAY, FormStufe.WANDERER
    )  # tiefes Mana → Grundlage
    assert boss.quest_type is QuestType.HILL_BOSS
    assert base.quest_type is QuestType.ZONE2_PATROL

    # Boss steht, frisch wäre Grundlage, nichts erledigt → herunterstufen.
    assert _should_downgrade_frozen(boss, base, []) is True
    # Boss bereits gestellt (harte Fahrt heute) → bleibt stehen (Leistung zählt).
    hart = [DailyRideFacts(moving_time_s=3600, is_hard=True)]
    assert _should_downgrade_frozen(boss, base, hart) is False
    # Nie hochstufen: stehende Grundlage bleibt, auch wenn frisch ein Boss käme.
    assert _should_downgrade_frozen(base, boss, []) is False


def test_niedriges_mana_gibt_grundlage_statt_boss():
    """Die weiche Bereitschafts-Bremse (§9): Unter BOSS_MANA_FLOOR (≈50 % Mana) gibt
    es Grundlage statt Boss — nicht als erzwungene Rast (Frische ist noch über der
    harten Schwelle), sondern „heute noch nicht frisch genug". Genau der Fall, den
    der Spiegel als niedriges Mana zeigt: so widersprechen sich Spiegel und Quest
    nie mehr (16 % Mana + Boss)."""
    # Genug Historie (Warm-up vorbei), aufgebaut und leicht verausgabt → Mana tief,
    # Frische aber noch über der harten Blockschwelle (kein RECOVERY).
    loads = _loads(*[(i, 50.0) for i in range(5, 20)])  # 15 Trainingstage, 4 Tage Rast
    snap = current_fitness(loads, TODAY)
    assert mana_share(snap) < 0.5  # der Spiegel zeigt niedriges Mana
    assert snap.freshness >= -10.0  # aber die harte Bremse (Gate 1) greift NICHT
    quest = daily_quest(loads, TODAY, FormStufe.WANDERER)
    assert quest.quest_type is QuestType.ZONE2_PATROL
    assert quest.reason_key == "questContent.reason.manaNotFull"


def test_frischer_nutzer_mit_stufe_bekommt_boss():
    quest = daily_quest({}, TODAY, FormStufe.NEULING)
    assert quest.quest_type is QuestType.HILL_BOSS


# --- Gate 3: Skalierung nach Form-Stufe (§9-Beispiel wörtlich) ---------------------


def test_boss_dosis_neuling_3x3_veteran_5x5():
    neuling = daily_quest({}, TODAY, FormStufe.NEULING)
    veteran = daily_quest({}, TODAY, FormStufe.VETERAN)
    assert neuling.intervals == (3, 3)
    assert veteran.intervals == (5, 5)


def test_zone2_dauer_skaliert_mit_stufe():
    loads = _loads((1, 95.0))
    neuling = daily_quest(loads, TODAY, FormStufe.NEULING)
    veteran = daily_quest(loads, TODAY, FormStufe.VETERAN)
    assert neuling.duration_min == 45
    assert veteran.duration_min == 90


# --- Wochen-Quest (§10 Typ 2) -------------------------------------------------------


def test_wochenquest_dosiert_nach_stufe():
    assert weekly_quest(FormStufe.NEULING).rides_target == 3
    assert weekly_quest(FormStufe.VETERAN).rides_target == 4
    assert weekly_quest(FormStufe.NEULING).hard_rides_target == 1


def test_wochenfortschritt_zaehlt_tage_und_einzelne_harte_fahrten():
    monday = TODAY - timedelta(days=TODAY.weekday())
    today = monday + timedelta(days=2)
    loads = {
        monday: 140.0,  # harter TAG durch Volumen (z. B. 3 lockere Fahrten)
        monday + timedelta(days=1): 40.0,  # locker
        monday - timedelta(days=2): 100.0,  # letzte Woche — zählt nicht
    }
    hard_by_day = {
        monday: 0,  # KEINE einzelne harte Fahrt — nur gestapeltes Volumen
        monday + timedelta(days=1): 1,  # eine einzelne harte Fahrt
        monday - timedelta(days=2): 1,  # letzte Woche — zählt nicht
    }
    progress = weekly_progress(loads, today, hard_by_day)
    assert progress.rides_done == 2  # zwei Trainingstage (Last > 0)
    # Bossfight = einzelne harte Fahrt; der reine Volumen-Tag zählt NICHT mit.
    assert progress.hard_rides_done == 1
    # Ohne Härte-Info (Rückwärtskompatibilität): keine harten Fahrten gezählt.
    assert weekly_progress(loads, today).hard_rides_done == 0


# --- Tages-Quest: Erledigt-Status gegen echte Fahrten (§10 „verifizierbar") --------


def _zone2_quest():
    # Gestern hart → heute Grundlagen-Patrouille (WANDERER: 60 Min).
    quest = daily_quest(_loads((1, 100.0)), TODAY, FormStufe.WANDERER)
    assert quest.quest_type is QuestType.ZONE2_PATROL
    assert quest.duration_min == 60
    return quest


def _boss_quest():
    # Mana voll, kein Fokus → Hügel-Boss (Intervalle).
    quest = daily_quest({}, TODAY, FormStufe.WANDERER)
    assert quest.quest_type is QuestType.HILL_BOSS
    assert quest.intervals is not None
    return quest


def test_grundlagen_quest_erfuellt_durch_lockere_einheit():
    rides = [DailyRideFacts(moving_time_s=60 * 60, is_hard=False)]
    assert daily_quest_done(_zone2_quest(), rides)


def test_grundlagen_quest_zu_kurz_ist_offen():
    rides = [DailyRideFacts(moving_time_s=59 * 60, is_hard=False)]
    assert not daily_quest_done(_zone2_quest(), rides)


def test_zwei_kurze_spins_ersetzen_die_grundlage_nicht():
    # Übertrainings-Bremse: zwei 40-Min-Fahrten sind KEINE 60-Min-Einheit,
    # und die zweite zählt darum auch nicht zur Erfüllung.
    rides = [
        DailyRideFacts(moving_time_s=40 * 60, is_hard=False),
        DailyRideFacts(moving_time_s=40 * 60, is_hard=False),
    ]
    assert not daily_quest_done(_zone2_quest(), rides)


def test_harte_fahrt_erfuellt_den_lockeren_slot_nicht():
    rides = [DailyRideFacts(moving_time_s=90 * 60, is_hard=True)]
    assert not daily_quest_done(_zone2_quest(), rides)


def test_boss_quest_erfuellt_durch_harte_fahrt():
    rides = [DailyRideFacts(moving_time_s=50 * 60, is_hard=True)]
    assert daily_quest_done(_boss_quest(), rides)


def test_boss_quest_ohne_harte_fahrt_bleibt_offen():
    rides = [DailyRideFacts(moving_time_s=120 * 60, is_hard=False)]
    assert not daily_quest_done(_boss_quest(), rides)


def test_onboarding_hat_keinen_tages_erledigt_status():
    quest = daily_quest({}, TODAY, stufe=None)
    rides = [DailyRideFacts(moving_time_s=60 * 60, is_hard=False)]
    assert not daily_quest_done(quest, rides)


def test_ohne_fahrten_ist_nichts_erfuellt():
    assert not daily_quest_done(_zone2_quest(), [])
    assert not daily_quest_done(_boss_quest(), [])



# --- Echte Zonenprüfung mit Watt/Puls (Entscheidung 18.12.2026) -------------------


def test_gemessene_zone2_erfuellt_echt():
    rides = [DailyRideFacts(moving_time_s=60 * 60, is_hard=False, zone2_s=50 * 60)]
    check = daily_quest_check(_zone2_quest(), rides)
    assert check.done and check.basis is QuestBasis.MEASURED


def test_gemessen_lang_aber_nicht_in_zone2_bleibt_offen():
    # Mit Watt/Puls zählt die echte Zone: 90 min locker getrödelt (Zone 1) oder
    # knapp unter „hart" im Sweetspot sind keine Zone-2-Einheit.
    rides = [DailyRideFacts(moving_time_s=90 * 60, is_hard=False, zone2_s=10 * 60)]
    check = daily_quest_check(_zone2_quest(), rides)
    assert not check.done and check.basis is None


def test_gemessene_zone2_braucht_den_mindestanteil():
    need = 60 * 60
    knapp = DailyRideFacts(moving_time_s=need, is_hard=False, zone2_s=ZONE2_REQUIRED_SHARE * need)
    drunter = DailyRideFacts(moving_time_s=need, is_hard=False, zone2_s=ZONE2_REQUIRED_SHARE * need - 1)
    assert daily_quest_done(_zone2_quest(), [knapp])
    assert not daily_quest_done(_zone2_quest(), [drunter])


def test_gps_fahrt_erfuellt_nur_geschaetzt():
    rides = [DailyRideFacts(moving_time_s=60 * 60, is_hard=False, zone2_s=None)]
    check = daily_quest_check(_zone2_quest(), rides)
    assert check.done and check.basis is QuestBasis.ESTIMATED


def test_messung_geht_der_schaetzung_vor():
    rides = [
        DailyRideFacts(moving_time_s=60 * 60, is_hard=False, zone2_s=None),
        DailyRideFacts(moving_time_s=60 * 60, is_hard=False, zone2_s=55 * 60),
    ]
    assert daily_quest_check(_zone2_quest(), rides).basis is QuestBasis.MEASURED


def test_gemessene_harte_fahrt_erfuellt_zone2_nicht():
    rides = [DailyRideFacts(moving_time_s=90 * 60, is_hard=True, zone2_s=80 * 60)]
    assert not daily_quest_done(_zone2_quest(), rides)


def test_boss_quest_hat_keine_zonen_basis():
    rides = [DailyRideFacts(moving_time_s=50 * 60, is_hard=True)]
    check = daily_quest_check(_boss_quest(), rides)
    assert check.done and check.basis is None

# --- Wochen-Konsistenz-Quest: Erledigt-Status (§11 Gold-Vergabe) ------------------


def test_wochenquest_erfuellt_wenn_beide_ziele_erreicht():
    quest = weekly_quest(FormStufe.NEULING)  # 3 Fahrten, 1 Bossfight
    progress = WeeklyProgress(rides_done=3, hard_rides_done=1)
    assert weekly_quest_done(progress, quest)


def test_wochenquest_offen_bei_zu_wenig_fahrten():
    quest = weekly_quest(FormStufe.NEULING)
    progress = WeeklyProgress(rides_done=2, hard_rides_done=1)
    assert not weekly_quest_done(progress, quest)


def test_wochenquest_offen_ohne_bossfight():
    quest = weekly_quest(FormStufe.NEULING)
    progress = WeeklyProgress(rides_done=3, hard_rides_done=0)
    assert not weekly_quest_done(progress, quest)


def test_wochenquest_erfuellt_bei_uebererfuellung():
    quest = weekly_quest(FormStufe.NEULING)
    progress = WeeklyProgress(rides_done=5, hard_rides_done=2)
    assert weekly_quest_done(progress, quest)


# --- Quest-Tausch (kürzer / leichter / länger) ------------------------------------

from saddlequest.core.quests import SwapKind, quest_variant, swap_options  # noqa: E402


def _fresh_boss(stufe=FormStufe.VETERAN):
    loads = {TODAY - timedelta(days=i): 50.0 for i in range(5, 47, 2)}
    quest = daily_quest(loads, TODAY, stufe)
    assert quest.quest_type is QuestType.HILL_BOSS
    return quest


def test_tausch_erhoeht_die_intensitaet_nie():
    """Länger heißt mehr vom Gleichen; aus Grundlage wird nie ein Boss."""
    zone2 = daily_quest(_loads((1, 100.0)), TODAY, FormStufe.WANDERER)
    assert zone2.quest_type is QuestType.ZONE2_PATROL
    for kind in SwapKind:
        variant = quest_variant(zone2, kind, FormStufe.WANDERER)
        assert variant is not None
        assert variant.quest_type in (QuestType.ZONE2_PATROL, QuestType.RECOVERY)


def test_grundlage_kuerzer_und_laenger():
    zone2 = daily_quest(_loads((1, 100.0)), TODAY, FormStufe.WANDERER)
    shorter = quest_variant(zone2, SwapKind.SHORTER, FormStufe.WANDERER)
    longer = quest_variant(zone2, SwapKind.LONGER, FormStufe.WANDERER)
    assert shorter.duration_min == 40 and longer.duration_min == 80
    assert "40" in shorter.narrative and "80" in longer.workout
    assert shorter.reason_key == "questContent.reason.swappedShorter"
    assert quest_variant(zone2, SwapKind.EASIER, FormStufe.WANDERER).quest_type is QuestType.RECOVERY


def test_boss_varianten_aendern_nur_die_intervallzahl():
    boss = _fresh_boss()
    count, minutes = boss.intervals
    assert quest_variant(boss, SwapKind.SHORTER, FormStufe.VETERAN).intervals == (count - 1, minutes)
    assert quest_variant(boss, SwapKind.LONGER, FormStufe.VETERAN).intervals == (count + 1, minutes)
    assert quest_variant(boss, SwapKind.EASIER, FormStufe.VETERAN).quest_type is QuestType.ZONE2_PATROL


def test_rast_hat_keine_varianten():
    rest = daily_quest(_loads((1, 100.0), (2, 100.0)), TODAY, FormStufe.WANDERER)
    assert rest.quest_type is QuestType.RECOVERY
    assert swap_options(rest, FormStufe.WANDERER) == []


def test_grenzen_der_varianten():
    zone2 = daily_quest(_loads((1, 100.0)), TODAY, FormStufe.NEULING)
    shortest = quest_variant(zone2, SwapKind.SHORTER, FormStufe.NEULING)
    assert shortest.duration_min == 30
    assert quest_variant(shortest, SwapKind.SHORTER, FormStufe.NEULING) is None



# --- Weitere Trainingsarten: Sweet Spot, VO2max, Fernritt -------------------------

from saddlequest.core.quests import HARD_QUEST_TYPES  # noqa: E402

THURSDAY = date(2026, 12, 24)
SATURDAY = date(2026, 12, 26)
SUNDAY = date(2026, 12, 27)


def _fresh(today, hard_days: int = 0):
    """Ausgeruht (Mana voll), mit `hard_days` harten Tagen 16+ Tage zurück
    (außerhalb der 80/20-Woche, aber in den 4 Wochen der Rotation)."""
    loads = {today - timedelta(days=i): 50.0 for i in range(5, 47, 2)}
    for k in range(hard_days):
        loads[today - timedelta(days=16 + 2 * k)] = 85.0
    return loads


def test_harter_slot_rotiert_ohne_historie_erst_der_boss():
    assert daily_quest(_fresh(THURSDAY), THURSDAY, FormStufe.WANDERER).quest_type is QuestType.HILL_BOSS


def test_harter_slot_rotiert_weiter_mit_jedem_harten_tag():
    types = [
        daily_quest(_fresh(THURSDAY, n), THURSDAY, FormStufe.WANDERER).quest_type for n in range(3)
    ]
    assert types == [QuestType.HILL_BOSS, QuestType.SWEET_SPOT, QuestType.VO2MAX]


def test_neuling_bekommt_noch_kein_vo2max():
    types = {
        daily_quest(_fresh(THURSDAY, n), THURSDAY, FormStufe.NEULING).quest_type for n in range(4)
    }
    assert QuestType.VO2MAX not in types
    assert types <= {QuestType.HILL_BOSS, QuestType.SWEET_SPOT}


def test_sprinter_wechselt_zwischen_sprint_und_vo2max():
    types = [
        daily_quest(_fresh(THURSDAY, n), THURSDAY, FormStufe.WANDERER, focus=SkillTree.SPRINTER).quest_type
        for n in range(2)
    ]
    assert types == [QuestType.SPRINT_AMBUSH, QuestType.VO2MAX]


def test_neue_harte_arten_sind_erledigt_durch_harte_fahrt():
    q = daily_quest(_fresh(THURSDAY, 1), THURSDAY, FormStufe.WANDERER)
    assert q.quest_type is QuestType.SWEET_SPOT and q.quest_type in HARD_QUEST_TYPES
    assert daily_quest_done(q, [DailyRideFacts(moving_time_s=3600, is_hard=True)])
    assert not daily_quest_done(q, [DailyRideFacts(moving_time_s=3600, is_hard=False)])


def test_sprint_hinterhalt_kann_erledigt_werden():
    """Früher fiel der Sprint durch den Check (keine `intervals`) und galt nie als erledigt."""
    q = daily_quest(_fresh(THURSDAY), THURSDAY, FormStufe.WANDERER, focus=SkillTree.SPRINTER)
    assert q.quest_type is QuestType.SPRINT_AMBUSH
    assert daily_quest_done(q, [DailyRideFacts(moving_time_s=3600, is_hard=True)])


def test_fernritt_am_wochenende_statt_grundlage():
    loads = _fresh(SATURDAY)
    loads[SATURDAY - timedelta(days=1)] = 100.0  # gestern hart → lockerer Slot
    q = daily_quest(loads, SATURDAY, FormStufe.VETERAN)
    assert q.quest_type is QuestType.LONG_RIDE and q.duration_min == 180
    weekday = daily_quest(_fresh(THURSDAY) | {THURSDAY - timedelta(days=1): 100.0}, THURSDAY, FormStufe.VETERAN)
    assert weekday.quest_type is QuestType.ZONE2_PATROL


def test_nur_ein_fernritt_pro_wochenende():
    loads = _fresh(SUNDAY)
    loads[SATURDAY] = 85.0  # Samstag schon lang gefahren (und damit „gestern hart")
    q = daily_quest(loads, SUNDAY, FormStufe.VETERAN)
    assert q.quest_type is QuestType.ZONE2_PATROL


def test_fernritt_zaehlt_auch_als_harter_tag_verbucht():
    loads = _fresh(SATURDAY)
    loads[SATURDAY - timedelta(days=1)] = 100.0
    q = daily_quest(loads, SATURDAY, FormStufe.WANDERER)
    assert q.quest_type is QuestType.LONG_RIDE
    assert daily_quest_done(q, [DailyRideFacts(moving_time_s=q.duration_min * 60, is_hard=True)])
    assert not daily_quest_done(q, [DailyRideFacts(moving_time_s=3600, is_hard=False)])


def test_tausch_fuer_neue_arten():
    sweet = daily_quest(_fresh(THURSDAY, 1), THURSDAY, FormStufe.WANDERER)
    count, minutes = sweet.intervals
    assert quest_variant(sweet, SwapKind.LONGER, FormStufe.WANDERER).intervals == (count + 1, minutes)
    assert quest_variant(sweet, SwapKind.EASIER, FormStufe.WANDERER).quest_type is QuestType.ZONE2_PATROL
