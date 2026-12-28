"""Kern-Tests der Werkstatt (core/maintenance.py, Konzept 06.12.2026)."""

from datetime import datetime, timedelta

import pytest

from saddlequest.core.constants import WEAR_BRAKES, WEAR_DRIVETRAIN, WEAR_OTHER
from saddlequest.core.maintenance import (
    ComponentFacts,
    EventFacts,
    RideWear,
    WearState,
    apply_weekly_cap,
    catalog_interval,
    default_kinds,
    effective_km,
    gold_for_entry,
    lube_factor,
    needs_quest,
    quest_sort_key,
    task_status,
    wear_factor,
)

T0 = datetime(2026, 6, 1, 8, 0)


def ride(day: int, km: float, *, surface=None, rain_km=None, ebike=False, hours=None) -> RideWear:
    return RideWear(
        start_time=T0 + timedelta(days=day),
        distance_m=km * 1000,
        moving_time_s=(hours * 3600) if hours is not None else km / 25 * 3600,
        surface_shares=surface or {},
        rain_m=rain_km * 1000 if rain_km is not None else None,
        is_ebike=ebike,
    )


def comp(kind="chain", bike_type="gravel", **kw) -> ComponentFacts:
    return ComponentFacts(kind=kind, bike_type=bike_type, installed_at=T0 - timedelta(hours=1), **kw)


NOW = T0 + timedelta(days=60)


# --- Faktoren -------------------------------------------------------------------


def test_asphalt_trocken_ist_faktor_eins():
    assert wear_factor(ride(0, 50, surface={"asphalt": 1.0}, rain_km=0), WEAR_DRIVETRAIN) == 1.0


def test_fehlende_daten_zaehlen_neutral():
    assert wear_factor(ride(0, 50), WEAR_DRIVETRAIN) == 1.0


def test_schotter_regen_und_ebike_multiplizieren():
    r = ride(0, 100, surface={"gravel_rough": 1.0}, rain_km=100, ebike=True)
    assert wear_factor(r, WEAR_DRIVETRAIN) == pytest.approx(1.6 * 2.0 * 1.5)
    assert wear_factor(r, WEAR_OTHER) == pytest.approx(1.0)


def test_teil_unzugeordneter_untergrund_zaehlt_als_asphalt():
    r = ride(0, 100, surface={"gravel_compacted": 0.5, "unmatched": 0.5})
    assert wear_factor(r, WEAR_BRAKES) == pytest.approx(0.5 * 1.2 + 0.5)


def test_effektive_km():
    r = ride(0, 10, surface={"trail": 1.0})
    assert effective_km(r, WEAR_DRIVETRAIN) == pytest.approx(18.0)


# --- Katalog --------------------------------------------------------------------


def test_federgabel_nur_beim_mtb_tubeless_nicht_beim_rennrad():
    assert "fork" in default_kinds("mtb")
    assert "fork" not in default_kinds("gravel")
    assert "tubeless" not in default_kinds("road")
    assert "chain" in default_kinds("road")


# --- Zähler & Zustände ----------------------------------------------------------


def test_kette_pruefen_wird_ab_1000_km_faellig_am_gravelbike():
    rides = [ride(d, 100, surface={"asphalt": 1.0}, rain_km=0) for d in range(10)]
    st = task_status(comp(), "check", rides, [], NOW)
    assert st.km_driven == pytest.approx(1000)
    assert st.share == pytest.approx(1.0)
    assert st.state is WearState.DUE


def test_zustandsschwellen():
    def state_for(km):
        return task_status(comp(), "check", [ride(1, km)], [], NOW).state

    assert state_for(700) is WearState.OK
    assert state_for(850) is WearState.SOON
    assert state_for(1100) is WearState.DUE
    assert state_for(1400) is WearState.OVERDUE


