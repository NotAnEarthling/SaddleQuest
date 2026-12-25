"""Fortschritt: Spiegel-Status, Verlauf, Quests, Kampagnen, Rückblick,
Abzeichen, Wetter (§10, §11)."""

from __future__ import annotations


from fastapi import (
    APIRouter,
    Depends,
    Request,
)
from sqlalchemy.orm import Session

from ...core.history import HistorySpan
from ...db.models import (
    User,
)
from ...db.session import get_session
from .. import services
from ..schemas import (
    AchievementOut,
    CampaignsOverviewOut,
    CampaignStartIn,
    CampaignTitleOut,
    ForecastDayOut,
    HistoryOut,
    QuestsOut,
    QuestSwapIn,
    RecapOut,
    StatusOut,
    WeatherBackfillOut,
)

from .common import (
    _api_error,
    get_current_user,
)

router = APIRouter()


@router.get("/me/status", response_model=StatusOut)
def get_status(user: User = Depends(get_current_user)) -> dict:
    return services.user_status(user)


@router.get("/me/history", response_model=HistoryOut)
def get_history(
    span: HistorySpan = HistorySpan.MONTHS,
    user: User = Depends(get_current_user),
) -> dict:
    """„Wie habe ich mich entwickelt?" — der Spiegel als Zeitreihe (§3/§5)."""
    return services.user_history(user, span)


