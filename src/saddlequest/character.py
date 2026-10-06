"""SaddleQuest Character Creator 2D v1.0 — der eingefrorene Identitäts-Editor.

Dies ist die **kostenlose Identitäts-Schicht** der Figur (Gesicht, Haut, Haare,
Augen, Nase, Mund, Kinn, Bart) — getrennt von der **Gold-Garderobe** (Trikot,
Helm, Brille; siehe ``cosmetics.py``). Identität ist immer gratis (§11: Ausdruck,
nie Vorteil); der Shop verkauft nur Kleidung.

Der Parameter-Satz ist **festgezurrt** („frozen", vom Product-Owner/Designer):
IDs werden **nicht** umbenannt, es kommen **keine** Varianten oder Zusatz-Systeme
dazu. Farben sind **feste Paletten** (diskrete IDs mit Hex), kein freier Wähler.
``eyebrow_color`` und ``facial_hair_color`` sind seit 06.10.2026 **eigene Regler**
(Entscheidung Nils; vorher fest an die Haarfarbe gekoppelt): dieselbe Palette wie die
Haare (01–10 ↔ HC01–HC10) plus ``00`` = „wie Haarfarbe“ (Default — alte Stände ohne
diese Felder sehen darum unverändert aus).

Architektur (wie ``cosmetics.py``): rein funktional, **keine** FastAPI-/DB-
Abhängigkeit — der bestgetestete Teil (Moat, CLAUDE.md). Es gibt EINE autoritative
Registry (``REGISTRY``); UI-Optionen werden daraus erzeugt, nie doppelt gepflegt.
Dieselbe ``CharacterConfig`` ist später unverändert Eingabe für den 3D-Avatar —
darum trägt sie nur stabile IDs, nie Anzeigenamen oder Render-Details.
"""

from __future__ import annotations

import random
from collections.abc import Mapping
from dataclasses import dataclass, fields, replace


@dataclass(frozen=True)
class Option:
    """Eine wählbare Option eines Parameters (ein frozen-ID-Wert)."""

    id: str
    #: Anzeigename (deutsch; i18n folgt mit dem Design-Feinschliff wie in cosmetics.py).
    label: str
    #: Sortier-Reihenfolge innerhalb des Parameters (1-basiert).
    order: int
    #: Nur bei Farb-Parametern gesetzt: die feste Palette-Farbe als #rrggbb.
    hex: str | None = None


@dataclass(frozen=True)
class Parameter:
    """Ein vom Spieler wählbarer Parameter (genau ein ``CharacterConfig``-Feld)."""

    #: Feldname in ``CharacterConfig`` (Source of Truth der Verknüpfung).
    key: str
    #: UI-Kategorie (Character / Hair / Eyes / Nose / Mouth / Chin).
    category: str
    label: str
    order: int
    options: tuple[Option, ...]
    #: Default-/Referenz-Option (die technische neutrale Grundeinstellung).
    default: str
    #: Farb-Parameter? Dann tragen die Optionen ``hex`` und die UI zeigt Swatches.
    is_color: bool = False


def _opts(*rows: tuple[str, str] | tuple[str, str, str]) -> tuple[Option, ...]:
    """Baut Optionen aus (id, label) oder (id, label, hex), Reihenfolge = Position."""
    out: list[Option] = []
    for i, row in enumerate(rows, start=1):
        if len(row) == 3:
            out.append(Option(row[0], row[1], i, row[2]))
        else:
            out.append(Option(row[0], row[1], i))
    return tuple(out)


# Haar-Palette (Designer, frozen) — auch Grundlage der Bart- und Brauenfarbe.
_HAIR_PALETTE: tuple[tuple[str, str], ...] = (
    ("Soft Black", "#1a1a1a"), ("Dark Brown", "#3a2a1e"), ("Medium Brown", "#5c4433"),
    ("Light Brown", "#8a6a49"), ("Dark Blonde", "#b28b57"), ("Light Blonde", "#e0c07a"),
    ("Auburn", "#8a3b24"), ("Copper", "#b5652d"), ("Grey", "#9a9a9a"), ("White / Silver", "#e8e8e8"),
)


