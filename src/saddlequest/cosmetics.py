"""Kosmetik-Katalog — die freischalt-/kaufbaren Teile der Spiegel-Figur.

Reine Ausdrucks-Ökonomie (§11, docs/charakter.md): **nie ein Vorteil**, nur Aussehen.
Bewusst als Code-Katalog (kein DB-Tisch): der Bestand ist klein und versioniert,
neue Teile = ein Eintrag hier + (später) die Grafik des Designers. Das Datenmodell
(Slots, Besitz, Gold) bleibt davon unberührt.

Drei Bezugsquellen (`source`):
- ``free``   — von Anfang an jedem verfügbar (Starter-Look).
- ``earned`` — durch echtes Spielen freigeschaltet (hier: ab Charakter-Level
  ``unlock_level``). Unkäuflich — das ist der Stolz-Teil.
- ``gold``   — im Shop für ``price`` Gold kaufbar (weiche Währung, kein Zufall).

Der Katalog ist rein (keine FastAPI/DB-Abhängigkeit) und damit gut testbar.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

#: Slots, die den Wert „keiner" (item_id=None, ausgeblendet) tragen dürfen.
NULLABLE_SLOTS = frozenset({"helmet", "glasses", "beard"})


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


#: Der Katalog. Jede Basis-Slot hat mindestens ein kostenloses Teil, damit ein
#: vollständiger Starter-Look ohne Freischaltung möglich ist.
CATALOG: tuple[CosmeticItem, ...] = (
    # Basis-Silhouette (immer frei; Default kommt aus user.sex)
    CosmeticItem("male", "figure_base", "Männlich", "common", "free"),
    CosmeticItem("female", "figure_base", "Weiblich", "common", "free"),
    # Haut (frei; Farbe via tint)
    CosmeticItem("skin_default", "skin", "Haut", "common", "free"),
    # Haare
    CosmeticItem("hair_short", "hair", "Kurz", "common", "free"),
    CosmeticItem("hair_long", "hair", "Lang", "common", "free"),
    CosmeticItem("hair_curly", "hair", "Lockig", "rare", "earned", unlock_level=3),
    # Augenbrauen
    CosmeticItem("brows_default", "brows", "Augenbrauen", "common", "free"),
    # Augen (Form frei; Farbe via tint)
    CosmeticItem("eyes_default", "eyes", "Augen", "common", "free"),
    # Gesichtsformen (Platzhalter-Defaults; Varianten kommen mit der Grafik)
    CosmeticItem("nose_default", "nose", "Nase", "common", "free"),
    CosmeticItem("mouth_default", "mouth", "Mund", "common", "free"),
    CosmeticItem("ears_default", "ears", "Ohren", "common", "free"),
    # Bart (darf „keiner" sein)
    CosmeticItem("beard_stubble", "beard", "Drei-Tage-Bart", "common", "free"),
    CosmeticItem("beard_full", "beard", "Vollbart", "rare", "earned", unlock_level=3),
    CosmeticItem("beard_goatee", "beard", "Kinnbart", "rare", "gold", price=120),
    # Helm (darf „keiner" sein)
    CosmeticItem("helmet_road", "helmet", "Rennhelm", "common", "free"),
    CosmeticItem("helmet_aero", "helmet", "Aero-Helm", "common", "free"),
    CosmeticItem("helmet_aero_gold", "helmet", "Aero-Helm Gold", "epic", "gold", price=300),
    CosmeticItem("helmet_pro", "helmet", "Pro-Helm", "epic", "earned", unlock_level=5),
    # Brille (darf „keiner" sein)
    CosmeticItem("glasses_sport", "glasses", "Sportbrille", "common", "free"),
    CosmeticItem("glasses_shield", "glasses", "Shield-Brille", "common", "free"),
    CosmeticItem("glasses_mirror", "glasses", "Verspiegelt", "rare", "gold", price=150),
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
)

#: Schneller Zugriff: (slot, id) -> Item und id -> Item.
_BY_SLOT_ID: dict[tuple[str, str], CosmeticItem] = {(i.slot, i.id): i for i in CATALOG}
_BY_ID: dict[str, CosmeticItem] = {i.id: i for i in CATALOG}


def get_item(slot: str, item_id: str) -> CosmeticItem | None:
    """Das Item für (slot, id), oder None wenn es das im Katalog nicht gibt."""
    return _BY_SLOT_ID.get((slot, item_id))


def get_item_by_id(item_id: str) -> CosmeticItem | None:
    """Das Item für eine id (slot-unabhängig), oder None."""
    return _BY_ID.get(item_id)


def is_owned(item: CosmeticItem, unlocked: Iterable[str], level: int) -> bool:
    """Besitzt der Nutzer dieses Teil?

    - ``free``   → immer.
    - gekauft    → wenn die id in ``unlocked`` steht (mit Gold freigeschaltet).
    - ``earned`` → wenn das Charakter-Level ``unlock_level`` erreicht ist.
    - ``gold``   → nur, wenn schon gekauft (sonst gesperrt, kaufbar im Shop).
    """
    if item.source == "free":
        return True
    if item.id in set(unlocked):
        return True
    if item.source == "earned":
        return level >= item.unlock_level
    return False
