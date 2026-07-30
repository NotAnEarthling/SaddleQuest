"""Tests für den Achievement-Kern (core/achievements.py, §11)."""

from saddlequest.core.achievements import (
    ACHIEVEMENTS,
    TIER_ORDER,
    AchievementStats,
    Tier,
    _tier_for,
    evaluate,
)


def _by_id(progress_list):
    return {p.id: p for p in progress_list}


# --- Registry-Integrität ------------------------------------------------------


def test_katalog_ist_konsistent():
    ids = [a.id for a in ACHIEVEMENTS]
    assert len(ids) == len(set(ids)), "IDs müssen eindeutig sein"
    for a in ACHIEVEMENTS:
        assert len(a.thresholds) == 5, f"{a.id}: braucht 5 Stufen"
        assert list(a.thresholds) == sorted(a.thresholds), f"{a.id}: Schwellen aufsteigend"
        assert a.thresholds[0] > 0


# --- _tier_for ----------------------------------------------------------------


def test_tier_for_grenzen():
    thr = (10, 20, 30, 40, 50)
    assert _tier_for(5, thr) is None  # unter Bronze
    assert _tier_for(10, thr) is Tier.BRONZE  # genau Bronze
    assert _tier_for(35, thr) is Tier.GOLD
    assert _tier_for(999, thr) is Tier.DIAMANT  # über Diamant → Diamant


# --- evaluate -----------------------------------------------------------------


def test_evaluate_unter_bronze():
    stats = AchievementStats(rain_km=10)  # Regenreiter Bronze = 25
    rain = _by_id(evaluate(stats))["rain"]
    assert rain.tier is None
    assert rain.next_threshold == 25
    assert rain.progress == 0.4  # 10/25


def test_evaluate_mittlere_stufe():
    stats = AchievementStats(total_distance_km=600)  # Distanz: 500=Silber, 2000=Gold
    dist = _by_id(evaluate(stats))["distance"]
    assert dist.tier == "silber"
    assert dist.next_threshold == 2000
    # Fortschritt Silber→Gold: (600-500)/(2000-500)
    assert dist.progress == round(100 / 1500, 3)


def test_evaluate_diamant_zaehlt_weiter_ohne_aufstieg():
    stats = AchievementStats(snow_km=999)  # Schnee Diamant = 400
    snow = _by_id(evaluate(stats))["snow"]
    assert snow.tier == "diamant"
    assert snow.next_threshold is None
    assert snow.progress == 1.0
    assert snow.value == 999  # zaehlt weiter


def test_evaluate_liefert_alle_abzeichen():
    progress = evaluate(AchievementStats())
    assert len(progress) == len(ACHIEVEMENTS)
    # Leerer Nutzer: nichts erreicht.
    assert all(p.tier is None for p in progress)


def test_tier_order_passt_zu_enum():
    assert TIER_ORDER[0] is Tier.BRONZE
    assert TIER_ORDER[-1] is Tier.DIAMANT
    assert len(TIER_ORDER) == 5


def test_wolkenschieber_zaehlt_bewoelkte_km():
    stats = AchievementStats(cloud_km=120)  # Bronze = 100
    cloud = _by_id(evaluate(stats))["cloud"]
    assert cloud.name == "Wolkenschieber"
    assert cloud.tier == "bronze"
