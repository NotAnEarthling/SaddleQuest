"""Fahrten: Upload, Liste, Belohnung, GPS-Spur, RPE, nachträgliche Korrektur."""

from __future__ import annotations

import threading
from pathlib import Path

from fastapi import (
    APIRouter,
    Depends,
    Request,
    UploadFile,
)
from starlette.concurrency import run_in_threadpool
from sqlalchemy import update
from sqlalchemy.orm import Session

from ...db.models import (
    PoiDiscovery,
    Ride,
    User,
)
from ...db.session import get_session
from .. import services
from ..schemas import (
    RideOut,
    RideRewardOut,
    RpeIn,
    TrackOut,
)

from .common import (
    _api_error,
    get_current_user,
)

router = APIRouter()


#: Größte akzeptierte Upload-Datei [Bytes].
#:
#: Gemessen, nicht geraten: Eine echte 724-KB-Komoot-GPX (5445 Punkte) belegt
#: beim Parsen ~14 MB — Faktor ~20 zwischen Datei und Arbeitsspeicher. Der Pi 3
#: B+ hat 1 GB RAM für Backend und nginx zusammen; nginx' bisheriges
#: `client_max_body_size 32m` entspräche also ~630 MB Spitze und risse den
#: Stack mit — ganz ohne Angreifer, eine lange Tour würde reichen.
#:
#: 16 MB sind bei ~136 Byte je Trackpunkt rund 32 Stunden 1-Hz-Aufzeichnung,
#: also jede reale Einzelfahrt bis weit ins Ultra-Format hinein (die größte
#: echte Datei im Projekt: 724 KB). Spitze dabei ~320 MB: eng, aber überlebbar.
#: nginx deckelt denselben Wert an der Kante — dort kostet die Ablehnung nichts,
#: weil der Körper gar nicht erst bis Python durchkommt. Die Grenze hier gilt
#: für den Dev-Server und jeden Weg, der nginx nicht durchläuft.
MAX_UPLOAD_BYTES = 16 * 1024 * 1024


_UPLOAD_CHUNK_BYTES = 1024 * 1024


async def _read_limited(file: UploadFile) -> bytes:
    """Liest die hochgeladene Datei, bricht oberhalb von MAX_UPLOAD_BYTES ab.

    Stückweise statt `await file.read()` am Stück: Sonst läge die Datei
    vollständig im Speicher, bevor die Grenze überhaupt geprüft werden könnte.
    """
    chunks: list[bytes] = []
    total = 0
    while chunk := await file.read(_UPLOAD_CHUNK_BYTES):
        total += len(chunk)
        if total > MAX_UPLOAD_BYTES:
            raise _api_error(
                413,
                "file_too_large",
                (
                    f"Die Datei ist größer als {MAX_UPLOAD_BYTES // 1024 // 1024} MB. "
                    "Das reicht für jede reale Ausfahrt — sieht die Datei richtig "
                    "aus, exportiere sie bitte als einzelne Fahrt statt als "
                    "gesammelte Historie."
                ),
                mb=MAX_UPLOAD_BYTES // 1024 // 1024,
            )
        chunks.append(chunk)
    return b"".join(chunks)


#: Höchstens EINE Fahrt wird gleichzeitig verarbeitet. Eine 16-MB-GPX belegt
#: beim Parsen bis zu ~320 MB (MAX_UPLOAD_BYTES) — zwei parallel rissen den
#: 1-GB-Pi. Solange der Upload den Event-Loop blockierte, war das ungewollt
#: garantiert; seit er im Threadpool läuft, sorgt dieses Semaphor dafür.
#: Ein threading-Semaphor (kein anyio-Limiter): unabhängig vom Event-Loop, und
#: ein wartender Upload belegt nur einen Threadpool-Platz, nicht den Loop.
_UPLOAD_PROCESSING = threading.BoundedSemaphore(1)


