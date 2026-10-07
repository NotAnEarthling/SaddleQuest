"""Tests für die reine Kampagnen-Engine (§10 Typ 3) — ohne DB, ohne Netz."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from saddlequest.core.campaigns import (
    CAMPAIGNS,
    CHAPTER_GOLD,
    CHAPTER_REWARD,
    CHAPTER_TIMEOUT_DAYS,
    FINALE_GOLD_BONUS,
    FINALE_REWARD_BONUS,
    RECOVERY_CHAPTER_DAYS,
    CampaignState,
    ChapterKind,
    ChapterStats,
    evaluate_chapter,
    step_campaign,
    suggest_campaign,
)
from saddlequest.core.classification import FormStufe
from saddlequest.core.constants import SkillTree

NOW = datetime(2026, 7, 31, 12, 0, 0)
BERG = CAMPAIGNS["bergkoenigreich"]


def _state(idx: int, started: datetime, granted=()):
    return CampaignState("bergkoenigreich", idx, started, tuple(granted))


# --- Vorschlag --------------------------------------------------------------


def test_vorschlag_folgt_dem_fokus():
    assert suggest_campaign(SkillTree.CLIMBER).id == "bergkoenigreich"
    assert suggest_campaign(SkillTree.SPRINTER).id == "hinterhalt"
    assert suggest_campaign(SkillTree.ROULEUR).id == "fernstrasse"


def test_vorschlag_faellt_auf_ausdauer_zurueck():
    from saddlequest.core.terrain import Terrain

    assert suggest_campaign(None).id == "fernstrasse"
    assert suggest_campaign(None, Terrain.HUEGELIG).id == "bergkoenigreich"


# --- Kapitel-Auswertung -----------------------------------------------------


def test_alle_kampagnen_haben_erholung_und_finale():
    for camp in CAMPAIGNS.values():
        kinds = [c.kind for c in camp.chapters]
        assert ChapterKind.RECOVERY in kinds
        assert kinds[-1] is ChapterKind.FINALE


def test_kapitelziel_erreicht():
    kapitel = BERG.chapters[0]  # Ausläufer: 3 Fahrten + 3 Grundlagen-Stunden
    knapp = ChapterStats(ride_count=3, base_hours=3.0)
    prog = evaluate_chapter(kapitel, knapp, FormStufe.PFADFINDER)
    assert prog.done
    assert prog.fraction == 1.0


def test_kapitelziel_verfehlt_zeigt_teilfortschritt():
    kapitel = BERG.chapters[0]
    halb = ChapterStats(ride_count=3, base_hours=1.5)  # Stunden erst halb
    prog = evaluate_chapter(kapitel, halb, FormStufe.PFADFINDER)
    assert not prog.done
    assert 0.0 < prog.fraction < 1.0


def test_dosis_skaliert_mit_der_form_stufe():
    kapitel = BERG.chapters[0]  # Basis: 3.0 Grundlagen-Stunden
    stats = ChapterStats(ride_count=3, base_hours=2.0)
    # Neuling (Faktor 0,6 → 1,8 h Ziel) schafft es, Legende (Faktor 1,5 → 4,5 h) nicht.
    assert evaluate_chapter(kapitel, stats, FormStufe.NEULING).done
    assert not evaluate_chapter(kapitel, stats, FormStufe.LEGENDE).done


# --- Zustands-Schritte ------------------------------------------------------


def test_kapitel_abschluss_schaltet_weiter_und_belohnt():
    state = _state(0, NOW - timedelta(days=5))
    stats = ChapterStats(ride_count=3, base_hours=4.0)
    res = step_campaign(BERG, state, stats, FormStufe.PFADFINDER, NOW)
    assert res.chapter_completed == 0
    assert res.state is not None and res.state.chapter_index == 1
    assert res.state.chapter_started_at == NOW  # neues Fenster startet jetzt
    assert res.reward_awarded == CHAPTER_REWARD
    assert res.gold_awarded == CHAPTER_GOLD
    assert not res.campaign_completed


def test_erholungskapitel_schaltet_zeitbasiert():
    rec_idx = next(i for i, c in enumerate(BERG.chapters) if c.kind is ChapterKind.RECOVERY)
    frisch = _state(rec_idx, NOW - timedelta(days=2))
    assert step_campaign(BERG, frisch, ChapterStats(), FormStufe.PFADFINDER, NOW).state.chapter_index == rec_idx
    reif = _state(rec_idx, NOW - timedelta(days=RECOVERY_CHAPTER_DAYS))
    res = step_campaign(BERG, reif, ChapterStats(), FormStufe.PFADFINDER, NOW)
    assert res.chapter_completed == rec_idx  # nach einer Woche weiter


def test_vier_wochen_regel_wiederholt_dasselbe_kapitel():
    state = _state(1, NOW - timedelta(days=CHAPTER_TIMEOUT_DAYS))  # Kapitel 1 offen, 4 Wochen
    res = step_campaign(BERG, state, ChapterStats(), FormStufe.PFADFINDER, NOW)
    assert res.chapter_reset
    assert res.state.chapter_index == 1  # NICHT die ganze Kampagne, nur dieses Kapitel
    assert res.state.chapter_started_at == NOW  # Uhr + Fenster starten neu
    assert res.reward_awarded == 0.0
    assert res.gold_awarded == 0


def test_finale_schliesst_die_kampagne_mit_titel_und_bonus():
    last = len(BERG.chapters) - 1
    state = _state(last, NOW - timedelta(days=3))
    stats = ChapterStats(best_single_ascent_m=1000.0)  # dickes Finale
    res = step_campaign(BERG, state, stats, FormStufe.PFADFINDER, NOW)
    assert res.campaign_completed
    assert res.state is None  # Kampagne beendet → kein aktiver Zustand mehr
    assert res.title_awarded == "Bergkönig"
    assert res.reward_awarded == CHAPTER_REWARD + FINALE_REWARD_BONUS
    assert res.gold_awarded == CHAPTER_GOLD + FINALE_GOLD_BONUS


def test_bonus_xp_hebt_das_level_paragraph5_ausnahme():
    # Die bewusste §5-Ausnahme: verifizierte Kampagnen-Belohnung fließt ins Level.
    from saddlequest.core.progression import character_progress

    ohne = character_progress({})
    mit = character_progress({}, bonus_xp=500.0)
    assert ohne.total_xp == 0.0 and ohne.level == 1
    assert mit.total_xp == 500.0 and mit.level > ohne.level
    # Negativ wird geschluckt (nie Abzug) — „Level sinkt nie".
    assert character_progress({}, bonus_xp=-100.0).total_xp == 0.0


def test_offenes_kapitel_bleibt_unveraendert():
    state = _state(0, NOW - timedelta(days=3))
    res = step_campaign(BERG, state, ChapterStats(ride_count=1), FormStufe.PFADFINDER, NOW)
    assert res.state == state
    assert res.reward_awarded == 0.0
    assert res.gold_awarded == 0
    assert not res.chapter_reset and not res.campaign_completed