def _hair_palette(prefix: str, follow: bool = False) -> tuple[Option, ...]:
    """Haar-Palette unter eigenem ID-Präfix (IDs sind global eindeutig); mit ``follow``
    vorneweg ``<prefix>00`` = „wie Haarfarbe“ (ohne eigenes Hex)."""
    rows: list[tuple[str, str] | tuple[str, str, str]] = [(f"{prefix}00", "Wie Haarfarbe")] if follow else []
    rows += [(f"{prefix}{i:02d}", name, hex_) for i, (name, hex_) in enumerate(_HAIR_PALETTE, start=1)]
    return _opts(*rows)


#: Die „wie Haarfarbe“-Optionen von Bart- und Brauenfarbe.
FOLLOW_HAIR: frozenset[str] = frozenset({"FC00", "BR00"})


# --- Kategorien (feste Reihenfolge im Creator) --------------------------------

CATEGORIES: tuple[str, ...] = ("Character", "Hair", "Eyes", "Nose", "Mouth", "Chin")


# --- Die autoritative Registry (frozen) ---------------------------------------
#
# Farbwerte sind fundierte Start-Paletten (wie core/constants.py: benannt, mit
# Begründung), keine Endwahrheiten — der Designer kann sie später justieren, ohne
# dass sich IDs oder Datenmodell ändern.

