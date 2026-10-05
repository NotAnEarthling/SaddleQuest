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
