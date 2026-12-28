"""Kosmetik-Katalog — die freischalt-/kaufbaren Teile der Spiegel-Figur.

Reine Ausdrucks-Ökonomie (§11, docs/charakter.md): **nie ein Vorteil**, nur Aussehen.
Bewusst als Code-Katalog (kein DB-Tisch): der Bestand ist klein und versioniert,
neue Teile = ein Eintrag hier + (später) die Grafik des Designers. Das Datenmodell
(Slots, Besitz, Gold) bleibt davon unberührt.

Drei Bezugsquellen (`source`):
- ``free``   — von Anfang an jedem verfügbar (Starter-Look).
- ``earned`` — durch echtes Spielen freigeschaltet: ab Charakter-Level
  ``unlock_level``, ab einer Abzeichen-Stufe (``unlock_badge``/``unlock_tier``)
  oder nach abgeschlossenen Kampagnen (``unlock_campaigns``). Unkäuflich — das
  ist der Stolz-Teil.
- ``gold``   — im Shop für ``price`` Gold kaufbar (weiche Währung, kein Zufall).

Der Katalog ist rein (keine FastAPI/DB-Abhängigkeit) und damit gut testbar.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from .core.achievements import ACHIEVEMENTS, TIER_ORDER

#: Slots, die den Wert „keiner" (item_id=None, ausgeblendet) tragen dürfen.
#: Bei ``lens`` heißt „keiner": das Originalglas des jeweiligen Brillenmodells.
NULLABLE_SLOTS = frozenset({"helmet", "glasses", "lens"})


@dataclass(frozen=True)
class CosmeticItem:
    id: str
    slot: str
    name: str
    #: Nur ein Label fürs Gefühl (common/rare/epic) — nie ein Spielwert.
    rarity: str
    #: "free" | "earned" | "gold".
    source: str
    #: Preis in Gold (nur source="gold").
    price: int = 0
    #: Ab diesem Charakter-Level freigeschaltet (nur source="earned").
    unlock_level: int = 0
    #: Rad-Umbau: feste Palettenfarbe (#rrggbb) des Teils. None = keine eigene Farbe
    #: (z. B. Felgen-Grafik „wie Akzent").
    hex: str | None = None
    #: Rad-Umbau: Varianten-Name im Rad-Modell (SQ_V_<slot>_<variant>, art/3d/bike_gravel.py).
    variant: str | None = None
    #: Rad-Umbau: Oberfläche über die Farbe hinaus — "chrome" | "pearl" | "neon" (leuchtet)
    #: | None (Material wie im Modell). Die App setzt daraus Metall/Rauheit/Leuchten.
    finish: str | None = None
    #: Erspielt über ein Abzeichen (core/achievements.py-id) ab dieser Stufe (Tier-Wert).
    unlock_badge: str | None = None
    unlock_tier: str | None = None
    #: Erspielt nach so vielen abgeschlossenen Kampagnen (CampaignRecord).
    unlock_campaigns: int = 0


#: Der Katalog. Jede Basis-Slot hat mindestens ein kostenloses Teil, damit ein
#: vollständiger Starter-Look ohne Freischaltung möglich ist.
CATALOG: tuple[CosmeticItem, ...] = (
    # Basis-Silhouette (immer frei; Default kommt aus user.sex)
    CosmeticItem("male", "figure_base", "Männlich", "common", "free"),
    CosmeticItem("female", "figure_base", "Weiblich", "common", "free"),
    # Augenbrauen
    CosmeticItem("brows_default", "brows", "Augenbrauen", "common", "free"),
    # Gesichtsformen (Platzhalter-Defaults; Varianten kommen mit der Grafik)
    CosmeticItem("nose_default", "nose", "Nase", "common", "free"),
    CosmeticItem("mouth_default", "mouth", "Mund", "common", "free"),
    CosmeticItem("ears_default", "ears", "Ohren", "common", "free"),
    # Helm (darf „keiner" sein)
    CosmeticItem("helmet_road", "helmet", "Rennhelm", "common", "free"),
    CosmeticItem("helmet_aero", "helmet", "Aero-Helm", "common", "free"),
    CosmeticItem("helmet_aero_gold", "helmet", "Aero-Helm Gold", "epic", "gold", price=300),
    CosmeticItem("helmet_pro", "helmet", "Pro-Helm", "epic", "earned", unlock_level=5),
    # Brille (darf „keiner" sein)
    CosmeticItem("glasses_sport", "glasses", "Sportbrille", "common", "free"),
    CosmeticItem("glasses_shield", "glasses", "Shield-Brille", "common", "free"),
    CosmeticItem("glasses_mirror", "glasses", "Verspiegelt", "rare", "gold", price=150),
    # Brillengläser — Tönung unabhängig vom Gestell (Nils, 05.10.2026); „keiner" =
    # Originalglas des Modells. Drei frei, Verspiegelungen/Neon kaufbar, Gold erspielt.
    CosmeticItem("lens_smoke", "lens", "Rauchgrau", "common", "free"),
    CosmeticItem("lens_bronze", "lens", "Bronze", "common", "free"),
    CosmeticItem("lens_clear", "lens", "Klar", "common", "free"),
    CosmeticItem("lens_mirror_blue", "lens", "Verspiegelt Blau", "rare", "gold", price=120),
    CosmeticItem("lens_mirror_red", "lens", "Verspiegelt Rot", "rare", "gold", price=120),
    CosmeticItem("lens_neon_violet", "lens", "Neon-Violett", "epic", "gold", price=200),
    CosmeticItem("lens_neon_cyan", "lens", "Neon-Cyan", "epic", "gold", price=200),
    CosmeticItem("lens_mirror_gold", "lens", "Verspiegelt Gold", "epic", "earned", unlock_level=8),
    # Oberteil (Typ + Farbe via tint)
    CosmeticItem("top_jersey", "top", "Radtrikot", "common", "free"),
    CosmeticItem("top_shirt", "top", "Sportshirt", "common", "free"),
    CosmeticItem("top_tshirt", "top", "T-Shirt", "common", "free"),
    CosmeticItem("top_champion", "top", "Champion", "epic", "earned", unlock_level=5),
    CosmeticItem("top_neon", "top", "Neon", "rare", "gold", price=250),
    # Unterteil (Typ + Farbe via tint)
    CosmeticItem("bottom_bibs", "bottom", "Radhose", "common", "free"),
    CosmeticItem("bottom_shorts", "bottom", "Kurze Hose", "common", "free"),
    CosmeticItem("bottom_pants", "bottom", "Lange Hose", "common", "free"),
    CosmeticItem("bottom_sport", "bottom", "Sporthose", "common", "free"),
    # Schuhe (Typ + Farbe via tint)
    CosmeticItem("shoes_sneaker", "shoes", "Sneaker", "common", "free"),
    CosmeticItem("shoes_cycling", "shoes", "Klickschuhe", "common", "free"),
    CosmeticItem("shoes_boa", "shoes", "BOA-Schuhe", "rare", "gold", price=150),
    # --- Rad-Umbau (Werkstatt-Reiter „Umbau", Plan 28.12.2026) -------------------
    # Pro RAD gespeichert (Bike.look), nicht pro Nutzer; Besitz gilt für alle Räder.
    # Version 1: nur der Gratis-Grundstock. Alles, was ein echtes Rad haben kann
    # (Reifen, Bremse, Laufradform), bleibt gratis — man soll sein echtes Rad nachbauen
    # können. Besondere Lacke/Effekte (Level/Kampagne/Abzeichen/Gold) folgen in Schritt 2.
    # Die Defaults sind exakt die Farben/Varianten des Modells (materials() in
    # bike_gravel.py, manifest bike.variants.default) — ohne Umbau ändert sich nichts.
    # Rahmenlack (SQ_Paint)
    CosmeticItem("bike_paint_sage", "bike_paint", "Salbei", "common", "free", hex="#5d6b5a"),
    CosmeticItem("bike_paint_night", "bike_paint", "Nachtschwarz", "common", "free", hex="#1b1d22"),
    CosmeticItem("bike_paint_polar", "bike_paint", "Polarweiß", "common", "free", hex="#e4e6ea"),
    CosmeticItem("bike_paint_red", "bike_paint", "Signalrot", "common", "free", hex="#b3262d"),
    CosmeticItem("bike_paint_cobalt", "bike_paint", "Kobaltblau", "common", "free", hex="#2c4fa3"),
    CosmeticItem("bike_paint_sand", "bike_paint", "Sand", "common", "free", hex="#b9a27e"),
    # Akzent: eloxierte Kleinteile (SQ_Accent)
    CosmeticItem("bike_accent_cyan", "bike_accent", "Cyan", "common", "free", hex="#1aa9d6"),
    CosmeticItem("bike_accent_graphite", "bike_accent", "Graphit", "common", "free", hex="#2a2c31"),
    CosmeticItem("bike_accent_silver", "bike_accent", "Silber", "common", "free", hex="#b4b9c0"),
    CosmeticItem("bike_accent_red", "bike_accent", "Rot", "common", "free", hex="#d03a3a"),
    # Lenkerband (SQ_Tape)
    CosmeticItem("bike_tape_black", "bike_tape", "Schwarz", "common", "free", hex="#1b1c1f"),
    CosmeticItem("bike_tape_white", "bike_tape", "Weiß", "common", "free", hex="#e6e6e3"),
    CosmeticItem("bike_tape_cork", "bike_tape", "Kork", "common", "free", hex="#8a6a48"),
    CosmeticItem("bike_tape_blue", "bike_tape", "Blau", "common", "free", hex="#2c4fa3"),
    # Sattel (SQ_Saddle) — Formen kommen mit neuen Blender-Varianten (Schritt 4)
    CosmeticItem("bike_saddle_black", "bike_saddle", "Schwarz", "common", "free", hex="#1a1b1d"),
    CosmeticItem("bike_saddle_brown", "bike_saddle", "Braun", "common", "free", hex="#6b4a2f"),
    CosmeticItem("bike_saddle_white", "bike_saddle", "Weiß", "common", "free", hex="#e4e3de"),
    CosmeticItem("bike_saddle_grey", "bike_saddle", "Grau", "common", "free", hex="#55585e"),
    # Felgen-Grafik (SQ_Decal); „wie Akzent" trägt keine eigene Farbe
    CosmeticItem("bike_decal_subtle", "bike_decal", "Dezent", "common", "free", hex="#4d5259"),
    CosmeticItem("bike_decal_accent", "bike_decal", "Wie Akzent", "common", "free"),
    # Laufräder, Reifen, Reifenflanke, Bremsen (Varianten im Modell)
    CosmeticItem("bike_wheel_deep", "bike_wheel", "Hochprofil", "common", "free", variant="deep"),
    CosmeticItem("bike_wheel_shallow", "bike_wheel", "Flachprofil", "common", "free", variant="shallow"),
    CosmeticItem("bike_wheel_classic", "bike_wheel", "Klassisch gespeicht", "common", "free", variant="classic"),
    CosmeticItem("bike_tire_gravel", "bike_tire", "Gravel", "common", "free", variant="gravel"),
    CosmeticItem("bike_tire_slick", "bike_tire", "Slick", "common", "free", variant="slick"),
    CosmeticItem("bike_tire_knobby", "bike_tire", "Stollen", "common", "free", variant="knobby"),
    CosmeticItem("bike_tirewall_tan", "bike_tirewall", "Helle Flanke", "common", "free", hex="#a8845a"),
    CosmeticItem("bike_tirewall_black", "bike_tirewall", "Schwarze Flanke", "common", "free", hex="#1e1e1f"),
    CosmeticItem("bike_brake_disc", "bike_brake", "Scheibenbremse", "common", "free", variant="disc"),
    CosmeticItem("bike_brake_rim", "bike_brake", "Felgenbremse", "common", "free", variant="rim"),
    # Griffgummis der Brems-Schalt-Griffe (SQ_Hood). Hebelfarbe folgt mit eigenem
    # Material aus Blender (Schritt 4) — die Hebel teilen sich heute SQ_Carbon.
    CosmeticItem("bike_hood_black", "bike_hood", "Schwarz", "common", "free", hex="#1e1f22"),
    CosmeticItem("bike_hood_grey", "bike_hood", "Grau", "common", "free", hex="#55585e"),
    CosmeticItem("bike_hood_white", "bike_hood", "Weiß", "common", "free", hex="#e4e3de"),
    CosmeticItem("bike_hood_brown", "bike_hood", "Braun", "common", "free", hex="#6b4a2f"),
    CosmeticItem("bike_hood_violet", "bike_hood", "Neon-Violett", "rare", "gold", price=120, hex="#b16bff"),
    # Ausgabe: Standard oder die Neon-Edition (eigenes Modell bike/gravel_neon.glb:
    # dunkler Lack, leuchtende Felgen-Bögen) — Belohnung fürs erste Kampagnen-Finale.
    CosmeticItem("bike_edition_standard", "bike_edition", "Standard", "common", "free"),
    CosmeticItem("bike_edition_neon", "bike_edition", "Neon-Edition", "epic", "earned", variant="neon",
                 unlock_campaigns=1),
    # --- Rad-Umbau Schritt 2: erspielt (Level/Abzeichen) und Gold --------------------
    # Preisstufen wie die Garderobe (rare 120–150, epic 200–300; PROJECT.md §11).
    CosmeticItem("bike_paint_pearl", "bike_paint", "Perlmutt", "rare", "earned", hex="#e9e4f0",
                 finish="pearl", unlock_level=5),
    CosmeticItem("bike_paint_chrome", "bike_paint", "Chrom-Effekt", "epic", "earned", hex="#c9ced6",
                 finish="chrome", unlock_badge="distance", unlock_tier="gold"),
    CosmeticItem("bike_paint_storm", "bike_paint", "Sturm", "rare", "earned", hex="#3d4a5c",
                 unlock_badge="rain", unlock_tier="silber"),
    CosmeticItem("bike_paint_earth", "bike_paint", "Erdton", "rare", "earned", hex="#7a5a3a",
                 unlock_badge="gravel", unlock_tier="bronze"),
    CosmeticItem("bike_paint_racing_green", "bike_paint", "Racing-Grün", "rare", "gold", price=120,
                 hex="#1f4d36"),
    CosmeticItem("bike_paint_violet", "bike_paint", "Violett metallic", "rare", "gold", price=150,
                 hex="#5b2d8c"),
    CosmeticItem("bike_paint_copper", "bike_paint", "Kupfer metallic", "rare", "gold", price=150,
                 hex="#9a5b34"),
    CosmeticItem("bike_paint_lime", "bike_paint", "Limette-Neon", "epic", "gold", price=300,
                 hex="#a6ff00", finish="neon"),
    CosmeticItem("bike_accent_gold", "bike_accent", "Gold", "rare", "earned", hex="#d4a72c",
                 unlock_level=3),
    CosmeticItem("bike_accent_pink", "bike_accent", "Pink", "rare", "gold", price=120, hex="#ff3ea5"),
    CosmeticItem("bike_accent_violet", "bike_accent", "Violett", "rare", "gold", price=120, hex="#b16bff"),
    CosmeticItem("bike_accent_lime", "bike_accent", "Limette", "rare", "gold", price=120, hex="#a6ff00"),
    CosmeticItem("bike_tape_neon_cyan", "bike_tape", "Leuchtend Cyan", "epic", "earned", hex="#34d9ff",
                 finish="neon", unlock_level=8),
    CosmeticItem("bike_tape_neon_pink", "bike_tape", "Leuchtend Pink", "epic", "gold", price=200,
                 hex="#ff3ea5", finish="neon"),
    CosmeticItem("bike_decal_glow", "bike_decal", "Leuchtfelgen (wie Akzent)", "epic", "gold", price=250,
                 finish="neon"),
)

#: Fächer des Rad-Umbaus (Reihenfolge = Reiter in der Werkstatt) und ihr Standard-Teil.
#: Gespeichert je Rad als {fach: item_id} (Bike.look); fehlt ein Fach, gilt der Standard.
BIKE_LOOK_DEFAULTS: dict[str, str] = {
    "bike_paint": "bike_paint_sage",
    "bike_accent": "bike_accent_cyan",
    "bike_tape": "bike_tape_black",
    "bike_saddle": "bike_saddle_black",
    "bike_wheel": "bike_wheel_deep",
    "bike_decal": "bike_decal_subtle",
    "bike_tire": "bike_tire_gravel",
    "bike_tirewall": "bike_tirewall_tan",
    "bike_brake": "bike_brake_disc",
    "bike_hood": "bike_hood_black",
    "bike_edition": "bike_edition_standard",
}
BIKE_SLOTS: tuple[str, ...] = tuple(BIKE_LOOK_DEFAULTS)

#: Schneller Zugriff: (slot, id) -> Item und id -> Item.
_BY_SLOT_ID: dict[tuple[str, str], CosmeticItem] = {(i.slot, i.id): i for i in CATALOG}
_BY_ID: dict[str, CosmeticItem] = {i.id: i for i in CATALOG}


def get_item(slot: str, item_id: str) -> CosmeticItem | None:
    """Das Item für (slot, id), oder None wenn es das im Katalog nicht gibt."""
    return _BY_SLOT_ID.get((slot, item_id))


def get_item_by_id(item_id: str) -> CosmeticItem | None:
    """Das Item für eine id (slot-unabhängig), oder None."""
    return _BY_ID.get(item_id)


def _tier_rank(tier: str | None) -> int:
    """Bronze = 1 … Diamant = 5; None/unbekannt = 0 (noch keine Stufe)."""
    for i, t in enumerate(TIER_ORDER, start=1):
        if t.value == tier:
            return i
    return 0


def is_owned(
    item: CosmeticItem,
    unlocked: Iterable[str],
    level: int,
    badges: Mapping[str, str | None] | None = None,
    campaigns: int = 0,
) -> bool:
    """Besitzt der Nutzer dieses Teil?

    - ``free``   → immer.
    - gekauft    → wenn die id in ``unlocked`` steht (mit Gold freigeschaltet).
    - ``earned`` → wenn ALLE seine Bedingungen erfüllt sind: Charakter-Level
      ``unlock_level``, Abzeichen-Stufe (``badges``: id → erreichte Stufe) und
      Zahl abgeschlossener Kampagnen.
    - ``gold``   → nur, wenn schon gekauft (sonst gesperrt, kaufbar im Shop).
    """
    if item.source == "free":
        return True
    if item.id in set(unlocked):
        return True
    if item.source == "earned":
        if level < item.unlock_level or campaigns < item.unlock_campaigns:
            return False
        if item.unlock_badge:
            reached = (badges or {}).get(item.unlock_badge)
            return _tier_rank(reached) >= _tier_rank(item.unlock_tier)
        return True
    return False


_BADGE_NAME = {a.id: a.name for a in ACHIEVEMENTS}
_TIER_LABEL = {"bronze": "Bronze", "silber": "Silber", "gold": "Gold", "platin": "Platin", "diamant": "Diamant"}


def locked_reason(item: CosmeticItem) -> str:
    """Warum ein (nicht besessenes) Teil gesperrt ist: gold | level | badge | campaign."""
    if item.source == "gold":
        return "gold"
    if item.unlock_badge:
        return "badge"
    if item.unlock_campaigns:
        return "campaign"
    return "level"


def unlock_hint(item: CosmeticItem) -> str | None:
    """Kurzer deutscher Hinweis, wie man ein erspielbares Teil bekommt (Shop/Umbau)."""
    if item.source != "earned":
        return None
    if item.unlock_badge:
        name = _BADGE_NAME.get(item.unlock_badge, item.unlock_badge)
        return f"Abzeichen „{name}“ in {_TIER_LABEL.get(item.unlock_tier or '', item.unlock_tier)}"
    if item.unlock_campaigns:
        n = item.unlock_campaigns
        return "Eine Kampagne abschließen" if n == 1 else f"{n} Kampagnen abschließen"
    return f"Ab Level {item.unlock_level}"


def sanitize_bike_look(raw: object) -> dict[str, str]:
    """Gespeicherter Rad-Look → vollständiger, gültiger {fach: item_id}.

    Robust gegen NULL/Müll: Unbekannte Fächer fallen weg, fehlende oder unbekannte
    Teile werden zum Standard (nie eine Ersatz-ID erfinden). Besitz prüft das NICHT —
    das tut nur das Speichern (gespeichert wird ohnehin nur Besessenes)."""
    data = raw if isinstance(raw, dict) else {}
    out: dict[str, str] = {}
    for slot, default in BIKE_LOOK_DEFAULTS.items():
        value = data.get(slot)
        out[slot] = value if isinstance(value, str) and get_item(slot, value) else default
    return out
