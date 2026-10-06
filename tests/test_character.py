"""Tests für den Character Creator 2D v1.0 (character.py) — der eingefrorene
Identitäts-Editor. Reiner Kern, darum ohne DB/API (Moat, CLAUDE.md).

Deckt genau die vom Spec geforderten Garantien ab: eindeutige/vollständige
frozen-IDs, gültiger Default, Randomize immer gültig, verlustfreier Roundtrip,
Ablehnung ungültiger IDs, Ein-Parameter-Isolation, abgeleitete Farben = Haarfarbe.
"""

import random

import pytest

from saddlequest import character as ch

#: Die eingefrorenen ID-Mengen — GENAU so erwartet (kein Umbenennen, keine Varianten).
EXPECTED: dict[str, list[str]] = {
    "base_face": [f"BF{i:02d}" for i in range(1, 9)],
    "skin_tone": [f"ST{i:02d}" for i in range(1, 11)],
    "hairstyle": [f"HS{i:02d}" for i in range(1, 17)],
    "hair_color": [f"HC{i:02d}" for i in range(1, 11)],
    "facial_hair": [f"FH{i:02d}" for i in range(1, 11)],
    # Seit 06.10.2026 eigene Regler (Nils): 00 = „wie Haarfarbe“, 01–10 = Haar-Palette
    "facial_hair_color": [f"FC{i:02d}" for i in range(0, 11)],
    "eyebrow_color": [f"BR{i:02d}" for i in range(0, 11)],
    "eye_shape": [f"ES{i:02d}" for i in range(1, 7)],
    "eye_color": [f"EC{i:02d}" for i in range(1, 9)],
    "eyebrow_shape": [f"EB{i:02d}" for i in range(1, 7)],
    "eyebrow_thickness": [f"ET{i:02d}" for i in range(1, 4)],
    "nose_shape": [f"NS{i:02d}" for i in range(1, 7)],
    "nose_size": [f"NZ{i:02d}" for i in range(1, 4)],
    "mouth_shape": [f"MS{i:02d}" for i in range(1, 6)],
    "mouth_width": [f"MW{i:02d}" for i in range(1, 4)],
    "lip_height": [f"LH{i:02d}" for i in range(1, 4)],
    "lip_projection": [f"LP{i:02d}" for i in range(1, 4)],
    "lip_ratio": [f"LR{i:02d}" for i in range(1, 4)],
    "chin_shape": [f"CS{i:02d}" for i in range(1, 5)],
}

#: Der im Spec festgelegte Default (technische neutrale Referenz).
SPEC_DEFAULT = {
    "base_face": "BF01", "skin_tone": "ST05", "eye_shape": "ES01", "eye_color": "EC02",
    "eyebrow_shape": "EB01", "eyebrow_thickness": "ET02", "nose_shape": "NS01",
    "nose_size": "NZ02", "mouth_shape": "MS01", "mouth_width": "MW02", "lip_height": "LH02",
    "lip_projection": "LP02", "lip_ratio": "LR02", "chin_shape": "CS01", "hairstyle": "HS08",
    "hair_color": "HC03", "facial_hair": "FH01",
    "facial_hair_color": "FC00", "eyebrow_color": "BR00",
}


def test_jede_id_ist_global_eindeutig():
    seen: list[str] = [o.id for p in ch.REGISTRY for o in p.options]
    assert len(seen) == len(set(seen)), "Doppelte Option-IDs in der Registry"


def test_alle_erwarteten_frozen_ids_existieren():
    # Genau die erwarteten Parameter — nicht mehr, nicht weniger.
    assert set(ch.PARAM_KEYS) == set(EXPECTED)
    for key, ids in EXPECTED.items():
        assert [o.id for o in ch._BY_KEY[key].options] == ids, key


def test_default_ist_gueltig_und_entspricht_dem_spec():
    cfg = ch.default_config()
    assert ch.is_valid(cfg)
    assert ch.serialize(cfg) == SPEC_DEFAULT


def test_jeder_parameter_default_ist_eine_echte_option():
    for p in ch.REGISTRY:
        assert p.default in ch.valid_ids(p.key), p.key


def test_randomize_ist_immer_gueltig():
    rng = random.Random(42)
    for _ in range(500):
        assert ch.is_valid(ch.randomize(rng))


def test_serialisierung_roundtrip_erhaelt_exakt():
    rng = random.Random(7)
    for _ in range(50):
        cfg = ch.randomize(rng)
        assert ch.deserialize(ch.serialize(cfg)) == cfg


