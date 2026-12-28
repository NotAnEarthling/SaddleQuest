"""Jede Werkstatt-Aufgabe aus dem Katalog hat eine Wartungsanleitung im Frontend.

Die Anleitungen (Text + Piktogramme) liegen in frontend/src/lib/workshopGuides.ts,
Schlüssel `${kind}_${task}`. Kommt im Katalog ein Bauteil oder eine Aufgabe dazu,
schlägt dieser Test fehl, bis die Anleitung nachgezogen ist.
"""

import re
from pathlib import Path

from saddlequest.core.constants import MAINTENANCE_CATALOG

GUIDES = Path(__file__).resolve().parents[1] / "frontend" / "src" / "lib" / "workshopGuides.ts"


def test_jede_katalog_aufgabe_hat_eine_anleitung():
    source = GUIDES.read_text(encoding="utf-8")
    block = source.split("export const WORKSHOP_GUIDES", 1)[1].split("\nexport ", 1)[0]
    guide_keys = set(re.findall(r"^  (\w+): \{$", block, flags=re.MULTILINE))
    catalog_keys = {f"{kind}_{task}" for kind, spec in MAINTENANCE_CATALOG.items() for task in spec["tasks"]}
    assert catalog_keys == guide_keys