REGISTRY: tuple[Parameter, ...] = (
    # ---- Character ----------------------------------------------------------
    Parameter(
        "base_face", "Character", "Grundgesicht", 1,
        _opts(
            ("BF01", "Core Oval"), ("BF02", "Long Oval"), ("BF03", "Broad Oval"),
            ("BF04", "Soft Rectangle"), ("BF05", "Soft Round"), ("BF06", "Subtle Heart"),
            ("BF07", "High Cheek"), ("BF08", "Structured Jaw"),
        ),
        default="BF01",
    ),
    Parameter(
        "skin_tone", "Character", "Hautton", 2,
        _opts(
            ("ST01", "Sehr hell", "#ffe0c8"), ("ST02", "Hell", "#f7d1b0"),
            ("ST03", "Licht", "#eec091"), ("ST04", "Warm", "#e0a878"),
            ("ST05", "Mittel", "#cf9364"), ("ST06", "Oliv", "#b97a53"),
            ("ST07", "Bronze", "#9c6142"), ("ST08", "Braun", "#7d4b34"),
            ("ST09", "Dunkelbraun", "#5c3626"), ("ST10", "Tief", "#3f251a"),
        ),
        default="ST05", is_color=True,
    ),
    # ---- Hair ---------------------------------------------------------------
    # Namen sind die vom Designer FESTGEZURRTEN (englischen) Namen — nicht übersetzen
    # (sonst Drift). Es gibt bewusst KEIN „Glatze" — kürzeste ist HS01 Uniform Buzz.
    Parameter(
        "hairstyle", "Hair", "Frisur", 1,
        _opts(
            ("HS01", "Uniform Buzz"), ("HS02", "Close Coily Crop"),
            ("HS03", "Tapered Micro Crop"), ("HS04", "Soft Side Sweep"),
            ("HS05", "Compact Blunt Bob"), ("HS06", "Rounded Curl Crop"),
            ("HS07", "Structured Fringe Crop"), ("HS08", "Open Layered Wave"),
            ("HS09", "Modern Mullet"), ("HS10", "Coily Halo"),
            ("HS11", "Center-Part Collar Cut"), ("HS12", "Long Straight Center Fall"),
            ("HS13", "Long Side-Part Waves"), ("HS14", "Long Coily Layers"),
            ("HS15", "Low Tie"), ("HS16", "High Compact Bun"),
        ),
        default="HS08",
    ),
    # Autoritative Palette (Designer, frozen). Hex folgt dem Namen.
    Parameter(
        "hair_color", "Hair", "Haarfarbe", 2,
        _hair_palette("HC"),
        default="HC03", is_color=True,
    ),
    # Autoritative Namen (Designer, frozen). FH09 = Connected Goatee (verbundener
    # Schnauzer + zentraler Kinnbart, saubere Wangen/Kiefer).
    Parameter(
        "facial_hair", "Hair", "Bart", 3,
        _opts(
            ("FH01", "Clean Shaven"), ("FH02", "Light Stubble"),
            ("FH03", "Heavy Stubble / 3-Day Beard"), ("FH04", "Short Beard"),
            ("FH05", "Full Beard"), ("FH06", "Long Full Beard"),
            ("FH07", "Mustache"), ("FH08", "Mustache + Chin Beard"),
            ("FH09", "Connected Goatee"), ("FH10", "Short Boxed Beard"),
        ),
        default="FH01",
    ),
    Parameter(
        "facial_hair_color", "Hair", "Bartfarbe", 4,
        _hair_palette("FC", follow=True),
        default="FC00", is_color=True,
    ),
    # ---- Eyes ---------------------------------------------------------------
    Parameter(
        "eye_shape", "Eyes", "Augenform", 1,
        _opts(
            ("ES01", "Neutral Standard"), ("ES02", "Soft Almond"), ("ES03", "Open Soft"),
            ("ES04", "Narrow Horizontal"), ("ES05", "Soft Rounded"), ("ES06", "Subtle Deep-Set"),
        ),
        default="ES01",
    ),
    # Autoritative Palette (Designer, frozen). Hex folgt dem Namen.
    Parameter(
        "eye_color", "Eyes", "Augenfarbe", 2,
        _opts(
            ("EC01", "Dark Brown", "#3a2618"), ("EC02", "Medium Brown", "#5c4028"),
            ("EC03", "Light Brown", "#7d5a34"), ("EC04", "Hazel", "#8a6b3f"),
            ("EC05", "Olive Green", "#6b6b3a"), ("EC06", "Green", "#3f6b4a"),
            ("EC07", "Blue Grey", "#6d8794"), ("EC08", "Blue", "#3f6ea6"),
        ),
        default="EC02", is_color=True,
    ),
    Parameter(
        "eyebrow_shape", "Eyes", "Augenbrauen-Form", 3,
        _opts(
            ("EB01", "Straight"), ("EB02", "Soft Straight"), ("EB03", "Soft Arch"),
            ("EB04", "Moderate Angle"), ("EB05", "Subtle Rising"), ("EB06", "Subtle Falling"),
        ),
        default="EB01",
    ),
    Parameter(
        "eyebrow_thickness", "Eyes", "Augenbrauen-Dicke", 4,
        _opts(("ET01", "Fine"), ("ET02", "Medium"), ("ET03", "Strong")),
        default="ET02",
    ),
    Parameter(
        "eyebrow_color", "Eyes", "Augenbrauen-Farbe", 5,
        _hair_palette("BR", follow=True),
        default="BR00", is_color=True,
    ),
    # ---- Nose ---------------------------------------------------------------
    Parameter(
        "nose_shape", "Nose", "Nasenform", 1,
        _opts(
            ("NS01", "Neutral Standard"), ("NS02", "Narrow Straight"), ("NS03", "Broad Straight"),
            ("NS04", "Soft Upturned"), ("NS05", "Soft Downturned"), ("NS06", "Subtle Convex"),
        ),
        default="NS01",
    ),
    Parameter(
        "nose_size", "Nose", "Nasengröße", 2,
        _opts(("NZ01", "Small"), ("NZ02", "Medium"), ("NZ03", "Large")),
        default="NZ02",
    ),
    # ---- Mouth --------------------------------------------------------------
    Parameter(
        "mouth_shape", "Mouth", "Mundform", 1,
        _opts(
            ("MS01", "Balanced Neutral"), ("MS02", "Defined Cupid's Bow"),
            ("MS03", "Soft Cupid's Bow"), ("MS04", "Rounded Contour"),
            ("MS05", "Structured Linear"),
        ),
        default="MS01",
    ),
    Parameter(
        "mouth_width", "Mouth", "Mundbreite", 2,
        _opts(("MW01", "Narrow"), ("MW02", "Medium"), ("MW03", "Wide")),
        default="MW02",
    ),
    Parameter(
        "lip_height", "Mouth", "Lippenhöhe", 3,
        _opts(("LH01", "Low"), ("LH02", "Medium"), ("LH03", "High")),
        default="LH02",
    ),
    Parameter(
        "lip_projection", "Mouth", "Lippen-Projektion", 4,
        _opts(("LP01", "Low"), ("LP02", "Medium"), ("LP03", "High")),
        default="LP02",
    ),
    Parameter(
        "lip_ratio", "Mouth", "Ober-/Unterlippe", 5,
        _opts(
            ("LR01", "Upper Emphasis"), ("LR02", "Balanced"), ("LR03", "Lower Emphasis"),
        ),
        default="LR02",
    ),
    # ---- Chin ---------------------------------------------------------------
    Parameter(
        "chin_shape", "Chin", "Kinnform", 1,
        _opts(
            ("CS01", "Balanced"), ("CS02", "Rounded"), ("CS03", "Squared"), ("CS04", "Tapered"),
        ),
        default="CS01",
    ),
)

