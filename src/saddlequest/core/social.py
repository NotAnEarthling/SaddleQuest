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

from .areas import tile_of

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


# --- Statistik-Sichtbarkeit unter Freunden (§20 Schritt 2) -------------------
# Was ein Fahrer seinen bestätigten Freunden zeigt, steuert er selbst — pro
# Kategorie an/aus. Sichtbar wird immer nur, was der ANDERE freigegeben hat.
# Die reine Politik (welche Kategorien, welcher Default, wie deuten) lebt hier;
# die Zahlen selbst rechnet die Service-Schicht aus den Fahrten.

#: Die teilbaren Statistik-Kategorien (feste, geschlossene Menge).
STATS_CATEGORIES: tuple[str, ...] = ("profile", "activity", "exploration", "badges", "capacity")

#: Standard-Sichtbarkeit für neue/nicht gesetzte Nutzer: das „Spiel-Ich" (Profil,
#: Aktivität, Erkundung, Abzeichen) ist unter bestätigten Freunden sichtbar, die
#: sensiblen Form/Kapazitäts-Werte (FTP, W/kg) bleiben AUS, bis man sie bewusst
#: freigibt. So fühlt sich die Freundesliste sofort lebendig an, ohne die harten
#: Watt-Zahlen ungefragt zu teilen (§3, Nutzer entscheidet).
DEFAULT_STATS_VISIBILITY: dict[str, bool] = {
    "profile": True,
    "activity": True,
    "exploration": True,
    "badges": True,
    "capacity": False,
}


def resolve_stats_visibility(stored: dict | None) -> dict[str, bool]:
    """Gespeicherte (Teil-)Einstellung → vollständige Sichtbarkeit je Kategorie.

    Robust gegen Alt-/Müll-Daten: fehlende Kategorien fallen auf den Default
    zurück, unbekannte Schlüssel werden ignoriert, Werte werden zu ``bool``
    normalisiert. Ergebnis trägt IMMER genau die bekannten Kategorien."""
    stored = stored or {}
    return {
        cat: bool(stored[cat]) if cat in stored else DEFAULT_STATS_VISIBILITY[cat]
        for cat in STATS_CATEGORIES
    }


def sanitize_stats_visibility_update(updates: dict | None) -> dict[str, bool]:
    """Eingehende Änderung säubern: nur bekannte Kategorien, Werte als ``bool``.

    Unbekannte Schlüssel werden verworfen (der gespeicherte Blob wuchert nicht),
    fehlende bleiben unberührt (Teil-Update ist erlaubt)."""
    updates = updates or {}
    return {cat: bool(updates[cat]) for cat in STATS_CATEGORIES if cat in updates}


# --- Regions-Kachel für öffentliche Ausfahrten (§20 Schritt 3) ---------------
# Öffentliche Ausfahrten sind über die REGION auffindbar, in der man sich gerade
# befindet — bewusst GROB (stadt-große Zelle), nicht über die exakte Position
# (§3, Privacy): so heißt es „Ausfahrt in deiner Nähe", nicht „an dieser
# Adresse". Die Region ist eine Slippy-Map-Kachel bei grober Zoomstufe; die
# eigene Position wird nie an andere gesendet — die App fragt „welche Ausfahrten
# in Region X", die Antwort sind Ausfahrten, keine Personen.

#: Grobe Zoomstufe der Regions-Kachel. z11 ≈ 15–20 km je Kachel (breitenabhängig)
#: — eine Stadt samt Umland, nicht ein exakter Ort (AREA_TILE_ZOOM=14 wäre viel
#: zu fein und verriete den Treffpunkt fast metergenau).
REGION_ZOOM = 11


def region_of(lat_deg: float, lon_deg: float) -> tuple[int, int]:
    """Die grobe Regions-Kachel (x, y) einer Position (§20 Schritt 3)."""
    return tile_of(lat_deg, lon_deg, REGION_ZOOM)


def region_neighborhood(lat_deg: float, lon_deg: float) -> list[tuple[int, int]]:
    """Die eigene Regions-Kachel PLUS die acht angrenzenden (3×3-Umgebung).

    Fängt den Randfall, dass Sucher und Treffpunkt knapp beiderseits einer
    Kachelgrenze liegen: ohne die Nachbarn würde eine Ausfahrt „gleich um die
    Ecke" nicht gefunden. Bleibt trotzdem regional (grobe Kacheln)."""
    rx, ry = region_of(lat_deg, lon_deg)
    return [(rx + dx, ry + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)]
