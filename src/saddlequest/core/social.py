"""Reiner Kern der Community-Schicht (§20 Social-Layer): der Freundes-Code.

Bewusst datensparsam (§3, Privacy): Es gibt KEIN durchsuchbares Nutzer-
Verzeichnis. Wer sich befreunden will, teilt seinen eigenen **Freundes-Code**
(per Text, Screenshot oder QR-Code) — nur wer ihn hat, kann eine Anfrage
stellen. Der Code ist rotierbar/widerrufbar (wie ein Einladungslink): wird er
zu breit gestreut, erzeugt man einen neuen, und der alte greift nicht mehr.

Dieses Modul kennt weder Datenbank noch HTTP — es erzeugt und deutet nur die
Code-Zeichenkette (der Moat, wie der Rest von core/). Die Zuordnung Code↔Nutzer
und der Freundschafts-Graph liegen in der Service-/DB-Schicht.
"""

from __future__ import annotations

import secrets

#: Zeichenvorrat des Codes — bewusst OHNE verwechselbare Zeichen (I, L, O sowie
#: die Ziffern 0 und 1), damit man den Code fehlerfrei vorlesen/abtippen kann.
#: Dieselbe Idee wie beim Admin-Einweg-Passwort (api/security), hier nur
#: Großbuchstaben, weil der Code case-insensitiv gedeutet wird.
FRIEND_CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"

#: Länge des Zufallsteils (ohne das feste „SQ"-Präfix). 8 Zeichen aus einem
#: 31er-Alphabet ≈ 8·10¹¹ Möglichkeiten — reichlich, um Erraten aussichtslos zu
#: machen, ohne den Code unhandlich zu machen.
FRIEND_CODE_BODY_LEN = 8

#: Sichtbares Präfix — macht den Code als Saddlequest-Code erkennbar und ist beim
#: Deuten ein optionaler, wegkürzbarer Vorspann (siehe normalize_friend_code).
FRIEND_CODE_PREFIX = "SQ"


def generate_friend_code() -> str:
    """Erzeugt einen neuen, zufälligen Freundes-Code in kanonischer Form.

    Format ``SQ-XXXX-XXXX`` (Gruppen zu vier, mit Bindestrichen fürs Auge). Der
    Zufall kommt aus ``secrets`` (kryptografisch), nicht aus ``random``.
    """
    body = "".join(secrets.choice(FRIEND_CODE_ALPHABET) for _ in range(FRIEND_CODE_BODY_LEN))
    return _format_body(body)


def normalize_friend_code(raw: str | None) -> str | None:
    """Deutet eine Nutzereingabe als Freundes-Code — oder ``None``, wenn's keiner ist.

    Großzügig beim Lesen, streng beim Ergebnis: Groß-/Kleinschreibung,
    Leerzeichen und Bindestriche sind egal, das ``SQ``-Präfix darf fehlen. Was
    übrig bleibt, muss genau ``FRIEND_CODE_BODY_LEN`` Zeichen aus dem Alphabet
    sein. Zurück kommt immer die KANONISCHE Form (``SQ-XXXX-XXXX``), damit
    Speicherung und Vergleich eindeutig sind (§3: eine Quelle der Wahrheit).
    """
    if not raw:
        return None
    s = "".join(ch for ch in raw.upper() if not ch.isspace() and ch != "-")
    # Das feste Präfix wegkürzen, falls mitgetippt — der Zufallsteil kann es
    # selbst nie erzeugen (S und Q stehen zwar im Alphabet, aber ein voller
    # Body hat FRIEND_CODE_BODY_LEN Zeichen; nur bei Präfix + Body ist er länger).
    if s.startswith(FRIEND_CODE_PREFIX) and len(s) == len(FRIEND_CODE_PREFIX) + FRIEND_CODE_BODY_LEN:
        s = s[len(FRIEND_CODE_PREFIX):]
    if len(s) != FRIEND_CODE_BODY_LEN:
        return None
    if any(ch not in FRIEND_CODE_ALPHABET for ch in s):
        return None
    return _format_body(s)


def _format_body(body: str) -> str:
    """Zufallsteil → kanonische Anzeigeform ``SQ-XXXX-XXXX`` (Vierergruppen)."""
    groups = [body[i : i + 4] for i in range(0, len(body), 4)]
    return "-".join([FRIEND_CODE_PREFIX, *groups])
