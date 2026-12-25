"""Tests für den reinen Community-Kern (core/social.py, §20 Freundes-Code)."""

import re

from saddlequest.core.social import (
    DEFAULT_STATS_VISIBILITY,
    FRIEND_CODE_ALPHABET,
    FRIEND_CODE_BODY_LEN,
    STATS_CATEGORIES,
    generate_friend_code,
    normalize_friend_code,
    resolve_stats_visibility,
    sanitize_stats_visibility_update,
)

_CANONICAL = re.compile(r"^SQ-[A-Z2-9]{4}-[A-Z2-9]{4}$")


def test_generierter_code_ist_kanonisch_und_gueltig():
    for _ in range(200):
        code = generate_friend_code()
        assert _CANONICAL.match(code), code
        # Der eigene Ausgabewert muss unverändert wieder durchs Deuten kommen.
        assert normalize_friend_code(code) == code


def test_alphabet_ohne_verwechselbare_zeichen():
    # I, L, O und die Ziffern 0/1 dürfen nicht vorkommen (fehlerfreies Abtippen).
    for verboten in "ILO01":
        assert verboten not in FRIEND_CODE_ALPHABET


def test_normalize_ist_grosszuegig_beim_lesen():
    ziel = generate_friend_code()
    # removeprefix statt replace: Der Zufallsteil kann selbst „SQ-“ enthalten
    # (z. B. SQ-NBSQ-YBPX), replace würde das mit wegschneiden.
    body = ziel.removeprefix("SQ-").replace("-", "")
    # Kleinschreibung, Leerzeichen, fehlendes Präfix, andere Gruppierung — alles
    # muss auf dieselbe kanonische Form abbilden.
    assert normalize_friend_code(ziel.lower()) == ziel
    assert normalize_friend_code(f"  {ziel}  ") == ziel
    assert normalize_friend_code(body) == ziel  # Präfix weggelassen
    assert normalize_friend_code(body.lower()) == ziel
    assert normalize_friend_code(f"{body[:2]} {body[2:]}") == ziel  # eigene Trennung


def test_normalize_lehnt_muell_ab():
    assert normalize_friend_code(None) is None
    assert normalize_friend_code("") is None
    assert normalize_friend_code("zu-kurz") is None
    assert normalize_friend_code("SQ-" + "A" * (FRIEND_CODE_BODY_LEN + 1)) is None
    # Ein verwechselbares/verbotenes Zeichen (O) im Body → kein gültiger Code.
    assert normalize_friend_code("SQ-OOOO-OOOO") is None
    # Falsche Länge, obwohl alle Zeichen erlaubt wären.
    assert normalize_friend_code("ABCDEFG") is None


def test_generierte_codes_streuen():
    # Kein fest verdrahteter Wert: 100 Codes müssen (praktisch sicher) verschieden
    # sein — sonst wäre die Zufallsquelle kaputt.
    codes = {generate_friend_code() for _ in range(100)}
    assert len(codes) == 100


# --- Statistik-Sichtbarkeit (§20 Schritt 2) ----------------------------------


def test_default_sichtbarkeit_spiel_ich_an_watt_aus():
    v = resolve_stats_visibility(None)
    assert set(v) == set(STATS_CATEGORIES)
    assert v["profile"] and v["activity"] and v["exploration"] and v["badges"]
    assert v["capacity"] is False  # sensible Watt-Zahlen bleiben opt-in
    assert v == DEFAULT_STATS_VISIBILITY


def test_resolve_ist_robust_gegen_muell():
    v = resolve_stats_visibility({"capacity": True, "unbekannt": True, "profile": 0})
    assert v["capacity"] is True  # bewusst freigegeben
    assert v["profile"] is False  # 0 → False (normalisiert)
    assert "unbekannt" not in v  # unbekannte Schlüssel raus
    # Nicht gesetzte Kategorien fallen auf den Default zurück.
    assert v["activity"] is True


def test_sanitize_update_nimmt_nur_bekannte_kategorien():
    upd = sanitize_stats_visibility_update({"capacity": True, "hack": True})
    assert upd == {"capacity": True}
    # Teil-Update erlaubt: fehlende Kategorien bleiben einfach weg.
    assert sanitize_stats_visibility_update({}) == {}
    assert sanitize_stats_visibility_update(None) == {}


# --- Regions-Kachel für öffentliche Ausfahrten (§20 Schritt 3) ---------------


def test_region_neighborhood_ist_3x3_um_die_eigene_kachel():
    from saddlequest.core.social import region_neighborhood, region_of

    lat, lon = 52.40, 13.06
    rx, ry = region_of(lat, lon)
    hood = region_neighborhood(lat, lon)
    assert len(hood) == 9
    assert (rx, ry) in hood
    # Genau die 3×3-Umgebung, nichts darüber hinaus.
    assert set(hood) == {(rx + dx, ry + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)}


def test_weit_entfernte_orte_liegen_in_verschiedenen_regionen():
    from saddlequest.core.social import region_of

    # Potsdam vs. München — klar verschiedene grobe Regionen.
    assert region_of(52.40, 13.06) != region_of(48.14, 11.58)
