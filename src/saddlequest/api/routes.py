"""HTTP-Endpoints: Nutzer anlegen, Fahrten hochladen, Status (der Spiegel)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile
from sqlalchemy.orm import Session

from ..core.history import HistorySpan
from ..db.models import Ride, User
from ..db.session import get_session
from . import services
from .schemas import (
    FocusIn,
    HistoryOut,
    QuestsOut,
    RideOut,
    RpeIn,
    StatusOut,
    UserCreate,
    UserOut,
)

router = APIRouter()

#: Größte akzeptierte Upload-Datei [Bytes].
#:
#: Gemessen, nicht geraten: Eine echte 724-KB-Komoot-GPX (5445 Punkte) belegt
#: beim Parsen ~14 MB — Faktor ~20 zwischen Datei und Arbeitsspeicher. Der Pi 3
#: B+ hat 1 GB RAM für Postgres, Backend und nginx zusammen; nginx' bisheriges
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
            raise HTTPException(
                status_code=413,
                detail=(
                    f"Die Datei ist größer als {MAX_UPLOAD_BYTES // 1024 // 1024} MB. "
                    "Das reicht für jede reale Ausfahrt — sieht die Datei richtig "
                    "aus, exportiere sie bitte als einzelne Fahrt statt als "
                    "gesammelte Historie."
                ),
            )
        chunks.append(chunk)
    return b"".join(chunks)


def _user_or_404(session: Session, user_id: int) -> User:
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail=f"Nutzer {user_id} nicht gefunden")
    return user


@router.post("/users", response_model=UserOut, status_code=201)
def create_user(payload: UserCreate, session: Session = Depends(get_session)) -> User:
    user = User(
        name=payload.name,
        rider_weight_kg=payload.rider_weight_kg,
        bike_weight_kg=payload.bike_weight_kg,
        bike_type=payload.bike_type.value,
        sex=payload.sex.value,
        birth_year=payload.birth_year,
        # Optional (§12): Wer sich noch nicht festlegen will, faengt ohne an.
        focus=payload.focus.value if payload.focus else None,
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


@router.get("/users/{user_id}", response_model=UserOut)
def get_user(user_id: int, session: Session = Depends(get_session)) -> User:
    return _user_or_404(session, user_id)


@router.patch("/users/{user_id}/focus", response_model=UserOut)
def set_focus(
    user_id: int,
    payload: FocusIn,
    session: Session = Depends(get_session),
) -> User:
    """Fokus-Deklaration (§12): lenkt die Quest-Auswahl, nie das Auto-Skilling."""
    user = _user_or_404(session, user_id)
    user.focus = payload.focus.value if payload.focus else None
    session.commit()
    session.refresh(user)
    return user


@router.post("/users/{user_id}/rides", response_model=RideOut, status_code=201)
async def upload_ride(
    user_id: int,
    file: UploadFile,
    request: Request,
    use_osm: bool = True,
    session: Session = Depends(get_session),
) -> Ride:
    user = _user_or_404(session, user_id)
    data = await _read_limited(file)
    try:
        ride = services.process_upload(
            user,
            filename=file.filename or "",
            data=data,
            use_osm=use_osm,
            osm_cache_dir=request.app.state.osm_cache_dir,
        )
    except services.DuplicateRideError as err:
        # 409, nicht 422: die Datei ist nicht kaputt, sie ist nur nicht neu (§15.1).
        raise HTTPException(status_code=409, detail=str(err)) from err
    except services.NonCyclingActivityError as err:
        # 422, nicht 409: die Datei ist neu und wohlgeformt — sie ist bloß keine
        # Radfahrt (§3). Kein Zustandskonflikt, sondern falscher Inhalt.
        raise HTTPException(status_code=422, detail=str(err)) from err
    except ValueError as err:
        raise HTTPException(status_code=422, detail=str(err)) from err
    session.add(ride)
    session.commit()
    session.refresh(ride)
    return ride


@router.patch("/users/{user_id}/rides/{ride_id}/rpe", response_model=RideOut)
def set_ride_rpe(
    user_id: int,
    ride_id: int,
    payload: RpeIn,
    session: Session = Depends(get_session),
) -> Ride:
    """„Wie hart war das?" (§8) — nachträglich änderbar, falls man sich vertippt."""
    user = _user_or_404(session, user_id)
    ride = session.get(Ride, ride_id)
    if ride is None or ride.user_id != user.id:
        raise HTTPException(status_code=404, detail=f"Fahrt {ride_id} nicht gefunden")
    ride.rpe = payload.rpe
    session.commit()
    session.refresh(ride)
    return ride


@router.get("/users/{user_id}/rides", response_model=list[RideOut])
def list_rides(user_id: int, session: Session = Depends(get_session)) -> list[Ride]:
    user = _user_or_404(session, user_id)
    return sorted(user.rides, key=lambda r: r.start_time)


@router.get("/users/{user_id}/status", response_model=StatusOut)
def get_status(user_id: int, session: Session = Depends(get_session)) -> dict:
    user = _user_or_404(session, user_id)
    return services.user_status(user)


@router.get("/users/{user_id}/history", response_model=HistoryOut)
def get_history(
    user_id: int,
    span: HistorySpan = HistorySpan.MONTHS,
    session: Session = Depends(get_session),
) -> dict:
    """„Wie habe ich mich entwickelt?" — der Spiegel als Zeitreihe (§3/§5)."""
    user = _user_or_404(session, user_id)
    return services.user_history(user, span)


@router.get("/users/{user_id}/quests/today", response_model=QuestsOut)
def get_quests_today(user_id: int, session: Session = Depends(get_session)) -> dict:
    """„Was soll ich heute tun?" — die tägliche Coaching-Entscheidung (§9)."""
    user = _user_or_404(session, user_id)
    quests = services.user_quests(user)
    quest_fields = ("title", "narrative", "workout", "duration_min", "intervals", "reason")

    def _flatten(quest) -> dict:
        return {**{f: getattr(quest, f) for f in quest_fields}, "quest_type": quest.quest_type.value}

    quests["daily"] = _flatten(quests["daily"])
    if quests.get("exploration") is not None:
        quests["exploration"]["quest"] = _flatten(quests["exploration"]["quest"])
    return quests