def test_ungueltige_ids_werden_abgelehnt():
    # validate meldet den Fehler …
    bad = ch.CharacterConfig(hairstyle="HS99")
    assert not ch.is_valid(bad)
    assert any("hairstyle" in e for e in ch.validate(bad))
    # … set_option lässt ihn gar nicht erst rein …
    with pytest.raises(ValueError):
        ch.set_option(ch.default_config(), "hairstyle", "HS99")
    with pytest.raises(ValueError):
        ch.set_option(ch.default_config(), "gibtsnicht", "X")
    # … und strict-deserialize wirft bei ungültiger ID wie bei unbekanntem Key.
    with pytest.raises(ValueError):
        ch.deserialize({"hair_color": "HC99"})
    with pytest.raises(ValueError):
        ch.deserialize({"fluegel": "F1"})


def test_set_option_aendert_nur_einen_parameter():
    base = ch.default_config()
    changed = ch.set_option(base, "hair_color", "HC09")
    assert changed.hair_color == "HC09"
    # Alle ANDEREN Felder unverändert.
    for key in ch.PARAM_KEYS:
        if key != "hair_color":
            assert getattr(changed, key) == getattr(base, key), key
    # Und die Ausgangs-Config bleibt unangetastet (Immutabilität).
    assert base.hair_color == "HC03"


def test_brauenfarbe_folgt_haarfarbe_solange_wie_haare():
    cfg = ch.set_option(ch.default_config(), "hair_color", "HC07")
    assert ch.derive_eyebrow_color(cfg) == "HC07"


def test_bartfarbe_folgt_haarfarbe_solange_wie_haare():
    cfg = ch.set_option(ch.default_config(), "hair_color", "HC01")
    assert ch.derive_facial_hair_color(cfg) == "HC01"


def test_bart_und_brauen_eigene_farbe_unabhaengig_von_haaren():
    # Entscheidung Nils 06.10.2026: eigene Regler statt fest an die Haarfarbe gekoppelt
    cfg = ch.set_option(ch.default_config(), "hair_color", "HC06")
    cfg = ch.set_option(cfg, "facial_hair_color", "FC07")
    cfg = ch.set_option(cfg, "eyebrow_color", "BR02")
    assert ch.derive_facial_hair_color(cfg) == "HC07"
    assert ch.derive_eyebrow_color(cfg) == "HC02"
    # gleiche Palette wie die Haare (01–10 ↔ HC01–HC10)
    hc = {o.id[2:]: o.hex for o in ch._BY_KEY["hair_color"].options}
    for key in ("facial_hair_color", "eyebrow_color"):
        for o in ch._BY_KEY[key].options[1:]:
            assert o.hex == hc[o.id[2:]], o.id


def test_alter_stand_ohne_bart_und_brauenfarbe_bleibt_wie_haare():
    cfg = ch.sanitize({"hair_color": "HC06", "facial_hair": "FH05"})
    assert cfg.facial_hair_color == "FC00" and cfg.eyebrow_color == "BR00"
    assert ch.derive_facial_hair_color(cfg) == "HC06"


def test_sanitize_faellt_sicher_auf_default_zurueck():
    assert ch.sanitize(None) == ch.default_config()
    assert ch.sanitize({}) == ch.default_config()
    # Teilweise gültig: Gültiges bleibt, Müll/Fehlendes → Default (nie erfunden).
    cfg = ch.sanitize({"hair_color": "HC09", "hairstyle": "HSxx", "unbekannt": "y"})
    assert cfg.hair_color == "HC09"
    assert cfg.hairstyle == "HS08"  # Default, nicht der Müllwert
    assert ch.is_valid(cfg)


def test_farb_parameter_tragen_hex_andere_nicht():
    for p in ch.REGISTRY:
        for o in p.options:
            if p.is_color and o.id not in ch.FOLLOW_HAIR:
                assert o.hex and o.hex.startswith("#") and len(o.hex) == 7, o.id
            else:
                assert o.hex is None, o.id  # auch „wie Haarfarbe“ hat keine eigene Farbe


def test_registry_payload_deckt_alle_kategorien_und_parameter():
    payload = ch.registry_payload()
    assert [c["category"] for c in payload] == list(ch.CATEGORIES)
    keys = [param["key"] for c in payload for param in c["params"]]
    assert set(keys) == set(ch.PARAM_KEYS)