@router.get("/me/quests/today", response_model=QuestsOut)
def get_quests_today(
    request: Request,
    lat: float | None = None,
    lon: float | None = None,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    """„Was soll ich heute tun?" — die tägliche Coaching-Entscheidung (§9).

    Optionale `lat`/`lon`: der aktuelle Standort (GPS-Knopf „ich fahre HIER"),
    für den Gelände + Wetter gelten. Ohne sie nimmt der Server den letzten
    Fahrort. Der Trainingsstand (Form/Mana) bleibt davon unberührt. Die Session
    erlaubt der Kampagne (§10 Typ 3), ihren Fortschritt hier fortzuschreiben."""
    location = (lat, lon) if lat is not None and lon is not None else None
    quests = services.user_quests(
        user, location=location, cache_dir=request.app.state.osm_cache_dir, session=session
    )
    # Inklusive der i18n-Schlüssel + params (Block B): Ohne sie fiele das Frontend
    # für Tages- und Erkundungs-Quest auf die deutsche Prosa zurück — sie wären in
    # anderen Sprachen unübersetzt (die *_key-Felder fehlten hier früher).
    quest_fields = (
        "title", "narrative", "workout", "duration_min", "intervals", "reason",
        "title_key", "narrative_key", "workout_key", "reason_key", "params",
    )

    def _flatten(quest) -> dict:
        return {**{f: getattr(quest, f) for f in quest_fields}, "quest_type": quest.quest_type.value}

    # Workout-Export aufs Radgerät: nur solange die Quest noch offen ist (erledigt
    # heißt Ruhe, §3.4) und nur für Quests mit fester Einheit.
    quests["workout_export"] = (
        None if quests.get("daily_done") else services.workout_export_info(user, quests["daily"])
    )
    quests["daily"] = _flatten(quests["daily"])
    if quests.get("exploration") is not None:
        quests["exploration"]["quest"] = _flatten(quests["exploration"]["quest"])
    return quests


_SWAP_ERRORS = {
    "onboarding": (409, "Vor der Aufnahmeprüfung gibt es nichts zu tauschen."),
    "done": (409, "Die Quest ist schon erledigt, getauscht wird nicht mehr."),
    "unavailable": (422, "Diese Variante gibt es für die heutige Quest nicht."),
    "unknown": (422, "Unbekannte Variante."),
    "missing": (409, "Keine heutige Quest gefunden."),
}


@router.post("/me/quests/today/swap", response_model=QuestsOut)
def swap_quest_today(
    payload: QuestSwapIn,
    request: Request,
    lat: float | None = None,
    lon: float | None = None,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    """Tagesquest tauschen: kürzer, leichter oder länger (gleiche Intensität), oder
    mit `reset` zurück zum Vorschlag. Die Intensität steigt dabei nie (§3.4)."""
    try:
        services.swap_daily_quest(session, user, payload.kind)
    except services.SwapError as exc:
        status, message = _SWAP_ERRORS.get(exc.code, (422, "Tausch nicht möglich."))
        raise _api_error(status, f"quest_swap_{exc.code}", message) from exc
    return get_quests_today(request, lat, lon, user, session)


# --- Kampagnen / Story-Bögen (§10 Typ 3) ------------------------------------


@router.get("/me/campaigns", response_model=CampaignsOverviewOut)
def get_campaigns(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    """Kampagnen-Übersicht: aktiver Stand (wird hier fortgeschrieben), Katalog,
    Vorschlag und Chronik (§10 Typ 3)."""
    return services.campaigns_overview(session, user)


@router.get("/me/recap", response_model=RecapOut)
def get_recap(
    year: int | None = None,
    month: int | None = None,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    """Monats-Rückblick (§11, „Wrapped"): der Monat in ehrlichen Zahlen. Ohne
    year/month der jüngste Monat mit Fahrten; jede Antwort trägt die wählbaren
    Monate mit."""
    return services.user_recap(session, user, year, month)


@router.put("/me/campaigns/active", response_model=CampaignsOverviewOut)
def start_campaign(
    payload: CampaignStartIn,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    """Kampagne starten oder wechseln. Ein Wechsel VERWIRFT den Fortschritt der
    laufenden Kampagne — das Frontend warnt davor (§10 Typ 3)."""
    try:
        services.start_campaign(session, user, payload.campaign_id)
    except ValueError as err:
        raise _api_error(422, "detail", str(err)) from err
    return services.campaigns_overview(session, user)


@router.delete("/me/campaigns/active", response_model=CampaignsOverviewOut)
def abandon_campaign(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    """Laufende Kampagne abbrechen — Fortschritt verfällt, kein Chronik-Eintrag."""
    services.abandon_campaign(session, user)
    return services.campaigns_overview(session, user)


# --- POI-Erkundung / Entdecker-Karte (§10.1) --------------------------------


@router.get("/me/achievements", response_model=list[AchievementOut])
def list_achievements(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> list[dict]:
    """Alle Abzeichen des Nutzers mit erreichter Stufe und Fortschritt (§11)."""
    return services.user_achievements(session, user)


@router.get("/me/campaign-titles", response_model=list[CampaignTitleOut])
def list_campaign_titles(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> list[dict]:
    """Verdiente Kampagnen-Titel (§10 Typ 3) — zusammen mit den Abzeichen gezeigt,
    aber stapelbar statt gestuft: `count` je Titel, wie oft geschafft."""
    return services.campaign_titles(session, user)


@router.get("/me/weather/forecast", response_model=list[ForecastDayOut])
def get_weather_forecast(
    request: Request,
    days: int = 7,
    lat: float | None = None,
    lon: float | None = None,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> list[dict]:
    """Radwetter der nächsten Tage am Fahrgebiet (§9/§11) — leere Liste, solange
    es keine Fahrt mit Track gibt (dann kennt der Server das Fahrgebiet nicht).

    Optionale `lat`/`lon`: der aktuelle Standort (GPS-Knopf), damit die
    Vorhersage demselben Ort folgt wie die Quests."""
    location = (lat, lon) if lat is not None and lon is not None else None
    return services.weather_forecast(
        session, user, request.app.state.osm_cache_dir, max(1, min(14, days)), location=location
    )


@router.post("/me/achievements/backfill-weather", response_model=WeatherBackfillOut)
def backfill_weather(
    request: Request,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    """Wetter für bestehende Fahrten mit Track nachladen (§11) — für die Wetter-
    Achievements rückwirkend. Fahrten ohne Track können nicht nachgebessert werden."""
    return services.backfill_weather(session, user, request.app.state.osm_cache_dir)


# --- Aussehen der Spiegel-Figur (§ docs/charakter.md) -------------------------
# Reine Ausdrucks-Ökonomie (§11): gewählte Kosmetik, nie ein Vorteil. Das
# Aussehen liegt als JSON am Nutzer (`appearance`); die Grafik pro Slot kommt
# später (Designer) — das Datenmodell bleibt.