#: Schneller Zugriff key -> Parameter (Reihenfolge bleibt die von REGISTRY).
_BY_KEY: dict[str, Parameter] = {p.key: p for p in REGISTRY}
#: Gültige IDs je Parameter.
_VALID: dict[str, frozenset[str]] = {p.key: frozenset(o.id for o in p.options) for p in REGISTRY}


@dataclass(frozen=True)
class CharacterConfig:
    """Die vollständige Identitäts-Konfiguration (nur stabile IDs, keine Render-Details).

    Unveränderlich (frozen): Änderungen erzeugen über ``set_option`` eine neue
    Instanz — so kann kein ungültiger Wert still in den Zustand geraten. Die
    Default-Werte sind die technische neutrale Referenz aus dem Spec."""

    base_face: str = "BF01"
    skin_tone: str = "ST05"
    hairstyle: str = "HS08"
    hair_color: str = "HC03"
    facial_hair: str = "FH01"
    facial_hair_color: str = "FC00"
    eye_shape: str = "ES01"
    eye_color: str = "EC02"
    eyebrow_shape: str = "EB01"
    eyebrow_thickness: str = "ET02"
    eyebrow_color: str = "BR00"
    nose_shape: str = "NS01"
    nose_size: str = "NZ02"
    mouth_shape: str = "MS01"
    mouth_width: str = "MW02"
    lip_height: str = "LH02"
    lip_projection: str = "LP02"
    lip_ratio: str = "LR02"
    chin_shape: str = "CS01"


#: Die Parameter-Feldnamen in Registry-Reihenfolge (= CharacterConfig-Felder).
PARAM_KEYS: tuple[str, ...] = tuple(p.key for p in REGISTRY)


def default_config() -> CharacterConfig:
    """Die neutrale Referenz-Konfiguration (frei, gültig, gleich beim Anlegen)."""
    return CharacterConfig()


def valid_ids(key: str) -> frozenset[str]:
    """Die erlaubten IDs eines Parameters (leer, wenn der Key unbekannt ist)."""
    return _VALID.get(key, frozenset())


def validate(config: CharacterConfig) -> tuple[str, ...]:
    """Sammelt Fehler (leeres Tupel = gültig). Jeder Feldwert muss eine bekannte
    ID des zugehörigen Parameters sein — arbiträre Strings sind nie gültig."""
    errors: list[str] = []
    for key in PARAM_KEYS:
        value = getattr(config, key)
        if value not in _VALID[key]:
            errors.append(f"{key}: unbekannte ID '{value}'")
    return tuple(errors)


def is_valid(config: CharacterConfig) -> bool:
    """True, wenn jeder Parameter eine gültige frozen-ID trägt."""
    return not validate(config)