@router.post("/me/rides", response_model=RideOut, status_code=201)
async def upload_ride(
    file: UploadFile,
    request: Request,
    use_osm: bool = True,
    use_weather: bool = False,
    bike_id: int | None = None,
    indoor: bool = False,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> Ride:
    """Fahrt hochladen. Nur das Einlesen der Datei ist async; Parsen, Physik und
    die Netz-Abfragen (Overpass, Höhe, Wetter — je bis zu 20 s) laufen im
    Threadpool. Direkt im async-Handler blockierten sie den einzigen Event-Loop:
    Während eines Uploads hätte die App für ALLE Nutzer nicht geantwortet."""
    data = await _read_limited(file)
    return await run_in_threadpool(
        _process_and_store_upload,
        session,
        user,
        filename=file.filename or "",
        data=data,
        use_osm=use_osm,
        use_weather=use_weather,
        bike_id=bike_id,
        indoor=indoor,
        osm_cache_dir=request.app.state.osm_cache_dir,
    )


def _process_and_store_upload(
    session: Session,
    user: User,
    *,
    filename: str,
    data: bytes,
    use_osm: bool,
    use_weather: bool,
    bike_id: int | None,
    osm_cache_dir: Path,
    indoor: bool = False,
) -> Ride:
    """Synchroner Teil von upload_ride — läuft im Threadpool (s. dort)."""
    # Welches Rad (§13)? Die gewählte ID, sonst das Standard-Rad. Es entscheidet
    # Physik (Crr/CdA, Masse) und ob Watt unterdrückt werden (E-Bike).
    bike = services.resolve_upload_bike(user, bike_id)
    try:
        with _UPLOAD_PROCESSING:
            ride = services.process_upload(
                user,
                filename=filename,
                data=data,
                use_osm=use_osm,
                osm_cache_dir=osm_cache_dir,
                use_weather=use_weather,
                bike=bike,
                indoor=indoor,
            )
    except services.DuplicateRideError as err:
        # 409, nicht 422: die Datei ist nicht kaputt, sie ist nur nicht neu (§15.1).
        raise _api_error(409, "detail", str(err)) from err
    except services.NonCyclingActivityError as err:
        # 422, nicht 409: die Datei ist neu und wohlgeformt — sie ist bloß keine
        # Radfahrt (§3). Kein Zustandskonflikt, sondern falscher Inhalt.
        raise _api_error(422, "detail", str(err)) from err
    except services.ImplausibleRideError as err:
        # 422: unmöglich schneller Brutto-Schnitt — kaputte/fehlskalierte Datei
        # oder ein Fahrzeug-Track. Übersetzbar über den Code + km/h-Zahlen.
        raise _api_error(
            422,
            "implausible_speed",
            str(err),
            avg=round(err.avg_kmh),
            max=round(err.max_kmh),
        ) from err
    except ValueError as err:
        raise _api_error(422, "detail", str(err)) from err
    session.add(ride)
    session.commit()
    session.refresh(ride)
    return ride


@router.patch("/me/rides/{ride_id}/rpe", response_model=RideOut)
def set_ride_rpe(
    ride_id: int,
    payload: RpeIn,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> Ride:
    """„Wie hart war das?" (§8) — nachträglich änderbar, falls man sich vertippt."""
    ride = session.get(Ride, ride_id)
    if ride is None or ride.user_id != user.id:
        raise _api_error(404, "ride_not_found", f"Fahrt {ride_id} nicht gefunden", id=ride_id)
    ride.rpe = payload.rpe
    session.commit()
    session.refresh(ride)
    return ride


def _own_ride(session: Session, user: User, ride_id: int) -> Ride:
    """Eigene Fahrt oder 404 — verrät nicht, welche fremden ids existieren (§15)."""
    ride = session.get(Ride, ride_id)
    if ride is None or ride.user_id != user.id:
        raise _api_error(404, "ride_not_found", f"Fahrt {ride_id} nicht gefunden", id=ride_id)
    return ride


@router.post("/me/rides/{ride_id}/elevation/recompute", response_model=RideOut)
def recompute_ride_elevation(
    ride_id: int,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> Ride:
    """„Höhe neu berechnen": GPS-Höhensprünge glätten, Höhenmeter und — bei
    reiner GPS-Physik — Watt/Effort neu rechnen (services.recompute_ride_elevation).
    Wiederholbar: Es wird immer von der gesicherten Rohhöhe aus geglättet."""
    ride = _own_ride(session, user, ride_id)
    try:
        services.recompute_ride_elevation(user, ride)
    except services.NoElevationError as err:
        raise _api_error(422, "no_elevation", str(err)) from err
    session.commit()
    session.refresh(ride)
    return ride


@router.delete("/me/rides/{ride_id}", status_code=204)
def delete_ride(
    ride_id: int,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> None:
    """Fahrt löschen (z. B. eine kaputte Aufzeichnung). XP, Form, Mana und Quests
    rechnen sich aus den übrigen Fahrten; aufgedeckte Karte und ausgezahltes
    Gold bleiben (services.delete_ride). Der Track geht per ORM-Cascade mit."""
    ride = _own_ride(session, user, ride_id)
    services.delete_ride(user, ride)
    # POI-Funde bleiben (man WAR dort), nur der Verweis auf die Fahrt fällt —
    # explizit, SQLite kaskadiert ohne PRAGMA nicht (wie db/purge.py).
    session.execute(
        update(PoiDiscovery).where(PoiDiscovery.ride_id == ride.id).values(ride_id=None)
    )
    session.delete(ride)
    session.commit()


@router.get("/me/rides", response_model=list[RideOut])
def list_rides(user: User = Depends(get_current_user)) -> list[Ride]:
    return sorted(user.rides, key=lambda r: r.start_time)


@router.get("/me/rides/{ride_id}/reward", response_model=RideRewardOut)
def get_ride_reward(
    ride_id: int,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    """Belohnungs-Karte einer Fahrt (§8/§9): XP verdient + Mana verbraucht.

    Macht den ehrlichen Tradeoff nach der Fahrt sichtbar (intensiver = mehr XP,
    aber mehr Mana weg), ohne das Scoring zu ändern. Das Frontend ruft das direkt
    nach dem Upload/der Aufzeichnung mit der frischen Fahrt-ID auf."""
    ride = session.get(Ride, ride_id)
    if ride is None or ride.user_id != user.id:
        raise _api_error(404, "ride_not_found", f"Fahrt {ride_id} nicht gefunden", id=ride_id)
    return services.ride_reward(user, ride)


@router.get("/me/rides/{ride_id}/track", response_model=TrackOut)
def get_ride_track(
    ride_id: int,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    """Verdichtete Zeitreihe einer Fahrt (Karte + Kurven, §3).

    Eigener Endpoint statt Teil von RideOut: Der Track ist das größte Feld einer
    Fahrt, und `list_rides` soll ihn nicht mitschleppen — die Detailansicht holt
    ihn gezielt je Fahrt. 404 bei fremder/unbekannter id (verrät nicht, welche
    ids existieren, §15). Bestandsfahrten ohne gespeicherten Track antworten
    freundlich mit available=false statt 404 — sie existieren ja, nur ihre
    Punkte nicht mehr."""
    ride = session.get(Ride, ride_id)
    if ride is None or ride.user_id != user.id:
        raise _api_error(404, "ride_not_found", f"Fahrt {ride_id} nicht gefunden", id=ride_id)
    if ride.track is None or not ride.track.data:
        return {"available": False, "point_count": 0}
    data = ride.track.data
    return {"available": True, "point_count": len(data.get("t", [])), **data}