def test_fahrten_vor_einbau_und_nach_ausbau_zaehlen_nicht():
    c = ComponentFacts(
        kind="chain", bike_type="gravel",
        installed_at=T0 + timedelta(days=5), removed_at=T0 + timedelta(days=10),
    )
    rides = [ride(d, 50) for d in range(15)]
    st = task_status(c, "check", rides, [], NOW)
    assert st.km_driven == pytest.approx(5 * 50)


def test_eintrag_setzt_nur_die_eigene_aufgabe_zurueck():
    rides = [ride(d, 100) for d in range(10)]
    events = [EventFacts(task="lube", result="ok", done_at=T0 + timedelta(days=5))]
    lube = task_status(comp(), "lube", rides, events, NOW)
    check = task_status(comp(), "check", rides, events, NOW)
    assert lube.km_driven == pytest.approx(500)  # Tage 5–9 (Fahrt ab Eintragszeit zählt)
    assert check.km_driven == pytest.approx(1000)


def test_bald_tauschen_halbiert_das_naechste_intervall():
    events = [EventFacts(task="check", result="worn_soon", done_at=T0)]
    st = task_status(comp(), "check", [ride(1, 500)], events, NOW)
    assert st.interval == {"km": 500}
    assert st.state is WearState.DUE
    assert st.catalog_share == pytest.approx(0.5)


def test_overrides_ersetzen_das_katalog_intervall():
    c = comp(interval_overrides={"check": {"km": 2000}})
    st = task_status(c, "check", [ride(1, 1000)], [], NOW)
    assert st.interval == {"km": 2000.0}
    assert st.share == pytest.approx(0.5)
    assert st.catalog_share == pytest.approx(1.0)


def test_start_offset_zaehlt_nur_im_ersten_intervall():
    c = comp(start_offset_km=900)
    first = task_status(c, "check", [ride(1, 100)], [], NOW)
    assert first.km_driven == pytest.approx(1000)
    events = [EventFacts(task="check", result="ok", done_at=T0 + timedelta(days=2))]
    second = task_status(c, "check", [ride(1, 100), ride(3, 100)], events, NOW)
    assert second.km_driven == pytest.approx(100)


def test_zeit_intervall_bremsfluessigkeit():
    c = comp(kind="brake_fluid")
    st = task_status(c, "service", [], [], T0 + timedelta(days=370))
    assert st.state is WearState.DUE


def test_km_oder_monate_was_zuerst_kommt():
    c = comp(kind="cables")
    st = task_status(c, "check", [ride(1, 100)], [], T0 + timedelta(days=400))
    assert st.state is WearState.DUE  # 12 Monate um, obwohl erst 100 km


def test_federgabel_zaehlt_betriebsstunden():
    c = comp(kind="fork", bike_type="mtb")
    rides = [ride(d, 20, hours=5) for d in range(10)]
    st = task_status(c, "service", rides, [], NOW)
    assert st.hours == pytest.approx(50)
    assert st.state is WearState.DUE


def test_effektive_km_bei_kette_aber_nicht_bei_zuegen():
    rides = [ride(1, 500, surface={"gravel_rough": 1.0})]
    soon = T0 + timedelta(days=2)
    chain = task_status(comp(), "check", rides, [], soon)
    cables = task_status(comp(kind="cables"), "check", rides, [], soon)
    assert chain.km_effective == pytest.approx(800)
    assert chain.share == pytest.approx(0.8)
    assert cables.share == pytest.approx(0.1)  # 500 von 5.000 km, nicht effektiv
    assert chain.km_gravel == pytest.approx(500)


# --- Kettenpflege & Regen -------------------------------------------------------


def test_kettenpflege_ohne_regen_ist_keine_quest():
    st = task_status(comp(), "lube", [ride(1, 400)], [], NOW)
    assert st.state is WearState.OVERDUE
    assert not needs_quest(st)


def test_regenfahrt_macht_kettenpflege_sofort_faellig():
    st = task_status(comp(), "lube", [ride(1, 30, rain_km=12)], [], NOW)
    assert st.rain_triggered
    assert st.state is WearState.DUE
    assert needs_quest(st)