def set_option(config: CharacterConfig, key: str, value: str) -> CharacterConfig:
    """Setzt EINEN Parameter und gibt eine neue Config zurück (die alte bleibt).

    Nur genau dieser Parameter ändert sich; alle anderen bleiben unangetastet.
    Unbekannter Key oder ungültige ID → ``ValueError`` (nichts geht in den Zustand)."""
    if key not in _VALID:
        raise ValueError(f"Unbekannter Parameter: {key}")
    if value not in _VALID[key]:
        raise ValueError(f"Ungültige ID '{value}' für {key}")
    return replace(config, **{key: value})


def randomize(rng: random.Random | None = None) -> CharacterConfig:
    """Eine zufällige, IMMER gültige Konfiguration (je Parameter eine echte Option)."""
    r = rng or random.Random()
    picks = {p.key: r.choice(p.options).id for p in REGISTRY}
    return CharacterConfig(**picks)


def serialize(config: CharacterConfig) -> dict[str, str]:
    """Config → JSON-fähiges Dict {key: id} (ID-basiert, nie Anzeigenamen)."""
    return {key: getattr(config, key) for key in PARAM_KEYS}


def deserialize(data: Mapping[str, object], *, strict: bool = True) -> CharacterConfig:
    """Dict → Config.

    ``strict=True`` (API-Eingang): unbekannte Keys oder ungültige IDs → ``ValueError``;
    fehlende Keys werden mit dem Default gefüllt (so laden auch ältere Teilstände).
    ``strict=False`` (robustes Laden aus der DB): unbekannte Keys werden ignoriert,
    ungültige/fehlende Werte fallen sicher auf den **Default** zurück — es wird nie
    eine Ersatz-ID erfunden."""
    if strict:
        unknown = set(data) - set(PARAM_KEYS)
        if unknown:
            raise ValueError(f"Unbekannte Parameter: {', '.join(sorted(unknown))}")
    values: dict[str, str] = {}
    for key in PARAM_KEYS:
        raw = data.get(key)
        if isinstance(raw, str) and raw in _VALID[key]:
            values[key] = raw
        elif strict and key in data:
            raise ValueError(f"Ungültige ID '{raw}' für {key}")
        else:
            values[key] = _BY_KEY[key].default
    return CharacterConfig(**values)


def sanitize(data: Mapping[str, object] | None) -> CharacterConfig:
    """Bequemes robustes Laden: None/kaputt → Default, Gültiges bleibt (nie erfinden)."""
    if not data:
        return default_config()
    return deserialize(data, strict=False)


def _follow_or_own(value: str, config: CharacterConfig) -> str:
    """„wie Haarfarbe“ (…00) → aktive Haarfarbe, sonst dieselbe Palettenstelle als HC-ID."""
    return config.hair_color if value in FOLLOW_HAIR else "HC" + value[2:]


def derive_eyebrow_color(config: CharacterConfig) -> str:
    """Augenbrauenfarbe als HC-ID: eigene Wahl oder (Default) die aktive Haarfarbe."""
    return _follow_or_own(config.eyebrow_color, config)


def derive_facial_hair_color(config: CharacterConfig) -> str:
    """Bartfarbe als HC-ID: eigene Wahl oder (Default) die aktive Haarfarbe."""
    return _follow_or_own(config.facial_hair_color, config)


def registry_payload() -> list[dict]:
    """Die Registry als JSON-fähige Struktur fürs Frontend (Kategorien → Parameter
    → Optionen). Das Frontend erzeugt daraus die UI, statt IDs doppelt zu pflegen."""
    out: list[dict] = []
    for category in CATEGORIES:
        params = [p for p in REGISTRY if p.category == category]
        out.append(
            {
                "category": category,
                "params": [
                    {
                        "key": p.key,
                        "label": p.label,
                        "order": p.order,
                        "default": p.default,
                        "is_color": p.is_color,
                        "options": [
                            {"id": o.id, "label": o.label, "order": o.order, "hex": o.hex}
                            for o in p.options
                        ],
                    }
                    for p in sorted(params, key=lambda q: q.order)
                ],
            }
        )
    return out
