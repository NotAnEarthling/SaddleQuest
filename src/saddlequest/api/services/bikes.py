"""Räder (der Stall, §13) und die Physik-Parameter je Fahrt.

Teil der Service-Schicht (api/services/, s. dortiges __init__.py)."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from ...core.constants import (
    CDA_DEFAULTS,
    CRR_DEFAULTS,
    BikeType,
    Surface,
)
from ...core.physics import PhysicsParams
from ...db.models import Bike as BikeRow
from ...db.models import User as UserRow






def physics_params_for(user: UserRow, bike: BikeRow | None) -> PhysicsParams:
    """Physik-Parameter aus Fahrer + gewähltem Rad (§13); Basis-Crr = Asphalt für
    unzugeordnete Punkte. Das Rad bringt Gewicht (Gesamtmasse) und Typ (CdA/Sitz-
    position) mit. Ohne Rad (Defensive) greifen Rennrad-Standardwerte."""
    bike_weight = bike.bike_weight_kg if bike is not None else 10.0
    bike_type = BikeType(bike.bike_type) if bike is not None else BikeType.ROAD
    return PhysicsParams(
        total_mass_kg=user.rider_weight_kg + bike_weight,
        crr=CRR_DEFAULTS[Surface.ASPHALT],
        cda_m2=CDA_DEFAULTS[bike_type],
    )


def active_bikes(user: UserRow) -> list[BikeRow]:
    """Nicht-archivierte Räder im Stall (§13) — was der Nutzer aktuell fährt."""
    return [b for b in user.bikes if not b.archived]


def default_bike(user: UserRow) -> BikeRow | None:
    """Das Standard-Rad (Upload-Vorbelegung): das mit is_default, sonst das erste
    aktive. None nur, wenn der Stall leer ist (sollte nach der Migration nie sein)."""
    active = active_bikes(user)
    for bike in active:
        if bike.is_default:
            return bike
    return active[0] if active else None


def resolve_upload_bike(user: UserRow, bike_id: int | None) -> BikeRow | None:
    """Welches Rad gilt für diesen Upload? Die explizit gewählte ID (nur eigene
    Räder), sonst das Standard-Rad. Eine fremde/unbekannte ID fällt bewusst auf das
    Standard-Rad zurück statt zu scheitern — der Upload soll nie an der Rad-Wahl
    hängen bleiben."""
    if bike_id is not None:
        for bike in user.bikes:
            if bike.id == bike_id:
                return bike
    return default_bike(user)


def user_is_ebike_only(user: UserRow) -> bool:
    """Ist der GANZE Stall E-Bike (§13 „eigene Liga")? Dann gibt es nie ehrliche
    Watt → Explorer-Liga: dauerbasierte Aufnahme, kein Fitness-Rang. Sobald auch
    nur EIN Muskelrad im Stall steht, ist es die normale Liga — die E-Bike-Fahrten
    steuern dann bloß Volumen/XP bei, die Muskelrad-Fahrten bauen die Form-Stufe.
    Leerer Stall: kein E-Bike-Zwang (False), damit die normale Aufnahme greift."""
    active = active_bikes(user)
    return bool(active) and all(bike.is_ebike for bike in active)


class BikeNotFoundError(Exception):
    """Das Rad gibt es nicht (oder gehört einem anderen Nutzer). API -> 404."""


class LastBikeError(Exception):
    """Das letzte aktive Rad lässt sich nicht aus dem Stall nehmen (§13): Ohne Rad
    gäbe es keine Upload-Vorbelegung und keine Physik. API -> 409."""


#: Standard-Radnamen je Typ fürs erste Rad (Registrierung) — deckungsgleich mit
#: der Migration. Im Stall jederzeit umbenennbar.
_BIKE_TYPE_NAMES = {"road": "Rennrad", "gravel": "Gravelbike", "mtb": "Mountainbike"}


def default_bike_name(bike_type: str, is_ebike: bool) -> str:
    base = _BIKE_TYPE_NAMES.get(bike_type, "Rad")
    return f"E-{base}" if is_ebike else base


def _owned_bike(user: UserRow, bike_id: int) -> BikeRow:
    for bike in user.bikes:
        if bike.id == bike_id:
            return bike
    raise BikeNotFoundError(f"Rad {bike_id} nicht gefunden.")


def _make_sole_default(user: UserRow, chosen: BikeRow) -> None:
    """Genau ein Standard-Rad: `chosen` wird es, alle anderen verlieren es."""
    for bike in user.bikes:
        bike.is_default = bike is chosen


def add_bike(
    session: Session,
    user: UserRow,
    *,
    name: str,
    bike_type: str,
    bike_weight_kg: float,
    is_ebike: bool,
    make_default: bool = False,
    now: datetime | None = None,
) -> BikeRow:
    """Ein Rad in den Stall stellen (§13). Das ERSTE Rad wird immer Standard (sonst
    gäbe es keine Upload-Vorbelegung); sonst nur, wenn ausdrücklich gewünscht."""
    bike = BikeRow(
        user=user,
        name=name,
        bike_type=bike_type,
        bike_weight_kg=bike_weight_kg,
        is_ebike=is_ebike,
        is_default=False,
        archived=False,
        created_at=now if now is not None else datetime.now(timezone.utc).replace(tzinfo=None),
    )
    session.add(bike)
    session.flush()  # id vergeben, bevor wir Standard setzen/zurückgeben
    if make_default or not active_bikes(user):
        _make_sole_default(user, bike)
    return bike


def update_bike(
    session: Session,
    user: UserRow,
    bike_id: int,
    *,
    name: str,
    bike_type: str,
    bike_weight_kg: float,
    is_ebike: bool,
    is_default: bool,
) -> BikeRow:
    """Ein Rad ändern (§13). Wirkt nur nach VORNE (§8): alte Fahrten behalten ihre
    eingefrorenen Watt. `is_default=True` macht es zum Standard; die Standard-Rolle
    lässt sich nicht wegnehmen, ohne ein anderes Rad zu wählen (immer genau eins)."""
    bike = _owned_bike(user, bike_id)
    bike.name = name
    bike.bike_type = bike_type
    bike.bike_weight_kg = bike_weight_kg
    bike.is_ebike = is_ebike
    if is_default:
        _make_sole_default(user, bike)
    session.commit()
    session.refresh(user)
    return bike


def archive_bike(session: Session, user: UserRow, bike_id: int) -> None:
    """Ein Rad aus dem Stall nehmen (§13) — sanft (archived=True), damit alte
    Fahrten ihre Zuordnung behalten. Das letzte aktive Rad bleibt (LastBikeError);
    war es das Standard-Rad, rückt ein anderes aktives nach."""
    bike = _owned_bike(user, bike_id)
    if bike.archived:
        return
    if len(active_bikes(user)) <= 1:
        raise LastBikeError("Das letzte Rad im Stall lässt sich nicht entfernen.")
    bike.archived = True
    bike.is_default = False
    if default_bike(user) is None:
        # Standard rückte mit dem archivierten Rad ab — ein anderes aktives wählen.
        _make_sole_default(user, active_bikes(user)[0])
    session.commit()
    session.refresh(user)
