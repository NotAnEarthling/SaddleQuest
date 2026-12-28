"""Aussehen der Spiegel-Figur: Erscheinung, Kosmetik-Shop, Charakter-Identität."""

from __future__ import annotations


from fastapi import (
    APIRouter,
    Depends,
)
from sqlalchemy.orm import Session

from ... import character, cosmetics
from ...db.models import (
    Bike,
    User,
)
from ...db.session import get_session
from .. import services
from ..schemas import (
    AppearanceIn,
    AppearanceOut,
    BikeLookIn,
    BikeOut,
    BuyResultOut,
    CharacterCategoryOut,
    CharacterIn,
    CharacterStateOut,
    CosmeticItemOut,
    CosmeticsOut,
)

from .common import (
    _api_error,
    get_current_user,
)

router = APIRouter()


def _resolve_figure_base(user: User) -> str:
    """Basis-Silhouette: gesetzter figure_base-Slot, sonst Default aus `sex`."""
    stored = (user.appearance or {}).get("figure_base") or {}
    item = stored.get("item_id") if isinstance(stored, dict) else None
    if item in ("male", "female"):
        return item
    return "female" if user.sex == "female" else "male"


@router.get("/me/appearance", response_model=AppearanceOut)
def get_appearance(user: User = Depends(get_current_user)) -> AppearanceOut:
    """Das gewählte Aussehen + der aufgelöste figure_base (aus `sex`, falls nicht gesetzt)."""
    return AppearanceOut(
        slots=user.appearance or {}, resolved_figure_base=_resolve_figure_base(user)
    )