def test_wenig_regen_loest_nichts_aus():
    st = task_status(comp(), "lube", [ride(1, 30, rain_km=5)], [], NOW)
    assert not st.rain_triggered


# --- Gold -----------------------------------------------------------------------


def test_gold_nur_wenn_faellig():
    early = task_status(comp(), "check", [ride(1, 500)], [], NOW)
    assert gold_for_entry(early, "ok").gold == 0
    due = task_status(comp(), "check", [ride(1, 850)], [], NOW)
    decision = gold_for_entry(due, "ok")
    assert decision.was_due and decision.gold == 3


def test_kleines_intervall_bringt_kein_gold():
    c = comp(interval_overrides={"check": {"km": 10}})
    st = task_status(c, "check", [ride(1, 20)], [], NOW)
    assert st.state is WearState.OVERDUE
    assert gold_for_entry(st, "ok").gold == 0


def test_offset_zahlt_im_ersten_intervall_nicht():
    c = comp(start_offset_km=1000)
    st = task_status(c, "check", [], [], NOW)
    assert st.state is WearState.DUE
    assert gold_for_entry(st, "ok", start_offset_km=1000).gold == 0


def test_tausch_zahlt_mindestens_service_gold():
    st = task_status(comp(), "check", [ride(1, 1000)], [], NOW)
    assert gold_for_entry(st, "replaced").gold == 6


def test_kettenpflege_nach_regen_zahlt_ein_gold():
    st = task_status(comp(), "lube", [ride(1, 30, rain_km=12)], [], NOW)
    assert gold_for_entry(st, "ok").gold == 1


def test_jahresinspektion_zahlt_zehn():
    st = task_status(comp(kind="bike"), "inspect", [], [], T0 + timedelta(days=366))
    assert gold_for_entry(st, "ok").gold == 10


def test_wochen_deckel():
    assert apply_weekly_cap(10, 15, 20) == 5
    assert apply_weekly_cap(3, 20, 20) == 0
    assert apply_weekly_cap(3, 0, 20) == 3


def test_sicherheit_kommt_zuerst():
    chain = task_status(comp(), "check", [ride(1, 1500)], [], NOW)
    pads = task_status(comp(kind="brake_pads"), "check", [ride(1, 1000)], [], NOW)
    keys = sorted([("chain", quest_sort_key("chain", chain)), ("pads", quest_sort_key("brake_pads", pads))],
                  key=lambda kv: kv[1])
    assert keys[0][0] == "pads"


# --- Vorn/hinten und Handy-Erinnerungen (Werkstatt-Ausbau 27.12.2026) ------------


def test_reifen_und_belaege_haben_vorn_und_hinten():
    from saddlequest.core.maintenance import positions

    assert positions("tires") == ("front", "rear")
    assert positions("brake_pads") == ("front", "rear")
    assert positions("chain") == ()


def test_vorderreifen_haelt_laenger_vordere_belaege_kuerzer():
    rides = [ride(i, 100) for i in range(10)]  # 1.000 km Asphalt
    front_tire = task_status(comp("tires", position="front"), "check", rides, [], NOW)
    rear_tire = task_status(comp("tires", position="rear"), "check", rides, [], NOW)
    assert rear_tire.interval == {"km": 1000}
    assert front_tire.interval == {"km": pytest.approx(1600)}
    assert rear_tire.state is WearState.DUE
    assert front_tire.state is WearState.OK

    front_pads = task_status(comp("brake_pads", position="front"), "check", rides, [], NOW)
    rear_pads = task_status(comp("brake_pads", position="rear"), "check", rides, [], NOW)
    assert front_pads.state is WearState.DUE
    assert rear_pads.interval == {"km": pytest.approx(1500)}


def test_positionsfaktor_laesst_monate_unberuehrt():
    from saddlequest.core.maintenance import catalog_interval

    assert catalog_interval("cables", "check", "road", "front") == {"km": 5000, "months": 12}


