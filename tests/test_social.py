"""Tests für den reinen Community-Kern (core/social.py, §20 Freundes-Code)."""

import re

from saddlequest.core.social import (
    FRIEND_CODE_ALPHABET,
    FRIEND_CODE_BODY_LEN,
    generate_friend_code,
    normalize_friend_code,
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
    body = ziel.replace("SQ-", "").replace("-", "")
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