@router.put("/me/appearance", response_model=AppearanceOut)
def set_appearance(
    payload: AppearanceIn,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> AppearanceOut:
    """Ersetzt das gewählte Aussehen.

    AppearanceIn prüft schon Format + bekannte Slots + Hex-Tint. Hier kommt die
    inhaltliche Prüfung dazu: „keiner" nur für nullbare Slots, jedes gewählte Teil
    muss es im Katalog geben UND dem Nutzer gehören (§ Ausdrucks-Ökonomie: man kann
    nur anlegen, was man frei/erspielt/gekauft hat)."""
    ctx = services.cosmetic_context(session, user)
    for slot, value in payload.slots.items():
        if value.item_id is None:
            if slot not in cosmetics.NULLABLE_SLOTS:
                raise _api_error(422, "slot_required", f"Der Slot {slot} braucht ein Teil.")
            continue
        item = cosmetics.get_item(slot, value.item_id)
        if item is None:
            raise _api_error(
                422, "unknown_cosmetic", f"Unbekanntes Teil {value.item_id} für Slot {slot}."
            )
        if not cosmetics.is_owned(item, **ctx):
            raise _api_error(403, "cosmetic_locked", f"{item.name} ist noch nicht freigeschaltet.")

    user.appearance = {slot: value.model_dump() for slot, value in payload.slots.items()}
    session.commit()
    session.refresh(user)
    return AppearanceOut(
        slots=user.appearance or {}, resolved_figure_base=_resolve_figure_base(user)
    )


@router.get("/me/cosmetics", response_model=CosmeticsOut)
def list_cosmetics(
    user: User = Depends(get_current_user), session: Session = Depends(get_session)
) -> CosmeticsOut:
    """Der Kosmetik-Katalog aus Nutzersicht: Kontostand, Level und jedes Teil mit
    Besitz-/Sperr-Status. Grundlage für Umkleide + Shop (frei/erspielbar/kaufbar)."""
    ctx = services.cosmetic_context(session, user)
    level = ctx["level"]
    items = []
    for item in cosmetics.CATALOG:
        owned = cosmetics.is_owned(item, **ctx)
        items.append(
            CosmeticItemOut(
                id=item.id,
                slot=item.slot,
                name=item.name,
                rarity=item.rarity,
                source=item.source,
                price=item.price,
                unlock_level=item.unlock_level,
                owned=owned,
                locked_reason=None if owned else cosmetics.locked_reason(item),
                unlock_hint=cosmetics.unlock_hint(item),
                hex=item.hex,
                variant=item.variant,
                finish=item.finish,
            )
        )
    return CosmeticsOut(gold=user.gold or 0, level=level, items=items)


@router.post("/me/cosmetics/{item_id}/buy", response_model=BuyResultOut)
def buy_cosmetic(
    item_id: str,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> BuyResultOut:
    """Kauft ein Gold-Teil frei. Nur `source="gold"`, nur wenn genug Gold da ist —
    erspielbare (earned) Teile sind bewusst NICHT käuflich (Stolz, nicht Geld, §11)."""
    item = cosmetics.get_item_by_id(item_id)
    if item is None:
        raise _api_error(404, "unknown_cosmetic", "Dieses Teil gibt es nicht.")
    if item.source != "gold":
        raise _api_error(400, "not_for_sale", "Dieses Teil lässt sich nicht kaufen.")
    unlocked = list(user.unlocked_cosmetics or [])
    if item.id in unlocked:
        raise _api_error(409, "already_owned", "Das hast du schon freigeschaltet.")
    if (user.gold or 0) < item.price:
        raise _api_error(
            400, "not_enough_gold", f"Zu wenig Gold — {item.name} kostet {item.price}.",
            price=item.price,
        )
    user.gold = (user.gold or 0) - item.price
    unlocked.append(item.id)
    user.unlocked_cosmetics = unlocked
    session.commit()
    session.refresh(user)
    return BuyResultOut(gold=user.gold or 0, unlocked=list(user.unlocked_cosmetics or []))


# --- Rad-Umbau (Werkstatt-Reiter „Umbau") -------------------------------------
# Der Look gehört dem RAD (Bike.look), die Teile dem Nutzer (Katalog + Besitz wie bei
# der Garderobe). Reine Ausdrucks-Ökonomie: Typ/Gewicht/Physik bleiben unberührt.


@router.put("/me/bikes/{bike_id}/look", response_model=BikeOut)
def set_bike_look(
    bike_id: int,
    payload: BikeLookIn,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> Bike:
    """Ersetzt den Umbau eines Rads. Jedes Teil muss es im Katalog für sein Fach geben
    und dem Nutzer gehören; fehlende Fächer bekommen den Standard."""
    bike = next((b for b in user.bikes if b.id == bike_id and not b.archived), None)
    if bike is None:
        raise _api_error(404, "bike_not_found", "Dieses Rad gibt es nicht.", id=bike_id)
    ctx = services.cosmetic_context(session, user)
    for slot, item_id in payload.look.items():
        if slot not in cosmetics.BIKE_LOOK_DEFAULTS:
            raise _api_error(422, "unknown_slot", f"Unbekanntes Fach {slot}.")
        item = cosmetics.get_item(slot, item_id)
        if item is None:
            raise _api_error(422, "unknown_cosmetic", f"Unbekanntes Teil {item_id} für {slot}.")
        if not cosmetics.is_owned(item, **ctx):
            raise _api_error(403, "cosmetic_locked", f"{item.name} ist noch nicht freigeschaltet.")
    bike.look = cosmetics.sanitize_bike_look(payload.look)
    session.commit()
    session.refresh(bike)
    return bike


# --- Charakter-Identität (§ character.py) -------------------------------------
# Die KOSTENLOSE Identitäts-Schicht (Creator 2D v1.0): frozen-IDs, feste Paletten.
# Validierung gegen die eine autoritative Registry in `character.py` — die UI wird
# aus `registry_payload()` erzeugt, IDs werden nirgends doppelt gepflegt.


def _character_state(user: User) -> CharacterStateOut:
    """Den gespeicherten Identitäts-Stand robust laden (Müll/NULL → Default) und
    mit abgeleiteten Farben + Default für „Reset" ausliefern."""
    cfg = character.sanitize(user.character)
    return CharacterStateOut(
        config=character.serialize(cfg),
        derived={
            "eyebrow_color": character.derive_eyebrow_color(cfg),
            "facial_hair_color": character.derive_facial_hair_color(cfg),
        },
        default=character.serialize(character.default_config()),
        created=user.character is not None,
    )


@router.get("/me/character/registry", response_model=list[CharacterCategoryOut])
def character_registry(user: User = Depends(get_current_user)) -> list[CharacterCategoryOut]:
    """Die autoritative Registry (Kategorien → Parameter → Optionen). Statisch —
    das Frontend erzeugt daraus die Auswahl-UI."""
    return character.registry_payload()


@router.get("/me/character", response_model=CharacterStateOut)
def get_character(user: User = Depends(get_current_user)) -> CharacterStateOut:
    """Die gespeicherte Identität (oder die neutrale Referenz, falls nie gesetzt)."""
    return _character_state(user)


@router.put("/me/character", response_model=CharacterStateOut)
def set_character(
    payload: CharacterIn,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> CharacterStateOut:
    """Ersetzt die Identität. Jeder Parameter muss eine bekannte frozen-ID tragen
    (Prüfung gegen die Registry); Ungültiges kommt nie in den Zustand (§3)."""
    try:
        cfg = character.deserialize(payload.config, strict=True)
    except ValueError as exc:
        raise _api_error(422, "invalid_character", str(exc)) from exc
    user.character = character.serialize(cfg)
    session.commit()
    session.refresh(user)
    return _character_state(user)


# --- Interne Verwaltung (`/door`) ---------------------------------------------
# Bewusst NICHT unter `/admin`: weder Frontend-Adresse noch API-Pfad. Alles hier
# hängt an `require_admin` (Allowlist aus der Server-Umgebung) — die Berechtigung
# entscheidet der Server bei jedem Aufruf, der Pfadname ist nur eine zusätzliche
# Hürde, keine Sicherheit für sich. Passwörter kann diese Verwaltung NICHT
# anzeigen (sie liegen nur als scrypt-Hash vor), nur zurücksetzen.