def test_erinnerungs_schluessel_wechselt_nur_bei_neuer_stufe():
    from saddlequest.core.maintenance import reminder_key

    c = comp("brake_pads", position="front")
    ok = task_status(c, "check", [ride(0, 100)], [], NOW)
    assert reminder_key(1, "check", ok, last_event_id=None) is None

    due = task_status(c, "check", [ride(i, 100) for i in range(11)], [], NOW)
    assert due.state is WearState.DUE
    k_due = reminder_key(1, "check", due, last_event_id=None)
    assert k_due == "1:check:0:due"

    over = task_status(c, "check", [ride(i, 100) for i in range(14)], [], NOW)
    assert over.state is WearState.OVERDUE
    assert reminder_key(1, "check", over, last_event_id=None) == "1:check:0:overdue"
    # Nach einem Eintrag (neue Event-ID) und nach „Später erinnern" ein neuer Schlüssel.
    assert reminder_key(1, "check", due, last_event_id=7) != k_due
    assert reminder_key(1, "check", due, last_event_id=None, snoozed_until="2026-08-01") != k_due


def test_kettenpflege_ohne_regen_erinnert_nicht():
    from saddlequest.core.maintenance import reminder_key

    st = task_status(comp("chain"), "lube", [ride(i, 100) for i in range(3)], [], NOW)
    assert st.state in (WearState.DUE, WearState.OVERDUE)
    assert reminder_key(1, "lube", st, last_event_id=None) is None


# --- Kettenschmierung (Wachs oder Öl, 28.12.2026) ---------------------------------


def test_ohne_angabe_und_oel_bleibt_katalog():
    base = catalog_interval("chain", "check", "road")
    assert catalog_interval("chain", "check", "road", chain_lube=None) == base
    assert catalog_interval("chain", "check", "road", chain_lube="oil") == base
    assert catalog_interval("chain", "check", "road", chain_lube="quatsch") == base


def test_heisswachs_verlaengert_antrieb_aber_nicht_bremsen():
    assert catalog_interval("chain", "check", "road", chain_lube="hot_wax") == {"km": 3000}
    assert catalog_interval("chain", "lube", "road", chain_lube="hot_wax") == {"km": 450}
    assert catalog_interval("cassette", "check", "road", chain_lube="hot_wax") == {"km": 12000}
    assert catalog_interval("chainrings", "check", "mtb", chain_lube="hot_wax") == {"km": 12000}
    assert lube_factor("brake_pads", "check", "hot_wax") == 1.0
    assert lube_factor("tires", "check", "hot_wax") == 1.0


def test_tropfwachs_liegt_zwischen_oel_und_heisswachs():
    oil = catalog_interval("chain", "check", "gravel")["km"]
    drip = catalog_interval("chain", "check", "gravel", chain_lube="drip_wax")["km"]
    hot = catalog_interval("chain", "check", "gravel", chain_lube="hot_wax")["km"]
    assert oil < drip < hot
    # Nachschmieren: Tropfwachs so oft wie Öl.
    assert catalog_interval("chain", "lube", "gravel", chain_lube="drip_wax") == {"km": 200}


def test_gewachste_kette_zaehlt_langsamer_bis_faellig():
    rides = [ride(i, 100) for i in range(12)]  # 1.200 km Gravel, trocken
    oil = task_status(comp("chain"), "check", rides, [], NOW)
    wax = task_status(comp("chain", chain_lube="hot_wax"), "check", rides, [], NOW)
    assert oil.state in (WearState.DUE, WearState.OVERDUE)
    assert wax.state == WearState.OK
    assert wax.catalog_share == pytest.approx(oil.catalog_share / 2)


def test_wachs_wird_schon_bei_kuerzerem_regen_faellig():
    rides = [ride(0, 30, rain_km=6)]
    oil = task_status(comp("chain"), "lube", rides, [], NOW)
    wax = task_status(comp("chain", chain_lube="drip_wax"), "lube", rides, [], NOW)
    assert not oil.rain_triggered
    assert wax.rain_triggered and needs_quest(wax)
