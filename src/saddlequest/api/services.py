"""Service-Schicht: verdrahtet API/DB mit dem reinen Kern — keine eigene Fachlogik."""

from __future__ import annotations

import hashlib
import logging
import math
import secrets
import tempfile
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError

from ..adapters.calendar import CalendarError, busy_days_from_ics, fetch_ics
from ..adapters.elevation import fetch_relief
from ..adapters.overpass import fetch_pois, fetch_ways
from ..adapters.weather import fetch_forecast, fetch_weather
from ..core.activity import implausible_avg_speed_mps, is_ebike_sport, non_cycling_reason
from ..core.campaigns import (
    CAMPAIGNS,
    RECOVERY_CHAPTER_DAYS,
    CampaignState,
    ChapterKind,
    ChapterStats,
    evaluate_chapter,
    step_campaign,
    suggest_campaign,
)
from ..core.classification import (
    FormStufe,
    classify_form_stufe,
    classify_sub_stufe,
    graded_wkg,
)
from ..core.constants import (
    BEST_EFFORT_LONG_WINDOW_S,
    BEST_EFFORT_SHORT_WINDOW_S,
    CDA_DEFAULTS,
    CRR_DEFAULTS,
    EXPLORATION_MIN_NEW_GRAVEL_M,
    FITNESS_TIME_CONSTANT_DAYS,
    HARD_DAY_SCORE,
    MAX_PLAUSIBLE_AVG_SPEED_MPS,
    ONBOARDING_RIDES,
    POI_DISCOVERY_RADIUS_M,
    QUEST_WINDY_DAY_MIN_MS,
    TOP_SPEED_WINDOW_S,
    BikeType,
    Sex,
    SkillTree,
    Surface,
)
from ..core.effort import ebike_activity_score, effort_score
from ..core.exploration import Cell, RideTrace, gravel_cells, new_gravel_by_ride
from ..core.ftp import BestEfforts, best_effort_w, estimate_ftp_w
from ..core.hr import (
    estimate_lthr,
    has_usable_hr,
    hr_intensity,
    hr_series,
    hr_tss,
)
from ..core.areas import tiles_from_track
from ..core.parsers import parse_ride
from ..core.physics import PhysicsParams, estimate_ride_power, haversine_m, track_distance_m
from ..core.pois import check_presence
from ..core.routes import (
    Candidate,
    densify_path,
    loop_radius_m,
    poi_candidate_priority,
    route_speed_kmh,
    target_distance_km,
    to_gpx,
    unexplored_terrain_candidates,
)
from ..adapters.brouter import fetch_route, plan_loop_route
from ..core.pmc import current_fitness, mana_share
from ..core.progression import character_progress
from ..core.quests import (
    QUEST_DAILY_GOLD,
    WEEKLY_CONSISTENCY_GOLD,
    DailyRideFacts,
    Quest,
    QuestType,
    daily_quest,
    daily_quest_done,
    exploration_quest,
    recovery_gate_active,
    weekly_progress,
    weekly_quest,
    weekly_quest_done,
)
from ..core.recap import (
    RecapRide,
    month_bounds,
    monthly_recap,
    months_with_rides,
)
from ..core.rpe import calibration_factor, srpe_score
from ..core.sensors import has_usable_power, recorded_power_w
from ..core.history import (
    HistorySpan,
    RideSummary,
    build_history,
    span_window,
)
from ..core.skills import skill_points, skill_shares, suggested_focus, total_ascent_m
from ..core.social import (
    generate_friend_code,
    normalize_friend_code,
    region_of,
    resolve_stats_visibility,
    sanitize_stats_visibility_update,
)
from ..core.speed import best_window_speed_mps, moving_time_s
from ..core.terrain import (
    Terrain,
    TerrainProfile,
    TerrainSample,
    classify_location_terrain,
    classify_terrain,
)
from ..core.track import TrackExtents, TrackSample, compress_track, track_extents
from ..core.surfaces import match_surfaces, surface_shares
from ..core.achievements import AchievementStats, evaluate as evaluate_achievements
from ..core.models import TrackPoint
from ..core.weather import HourWeather, RideWeather, classify_weather, rideability, segment_headwind_mps
from ..db.models import Bike as BikeRow
from ..db.models import CampaignRecord as CampaignRecordRow
from ..db.models import DailyQuest as DailyQuestRow
from ..db.models import Friendship as FriendshipRow
from ..db.models import PlannedRide as PlannedRideRow
from ..db.models import RideParticipant as RideParticipantRow
from ..db.models import Poi as PoiRow
from ..db.models import PoiDiscovery as PoiDiscoveryRow
from ..db.models import Ride as RideRow
from ..db.models import RideTrack as RideTrackRow
from ..db.models import User as UserRow

logger = logging.getLogger(__name__)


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


def _cells_to_json(cells: Mapping[Cell, float]) -> dict[str, float]:
    """(lat_idx, lon_idx) -> "lat_idx,lon_idx": JSON kennt nur String-Schlüssel."""
    return {f"{lat},{lon}": round(m, 3) for (lat, lon), m in cells.items()}


def _cells_from_json(raw: Mapping[str, float] | None) -> dict[Cell, float]:
    if not raw:
        return {}
    result: dict[Cell, float] = {}
    for key, meters in raw.items():
        lat, _, lon = key.partition(",")
        result[(int(lat), int(lon))] = meters
    return result


def _track_payload(samples: Sequence[TrackSample], extents: TrackExtents | None = None) -> dict:
    """Verdichtete Samples -> parallele Arrays für die JSON-Spalte / den Endpoint.

    Kompakt (keine wiederholten Schlüssel je Punkt) und ehrlich (§3): Ein Kanal,
    den KEIN Sample trägt (keine Höhe/Puls in der Datei, E-Bike ohne ehrliche
    Watt), fehlt ganz. Trägt ihn nur ein Teil der Punkte, bleibt das Array
    voll lang mit null an den Lücken — die x-Achse (t/lat/lon) darf nie
    verrutschen. `t`/`lat`/`lon`/`speed` sind immer vollständig.

    `extents` (optional, aus den VOLLEN Punkten statt der Stichprobe): echte
    Min/Max je Kanal, getrennt von den verdichteten Samples — die Oberfläche
    beschriftet die Kurven-Achsen damit statt mit Min/Max der Stichprobe
    (§3: eine Spanne darf keinen echten Extremwert verschweigen).
    """
    payload: dict = {
        "t": [s.t_s for s in samples],
        "lat": [s.lat for s in samples],
        "lon": [s.lon for s in samples],
        "speed": [s.speed_mps for s in samples],
    }
    if any(s.ele_m is not None for s in samples):
        payload["ele"] = [s.ele_m for s in samples]
    if any(s.hr_bpm is not None for s in samples):
        payload["hr"] = [s.hr_bpm for s in samples]
    if any(s.power_w is not None for s in samples):
        payload["power"] = [s.power_w for s in samples]
    if extents is not None:
        ranges: dict = {"speed": list(extents.speed_mps)}
        if extents.ele_m is not None:
            ranges["ele"] = list(extents.ele_m)
        if extents.power_w is not None:
            ranges["power"] = list(extents.power_w)
        if extents.hr_bpm is not None:
            ranges["hr"] = list(extents.hr_bpm)
        payload["ranges"] = ranges
    return payload


def _weather_summary(rw: RideWeather) -> dict:
    """RideWeather → JSON-Zusammenfassung für die Spalte rides.weather (§11)."""
    return {
        "clear_m": round(rw.clear_m, 1),
        "rain_m": round(rw.rain_m, 1),
        "snow_m": round(rw.snow_m, 1),
        "cloud_m": round(rw.cloud_m, 1),
        "headwind_m": round(rw.headwind_m, 1),
        "temp_min_c": rw.temperature_min_c,
        "temp_max_c": rw.temperature_max_c,
    }


def _recompute_new_gravel(user: UserRow, rides: Sequence[RideRow]) -> None:
    """`new_gravel_m` aller Fahrten nach FAHRT-Chronologie neu bestimmen (§10 Typ 4).

    Nötig nach JEDEM Upload, nicht nur für die neue Fahrt: Wer eine ältere Fahrt
    nachreicht, verschiebt damit, wer welches Terrain zuerst gesehen hat — die
    Antwort für die späteren Fahrten ändert sich rückwirkend mit. Vorher wuchs
    die Historie in der Reihenfolge des Hochladens, weshalb dieselben Fahrten je
    nach Upload-Reihenfolge verschiedene Ergebnisse lieferten (§3).

    Fahrten ohne aufgezeichnete Zellen bleiben unangetastet: Das sind die ohne
    OSM-Abgleich (`use_osm=false`) und die aus der Zeit vor dieser Rechnung.
    Deren Terrain steckt in `user.explored_cells` und geht als Vorgeschichte in
    die Rechnung ein, damit es nicht ein zweites Mal als Neuland zählt.
    """
    mit_zellen = [r for r in rides if r.gravel_cells]
    if not mit_zellen:
        return

    zugeordnet: set[Cell] = set()
    for ride in mit_zellen:
        zugeordnet |= set(_cells_from_json(ride.gravel_cells))
    vorgeschichte = {tuple(cell) for cell in (user.explored_cells or [])} - zugeordnet

    traces = [
        RideTrace(start_time=r.start_time, cells=_cells_from_json(r.gravel_cells))
        for r in mit_zellen
    ]
    for ride, meters in zip(mit_zellen, new_gravel_by_ride(traces, vorgeschichte)):
        ride.new_gravel_m = meters


def _naive_utc(moment: datetime) -> datetime:
    """Zeitzonenbewusst -> naives UTC, so wie die DB es speichert (models.py).

    Die Parser liefern aware-Zeiten, die Spalte `rides.start_time` ist
    zeitzonenlos. SQLite wirft die Zone beim Schreiben stillschweigend weg —
    beim Zurücklesen kommt ein naives Datum. Ein Vergleich `aware == naive` ist
    in Python NIE wahr, die Dubletten-Prüfung liefe also immer ins Leere.
    Darum hier einmal sauber umrechnen, statt sich auf das Verhalten des
    Dialekts zu verlassen (Postgres reagiert darauf anders als SQLite).
    """
    if moment.tzinfo is None:
        return moment
    return moment.astimezone(timezone.utc).replace(tzinfo=None)


class DuplicateRideError(Exception):
    """Diese Fahrt ist schon verbucht (§15.1).

    Bewusst KEIN ValueError: Die Datei ist nicht ungültig, sie ist bloß nicht
    neu. Die API macht daraus 409 (Conflict) statt 422.
    """


class NonCyclingActivityError(Exception):
    """Die Datei ist eine Aktivität, aber keine Radfahrt (§3, core/activity.py).

    Ablehnen statt annehmen-und-ausschließen — anders als bei zu kurzen
    Fahrten. Eine 10-Minuten-Runde ist echtes Fahren (§5) und wird nur von der
    Einstufung ausgenommen (`qualifying_rides`), behält aber alles andere.
    Für eine Wanderung gibt es diesen Mittelweg nicht: Sie müsste aus
    Einstufung, FTP, Effort-Score, Skillpunkten, Formkurve, Wochen-Quest UND
    Erkundung heraus — was übrig bliebe, wäre eine Zeile ohne Aussage, und
    jede dieser Ausschluss-Stellen wäre eine, die man künftig vergessen kann.

    KEIN 409 wie bei der Dublette: „Conflict" hieße, es kollidiert mit
    vorhandenem Zustand. Diese Datei ist wohlgeformt und neu — sie ist bloß
    inhaltlich nicht das, was Saddlequest verbucht. Die API macht daraus 422.
    """


class ImplausibleRideError(Exception):
    """Der Brutto-Schnitt ist unmöglich hoch (core/activity.py) — kaputte oder
    fehlskalierte Datei bzw. ein Fahrzeug-Track. Wie NonCyclingActivityError ein
    422: wohlgeformt, aber inhaltlich keine echte Radfahrt. Trägt die Zahlen für
    eine übersetzbare Fehlermeldung (avg/max in km/h)."""

    def __init__(self, avg_kmh: float, max_kmh: float) -> None:
        self.avg_kmh = avg_kmh
        self.max_kmh = max_kmh
        super().__init__(
            f"Brutto-Schnitt {avg_kmh:.0f} km/h übersteigt {max_kmh:.0f} km/h — "
            "keine plausible Radfahrt."
        )


def process_upload(
    user: UserRow,
    filename: str,
    data: bytes,
    use_osm: bool,
    osm_cache_dir: Path,
    use_weather: bool = False,
    bike: BikeRow | None = None,
) -> RideRow:
    """Hochgeladene FIT-/GPX-Datei -> verbuchte Fahrt mit Kennzahlen.

    `bike` ist das Rad aus dem Stall (§13), mit dem gefahren wurde: Es bestimmt
    Physik (Crr/CdA, Masse) und ob Watt unterdrückt werden (E-Bike). None nur in
    Alt-Aufrufen/Tests — dann greifen Rennrad-Standardwerte und keine E-Bike-Regel.

    Score wird gegen die FTP inkl. dieser Fahrt gerechnet (beim Onboarding
    gibt es noch keine ältere Schwelle). None, solange keine 5-Min-Anstrengung
    existiert.

    Wirft DuplicateRideError, wenn die Fahrt schon verbucht ist (§15.1),
    und NonCyclingActivityError, wenn es gar keine Radfahrt ist (§3).
    """
    suffix = Path(filename or "").suffix.lower()
    if suffix not in (".gpx", ".fit", ".tcx"):
        raise ValueError(
            f"Nicht unterstütztes Dateiformat: {suffix!r} (erwartet .gpx, .fit oder .tcx)"
        )

    # Stufe 1: identische Datei. Der Hash kostet nichts und braucht kein Parsen —
    # der billigste Abbruch, bevor irgendeine Arbeit anfällt.
    file_hash = hashlib.sha256(data).hexdigest()
    existing_rides = list(user.rides)
    if any(r.file_hash == file_hash for r in existing_rides):
        raise DuplicateRideError("Diese Datei wurde bereits hochgeladen.")

    tmp = tempfile.NamedTemporaryFile(suffix=suffix, delete=False)
    try:
        tmp.write(data)
        tmp.close()
        ride = parse_ride(tmp.name)
    finally:
        Path(tmp.name).unlink(missing_ok=True)

    # Ist das überhaupt eine Radfahrt? Vor allem anderen nach dem Parsen: „das
    # ist kein Radfahren" ist eine grundsätzlichere Aussage als „das kenne ich
    # schon", und der teure OSM-Abgleich wäre für eine Wanderung ohnehin
    # verschwendet. Nebenwirkungen (explored_cells!) dürfen davor nicht
    # passieren — zu Fuß entdecktes Terrain bliebe sonst dauerhaft verbrannt.
    reason = non_cycling_reason(ride)
    if reason is not None:
        raise NonCyclingActivityError(reason)

    # Unmöglich schneller Brutto-Schnitt? Kaputte/fehlskalierte Datei oder ein
    # versehentlich hochgeladener Fahrzeug-Track. Wie die Nicht-Rad-Prüfung VOR
    # dem teuren OSM-Abgleich und vor jeder Nebenwirkung (explored_cells!).
    too_fast = implausible_avg_speed_mps(
        track_distance_m(ride.points), ride.duration.total_seconds()
    )
    if too_fast is not None:
        raise ImplausibleRideError(too_fast * 3.6, MAX_PLAUSIBLE_AVG_SPEED_MPS * 3.6)

    # Stufe 2: dieselbe Fahrt aus anderer Quelle (Komoot-GPX vs. BSC300T-FIT) —
    # andere Bytes, gleiche Startzeit. Vor dem OSM-Abgleich prüfen: der ist auf
    # dem Pi der teuerste Teil (Minuten), und für eine Dublette wäre er umsonst.
    start_time = _naive_utc(ride.start_time)
    if any(r.start_time == start_time for r in existing_rides):
        raise DuplicateRideError(
            "Diese Fahrt ist bereits verbucht (gleiche Startzeit) — "
            "vermutlich dieselbe Ausfahrt aus einer anderen Quelle."
        )

    points = ride.points
    times = [p.time for p in points]

    surfaces = None
    shares: dict[str, float] = {}
    if use_osm:
        try:
            ways = fetch_ways(points, osm_cache_dir)
            surfaces = match_surfaces(points, ways)
            shares = {
                (s.value if s is not None else "unmatched"): round(v, 4)
                for s, v in surface_shares(surfaces).items()
            }
        except (OSError, ValueError) as exc:
            # OSM ist BEST-EFFORT, kein Muss (§21 MLP-Pragmatik). Overpass ist ein
            # geteilter Gratis-Dienst — Timeout, 429/504, Ausfall sind Normalbetrieb
            # (OSError deckt URLError/HTTPError/Timeout ab, ValueError kaputtes JSON).
            # Der Belag-Abgleich ist nice-to-have; ihn scheitern zu lassen darf NICHT
            # die ganze Fahrt kosten. Also ohne surfaces verbuchen — exakt der schon
            # unterstützte use_osm=false-Zustand: GPS-Score, kein Belag, keine
            # Erkundung. Genau der „stille Abriss", den der langsame Pi-Abgleich
            # (plus nginx-/Deploy-Timeout) sonst verursacht (§3: lieber die Fahrt
            # ehrlich ohne Belag als gar keine Fahrt).
            logger.warning("OSM-Abgleich übersprungen (%s): %s", type(exc).__name__, exc)
            surfaces = None
            shares = {}

    # Erkundungs-Quest (§10 Typ 4): neuen Schotter gegen OSM-Untergrund UND die
    # persönliche Historie prüfen. Ohne OSM-Abgleich nicht verifizierbar → None.
    zellen: dict[Cell, float] = {}
    if surfaces is not None:
        # Nur die Zellen DIESER Fahrt — historienfrei. Ob davon etwas neu ist,
        # entscheidet _recompute_new_gravel weiter unten über alle Fahrten
        # hinweg, damit die Reihenfolge des Hochladens nichts mehr ändert (§3).
        zellen = gravel_cells(points, surfaces)
        if zellen:
            # Historie monoton erweitern; JSON speichert Listen, keine Tupel/Sets.
            besucht = {tuple(cell) for cell in (user.explored_cells or [])}
            user.explored_cells = sorted(list(cell) for cell in besucht | set(zellen))

    # Erkundungs-Felder (§10.1, graue Karte): jede vom Track berührte ~1,5-km-
    # Kachel aufdecken. Anders als der Schotter braucht das KEIN OSM (reine
    # GPS-Position) und gilt auch fürs E-Bike — gefahren ist gefahren. Reine
    # Vereinigung, reihenfolgeunabhängig, darum kein Recompute wie bei new_gravel.
    felder = tiles_from_track(points)
    if felder:
        bekannt = {tuple(t) for t in (user.explored_areas or [])}
        user.explored_areas = sorted(list(t) for t in bekannt | felder)

    # Wetter (§11, Achievements): opt-in und best-effort wie der OSM-Abgleich —
    # Open-Meteo ist ein kostenloser Fremddienst, ein Ausfall darf die Fahrt nicht
    # kosten. Ein Ort (Fahrt-Start, auf 0,1° gerundet) + der Datumsbereich genügen;
    # den Track ordnet classify_weather stundenweise ein. Der Wetter-Cache teilt
    # sich das osm_cache_dir (eigene Dateinamen).
    # `hourly` bleibt {} ohne erfolgreichen Abruf — dient unten auch der
    # Windkorrektur (§20): ohne Wetterdaten einfach windstill, nichts erfunden.
    weather_summary: dict = {}
    hourly: Mapping[datetime, HourWeather] = {}
    if use_weather and points:
        try:
            hourly = fetch_weather(
                points[0].latitude_deg,
                points[0].longitude_deg,
                times[0].date(),
                times[-1].date(),
                osm_cache_dir,
            )
            weather_summary = _weather_summary(classify_weather(points, hourly))
        except (OSError, ValueError) as exc:
            logger.warning("Wetterabruf übersprungen (%s): %s", type(exc).__name__, exc)

    # Score-Quelle nach Genauigkeit (§15): Powermeter (misst Watt direkt) >
    # Herzfrequenz (innere Last) > GPS-Physik-Schätzung. Watt braucht es immer
    # für Bestwerte/FTP/Einstufung/Skills — HF liefert nur den besseren
    # LAST-Score, ersetzt aber keine W/kg.
    params = physics_params_for(user, bike)
    if has_usable_power(points):
        watts = recorded_power_w(points)
        score_source = "power"
    else:
        # Windkorrektur (§20) nur für die PHYSIK-Schätzung — ein echter
        # Powermeter misst bereits, was der Wind tatsächlich gekostet/
        # geschenkt hat, keine zweite Korrektur nötig.
        headwind = segment_headwind_mps(points, hourly)
        watts = estimate_ride_power(points, params, surfaces=surfaces, headwind_mps=headwind)
        score_source = "hr" if has_usable_hr(points) else "gps"

    # E-Bike (§6/§8, „gefährlichster Cheese-Vektor"): Die GPS-Physik rechnet
    # ALLE Vortriebsarbeit dem Fahrer zu — beim E-Bike steckt darin der Motor.
    # Solche Watt sind keine Messung der Beine, also dürfen sie weder Bestwerte
    # noch FTP/Einstufung, Score oder Skillpunkte speisen. EHRLICH bleiben sie
    # nur aus zwei Quellen: einem Powermeter (misst die Beine direkt, Motor
    # egal) — dann zählt alles normal — oder der Herzfrequenz (innere Last ist
    # echt, egal wer schiebt) — dann gibt es den hrTSS-Score, aber keine
    # Watt-Kennzahlen. Distanz, Tempo, Höhenmeter und Erkundung bleiben in
    # jedem Fall: gefahren ist gefahren.
    # E-Bike aus der Datei-Angabe ODER dem gewählten Rad (§6/§8/§13): Wer die Fahrt
    # ihrem E-Bike im Stall zuordnet, dessen Motor-Watt zählen nicht als Beinarbeit
    # — auch wenn die Datei selbst nichts sagt (viele Radcomputer schreiben es
    # nicht). So bekommt eine E-Bike-Fahrt keinen erfundenen Rang, während die
    # Fahrten desselben Nutzers auf dem Muskelrad ganz normal Watt tragen.
    ebike = is_ebike_sport(ride.sport) or bool(bike and bike.is_ebike)
    honest_watts = (not ebike) or score_source == "power"

    # Beste 20-Min-HF für die spätere LTHR-Schätzung (§15), sofern HF da ist.
    hr_vals = hr_series(points)
    best_20min_hr = (
        best_effort_w(hr_vals, times, BEST_EFFORT_LONG_WINDOW_S) if hr_vals is not None else None
    )

    # `existing_rides` wurde oben für die Dubletten-Prüfung gelesen — und muss
    # ohnehin VOR dem Anlegen der neuen Zeile stehen, sonst löst der Lazy-Load
    # ein Autoflush mit der noch nicht persistierten Zeile aus.
    row = RideRow(
        user=user,
        bike=bike,
        name=ride.name,
        source_format=ride.source_format or suffix.lstrip("."),
        sport=ride.sport,
        # Tempo-Kennzahlen jetzt rechnen: Die Datei ist gleich weg (unlink im
        # finally), spaeter liesse sich das nicht mehr nachholen.
        moving_time_s=moving_time_s(ride.points),
        top_speed_mps=best_window_speed_mps(ride.points, TOP_SPEED_WINDOW_S),
        # Höhenmeter jetzt festhalten (Datei ist gleich weg): Grundlage der
        # Revier-Ableitung (§9/§12). None statt 0.0, wenn die Fahrt GAR KEINE
        # Höhendaten trägt — „0 hm" wäre sonst als „gemessen flach" gelesen und
        # verzerrte den Median. Eine Fahrt MIT Höhen trägt 0.0, wenn sie wirklich
        # flach war (total_ascent_m überspringt Punkte ohne Höhe intern).
        ascent_m=(
            total_ascent_m(ride.points)
            if any(p.elevation_m is not None for p in ride.points)
            else None
        ),
        file_hash=file_hash,
        score_source=score_source,
        start_time=start_time,
        duration_s=ride.duration.total_seconds(),
        distance_m=track_distance_m(points),
        # E-Bike ohne Powermeter: keine Watt-Bestwerte (Motor-Anteil nicht
        # trennbar). None hält die Fahrt automatisch aus FTP (user_ftp_w) und
        # Aufnahmeprüfung (qualifying_rides) heraus — kein zweiter Filter nötig.
        best_5min_w=(
            best_effort_w(watts, times, BEST_EFFORT_SHORT_WINDOW_S) if honest_watts else None
        ),
        best_20min_w=(
            best_effort_w(watts, times, BEST_EFFORT_LONG_WINDOW_S) if honest_watts else None
        ),
        best_20min_hr=best_20min_hr,
        surface_shares=shares,
        gravel_cells=_cells_to_json(zellen),
        # Vorlaeufig: den echten Wert setzt _recompute_new_gravel unten fuer ALLE
        # Fahrten. None bleibt None, wenn kein OSM-Abgleich lief (nicht
        # verifizierbar -> keine Behauptung, §10).
        new_gravel_m=None if surfaces is None else 0.0,
        weather=weather_summary,
    )

    # Verdichtete Zeitreihe für die Detailansicht (Karte + Kurven, §3) — JETZT,
    # solange die Trackpunkte noch existieren (die Datei ist im finally oben
    # längst gelöscht, später ließe sich das nicht nachholen). Watt nur, wenn
    # sie ehrlich sind (honest_watts): sonst malte die Karte beim E-Bike die
    # Motorleistung als Beinleistung (§8). Über die Beziehung (models.py) wird
    # row.track mit der Fahrt persistiert und gelöscht — kein eigenes add nötig.
    # track_extents() zusätzlich aus den VOLLEN Punkten (nicht der Stride-
    # Verdichtung) — sonst kann die angezeigte Spanne ("Watt 0-X W") einen
    # echten Spitzenwert verschweigen, der zufällig zwischen zwei Stichproben
    # fiel (§3, per echter Fahrt gefunden).
    honest_watts_values = watts if honest_watts else None
    row.track = RideTrackRow(
        data=_track_payload(
            compress_track(points, honest_watts_values),
            track_extents(points, honest_watts_values),
        )
    )

    ftp = user_ftp_w([*existing_rides, row])
    if ftp is not None:
        # HF ersetzt den LAST-Score, wenn keine Power-Messung vorliegt und eine
        # LTHR schätzbar ist. Ohne LTHR (noch keine 20-Min-HF) ehrlich zurück
        # auf die GPS-Schätzung — kein Raten (§15).
        lthr = user_lthr([*existing_rides, row])
        if score_source == "hr" and lthr is not None:
            row.effort_score = hr_tss(points, times, lthr)
            row.intensity_factor = hr_intensity(points, times, lthr)
            row.normalized_power_w = None
        elif honest_watts:
            if score_source == "hr":
                score_source = "gps"
                row.score_source = "gps"
            score = effort_score(watts, times, ftp)  # Watt-Score (Power oder Physik)
            row.normalized_power_w = score.normalized_power_w
            row.intensity_factor = score.intensity_factor
            row.effort_score = score.score
        # else: E-Bike, GPS-only — es gibt keine ehrliche Lastzahl, also keinen
        # Score und keine XP für diese Fahrt. Keine Zahl ist ehrlicher als eine
        # erfundene (§3); mit Brustgurt oder Powermeter gäbe es eine.
        if honest_watts and row.effort_score is not None:
            # Auto-Skilling (§12): der Last-Score fließt dahin, wo die Leistung
            # erbracht wurde (Kletterarbeit/Sprints/Rest) — Anteile aus den Watt.
            shares = skill_shares(points, watts, times, ftp, params.total_mass_kg)
            row.skill_points = {
                tree.value: round(value, 2)
                for tree, value in skill_points(row.effort_score, shares).items()
            }

    # E-Bike ohne Powermeter/HF: kein Watt-/HF-Score, aber echtes Fahren. Statt
    # gar nichts ein ehrlicher AKTIVITÄTS-Score aus der Bewegungszeit (§13 „eigene
    # Liga") — speist Level/XP/Mana/Kampagnen. Die Form-Stufe (Fitness-Rang) bleibt
    # leer; Skillpunkte auch (kein Watt zum Verteilen). Läuft außerhalb des
    # `if ftp is not None`-Blocks, weil ein E-Bike ohne Watt gar keine FTP hat.
    if ebike and row.effort_score is None:
        row.effort_score = ebike_activity_score(row.moving_time_s, row.duration_s)

    # Neuland fuer ALLE Fahrten bestimmen, nicht nur fuer diese: Eine nachge-
    # reichte aeltere Fahrt verschiebt, wer welches Terrain zuerst gesehen hat.
    _recompute_new_gravel(user, [*existing_rides, row])
    return row


def qualifying_rides(rides: Sequence[RideRow]) -> list[RideRow]:
    """Fahrten, die für die Aufnahmeprüfung zählen: mindestens 20 Minuten (§7).

    Die Quest verlangt wörtlich „Runden von je mindestens 20 Minuten", und §7
    stuft über die beste 5-/20-Min-Anstrengung ein. Drei Vier-Minuten-Runden
    ergeben keine 20-Min-Anstrengung und damit keine Kapazitäts-Aussage — sie
    dürfen die Prüfung nicht bestehen.

    `best_20min_w is None` heißt genau das: Die Fahrt war zu kurz für das
    20-Min-Fenster (core/scoring.best_effort_w). Kein zweiter Schwellenwert,
    der auseinanderlaufen könnte.

    Kurze Fahrten werden trotzdem verbucht und bringen XP, sobald eine Schwelle
    bekannt ist — eine 10-Minuten-Runde ist echtes Fahren (§5). Sie zählt nur
    nicht als Prüfungs-Fahrt.
    """
    return [r for r in rides if r.best_20min_w is not None]


def ftp_for_classification(rides: Sequence[RideRow]) -> float | None:
    """FTP für die EINSTUFUNG — None, solange die Aufnahmeprüfung läuft (§7).

    Die eine Stelle, an der die Prüfung „bestanden" entschieden wird: So können
    Spiegel (user_status) und Coach (user_quests) sich nicht widersprechen.

    Getrennt von `user_ftp_w`, weil die FTP zwei Aufgaben hat. Fürs SCORING
    wird sie ab der ersten Fahrt gebraucht — sonst gäbe es keinen Effort-Score
    und damit keine XP, und §5 verlangt die Stolz-Achse ab Fahrt eins. Für die
    EINSTUFUNG dagegen fordert §7 drei Fahrten à 20 Minuten: „konservativ
    einstufen, schnell befördern".
    """
    if len(qualifying_rides(rides)) < ONBOARDING_RIDES:
        return None
    return user_ftp_w(rides)


#: Gesamt-Dauer [s], ab der eine E-Bike-Fahrt für die (dauerbasierte)
#: Aufnahmeprüfung zählt — dieselben 20 Minuten wie die Watt-Prüfung (§7).
_EBIKE_ONBOARDING_MIN_DURATION_S = 20 * 60


def qualifying_ebike_rides(rides: Sequence[RideRow]) -> list[RideRow]:
    """E-Bike-Fahrten, die die Aufnahmeprüfung über die DAUER bestehen (§13).

    E-Bikes haben kein 20-Min-Watt (best_20min_w None) und würden nie über
    qualifying_rides bestehen. Hier zählt stattdessen die **Gesamt-Dauer** der
    Fahrt: ≥20 Min unterwegs — bewusst NICHT die Bewegungszeit, sonst würden
    Ampel-/Kreuzungs-Stopps eine echte >20-Min-Runde unter die Schwelle drücken.
    Damit verhält sich die E-Bike-Aufnahme wie die Muskelrad-Prüfung, deren
    20-Min-Fenster ebenfalls über die verstrichene Zeit läuft (nicht die Bewegung).
    Fallback auf moving_time_s nur, falls die Bruttodauer ausnahmsweise fehlt."""
    return [
        r
        for r in rides
        if (r.duration_s or r.moving_time_s or 0.0) >= _EBIKE_ONBOARDING_MIN_DURATION_S
    ]


def onboarding_done(user: UserRow, rides: Sequence[RideRow]) -> bool:
    """Aufnahmeprüfung bestanden? (§7). Muskelrad: eine Schwelle steht
    (ftp_for_classification). Reiner E-Bike-Stall (§13): drei Fahrten à ≥20 Min —
    ohne Watt gibt es keinen Fitness-Rang, aber die Prüfung darf nicht ewig hängen
    bleiben. Sobald ein Muskelrad im Stall steht, gilt die Watt-Prüfung (die
    E-Bike-Fahrten steuern dann bloß Volumen bei)."""
    if user_is_ebike_only(user):
        return len(qualifying_ebike_rides(rides)) >= ONBOARDING_RIDES
    return ftp_for_classification(rides) is not None


def user_level(user: UserRow) -> int:
    """Aktuelles Charakter-Level (§5) — Grundlage für erspielbare Kosmetik (earned)."""
    rides = list(user.rides)
    return character_progress(_daily_load(rides), user.campaign_bonus_xp or 0.0).level


def user_ftp_w(rides: Sequence[RideRow]) -> float | None:
    """FTP aus den gespeicherten Bestwerten aller Fahrten (§7); None ohne Datenbasis."""
    best_5 = max((r.best_5min_w for r in rides if r.best_5min_w is not None), default=None)
    best_20 = max((r.best_20min_w for r in rides if r.best_20min_w is not None), default=None)
    if best_5 is None and best_20 is None:
        return None
    return estimate_ftp_w(BestEfforts(best_5min_w=best_5, best_20min_w=best_20))


def user_lthr(rides: Sequence[RideRow]) -> float | None:
    """Schwellen-HF [bpm] aus der besten 20-Min-HF aller Fahrten (§15); None ohne HF."""
    best = max((r.best_20min_hr for r in rides if r.best_20min_hr is not None), default=None)
    return estimate_lthr(best) if best is not None else None


def _terrain_profile(rides: Sequence[RideRow]) -> TerrainProfile:
    """Revier aus den Fahrten mit Höhendaten (§9 Gelände-Boss) — eine Quelle für
    Spiegel und Quest. Bestandsfahrten tragen ascent_m=None und fallen in
    classify_terrain heraus; bleibt keine Fahrt mit Höhen, ist das Revier
    unbekannt (terrain None)."""
    return classify_terrain(
        [
            TerrainSample(start_time=r.start_time, ascent_m=r.ascent_m, distance_m=r.distance_m)
            for r in rides
        ]
    )


def availability_of(user: UserRow) -> list[bool]:
    """Wöchentliche Verfügbarkeit als 7 Flags Mo…So (§9).

    Nicht gesetzt (leer/ungültig) → „jeden Tag frei" ([True]*7): Wer nichts
    einträgt, wird nicht eingeschränkt.
    """
    av = user.availability
    if isinstance(av, list) and len(av) == 7:
        return [bool(x) for x in av]
    return [True] * 7


def user_status(user: UserRow, today: date | None = None) -> dict:
    """Beide Achsen (§5) plus Formkurve für den Status-Endpoint:
    Charakter-Level (permanent) und Form-Stufe/Schwelle (lebendig)."""
    today = today or date.today()
    rides = list(user.rides)
    # XP laufen über die ROHE Last: die Stolz-Achse darf durch eine
    # RPE-Nachkalibrierung nie rückwirkend schrumpfen (§5 „sinkt nie").
    # Plus die Kampagnen-Belohnungs-XP (bewusste §5-Ausnahme, nur durch
    # verifiziertes Fahren verdient — siehe models.User.campaign_bonus_xp).
    progress = character_progress(_daily_load(rides), user.campaign_bonus_xp or 0.0)
    calibration = user_calibration(rides)
    terrain = _terrain_profile(rides)
    status: dict = {
        "ride_count": len(rides),
        "ftp_w": None,
        "lthr_bpm": user_lthr(rides),
        "wkg_age_graded": None,
        "form_stufe": None,
        "form_division": None,
        "form_progress": None,
        "fitness": None,
        "fatigue": None,
        "freshness": None,
        "mana": None,
        # Ohne Fahrten keine Bremse: nichts zu erholen (bleibt False, s. u.).
        "recovery_advised": False,
        "level": progress.level,
        "total_xp": progress.total_xp,
        "xp_into_level": progress.xp_into_level,
        "xp_for_next_level": progress.xp_for_next_level,
        "rpe_calibration": calibration,
        # Einschwing-Hinweis (§3/§9): Form (τ=42 d) startet bei 0 — in den
        # ersten Wochen ist das Mana strukturell niedrig, ohne dass der Körper
        # „leer" wäre. Solange die Historie kürzer ist als die Form-Zeitkonstante,
        # sagt der Spiegel dem Nutzer ehrlich, dass sich die Werte noch
        # einschwingen — statt die Zahl zu schönen (Mana-Diagnose 2026-07-17:
        # Coaching-Algorithmus bewusst NICHT angefasst).
        "form_ramp_up": bool(
            rides
            and (today - min(r.start_time.date() for r in rides)).days
            < FITNESS_TIME_CONSTANT_DAYS
        ),
        "skills": _skill_totals(rides),
        "focus": user.focus,
        # Vorschlag statt leerem Formular (§12): wohin die Arbeit bisher floss.
        # Beobachtung, keine Vorschrift — der Nutzer überstimmt sie jederzeit.
        "suggested_focus": _suggested_focus(rides),
        # Revier (§9 Gelände-Boss): der Spiegel zeigt, was er über dich weiß —
        # nicht nur versteckt im Quest-Titel. Der Median-hm/km und die Zahl der
        # zugrunde liegenden Fahrten machen die Ableitung nachprüfbar (§3) und
        # helfen später, die HÜGELIG-Schwelle an echten Bergdaten zu justieren.
        # null = unbekannt (nur Bestandsfahrten ohne Höhendaten).
        "terrain": (terrain.terrain.value if terrain.terrain is not None else None),
        "terrain_median_m_per_km": (
            round(terrain.median_m_per_km, 1) if terrain.median_m_per_km is not None else None
        ),
        "terrain_sample_size": terrain.sample_size,
        "availability": availability_of(user),
        "calendar_connected": bool(user.calendar_ics_url),
        # E-Bike-Explorer (§13): kein Watt-Fitness-Rang, aber echte Progression aus
        # Fahrzeit. Der Spiegel zeigt „Entdecker" statt „noch nicht eingestuft" —
        # aber NUR, wenn der ganze Stall E-Bike ist. Mit einem Muskelrad dabei ist
        # es die normale Liga, die Form-Stufe kommt aus den Muskelrad-Fahrten.
        "is_ebike": user_is_ebike_only(user),
        # Aufnahmeprüfung bestanden? Muskelrad über die Schwelle, E-Bike über die
        # Dauer (3× ≥20 Min) — die eine Wahrheit für Guard und Spiegel.
        "onboarding_done": onboarding_done(user, rides),
    }

    # Die gemessene Schwelle ist ab der ersten Fahrt ehrlich zeigbar — sie ist
    # eine Messung, kein Rang.
    status["ftp_w"] = user_ftp_w(rides)

    # Der RANG dagegen erst nach der Aufnahmeprüfung (§7: die ersten 3 Fahrten).
    ftp = ftp_for_classification(rides)
    if ftp is not None:
        age_years = today.year - user.birth_year
        status["wkg_age_graded"] = graded_wkg(ftp, user.rider_weight_kg, age_years)
        sub = classify_sub_stufe(ftp, user.rider_weight_kg, Sex(user.sex), age_years)
        status["form_stufe"] = sub.stufe.name
        status["form_division"] = sub.division
        status["form_progress"] = round(sub.progress, 4)

    # Coaching-Kennzahlen über die RPE-kalibrierte Last (§8: RPE korrigiert
    # den GPS-Schätzfehler über die Zeit).
    daily_load = _daily_load(rides, calibration)
    if daily_load:
        # `today` mitgeben: sonst zeigt der Spiegel den Stand der LETZTEN Fahrt
        # statt den von heute — nach einer Pause also Ermuedung, die laengst
        # abgeklungen ist (§3 „ehrlicher Spiegel", §5 Detraining).
        snapshot = current_fitness(daily_load, today)
        status["fitness"] = snapshot.fitness
        status["fatigue"] = snapshot.fatigue
        status["freshness"] = snapshot.freshness
        # Die Frische wird nur als Anteil 0..1 gezeigt — roh sagt eine
        # Differenz wie „0,8" niemandem etwas (§9).
        status["mana"] = round(mana_share(snapshot), 4)
        # Zieht die Übertrainings-Bremse (Gate 1) HEUTE an? Dieselbe Wahrheit wie
        # die Quest (recovery_gate_active) — so kommandiert der Spiegel „Rast" nur,
        # wenn die Quest wirklich auf Erholung stellt. In den ersten Wochen (PMC
        # noch am Einschwingen) ist die Bremse dormant: dann zeigt der Balken zwar
        # niedriges Mana, aber der Spiegel befiehlt keine Rast (kein Widerspruch
        # zum angebotenen Boss, §3).
        status["recovery_advised"] = recovery_gate_active(daily_load, today)
    return status


def ride_reward(user: UserRow, ride: RideRow, today: date | None = None) -> dict:
    """Was diese eine Fahrt gebracht/gekostet hat (§8/§9) — für die Belohnungs-Karte.

    Macht den ehrlichen Tradeoff sichtbar, OHNE das Scoring zu ändern: XP = der
    marginale (cap-bewusste) Beitrag dieser Fahrt zur permanenten Achse; Mana =
    Frische VOR vs. NACH der Fahrt (eine harte Fahrt spikt die Ermüdung → Mana
    sinkt). Beide auf denselben Basen wie der Spiegel: XP über die ROHE Last (§5),
    Mana über die RPE-kalibrierte (§8). „Ohne diese Fahrt" = dieselbe Rechnung mit
    aus dem Tag herausgerechnetem Fahrt-Beitrag.
    """
    today = today or date.today()
    rides = list(user.rides)
    rides_without = [r for r in rides if r.id != ride.id]
    bonus = user.campaign_bonus_xp or 0.0

    # XP: rohe Last (§5), marginaler Beitrag — der Tages-Cap (§14) steckt bereits drin.
    xp_with = character_progress(_daily_load(rides), bonus)
    xp_without = character_progress(_daily_load(rides_without), bonus)
    xp_earned = max(0.0, xp_with.total_xp - xp_without.total_xp)

    # Mana: RPE-kalibrierte Last, exakt wie im Spiegel. Frische vor vs. nach.
    load_with = _daily_load(rides, user_calibration(rides))
    load_without = _daily_load(rides_without, user_calibration(rides_without))
    mana_after = mana_share(current_fitness(load_with, today)) if load_with else 1.0
    mana_before = mana_share(current_fitness(load_without, today)) if load_without else 1.0

    effort = ride.effort_score
    return {
        "xp_earned": round(xp_earned, 1),
        "effort_score": round(effort, 1) if effort is not None else None,
        # Das Tages-Limit (§14) hat gebremst: roh hätte die Fahrt mehr gegeben.
        "xp_capped": bool(effort is not None and effort - xp_earned > 0.5),
        "mana_before": round(mana_before, 3),
        "mana_after": round(mana_after, 3),
        "level": xp_with.level,
        "leveled_up": bool(xp_with.level > xp_without.level),
    }


def _location_terrain(location: tuple[float, float], cache_dir: Path) -> Terrain | None:
    """Revier aus dem Höhen-Relief am Ort (§9), best-effort.

    Netzfehler → None: der Aufrufer fällt dann auf die fahrtenbasierte Ableitung
    zurück, statt zu scheitern."""
    try:
        relief = fetch_relief(location[0], location[1], cache_dir)
    except (OSError, ValueError) as exc:
        logger.warning("Orts-Relief übersprungen (%s): %s", type(exc).__name__, exc)
        return None
    return classify_location_terrain(relief)


def _windy_today(location: tuple[float, float], cache_dir: Path, today: date) -> bool:
    """Weht am Ort heute kräftig Wind? (§9, für den Gegenwind-Boss) — best-effort."""
    try:
        forecasts = fetch_forecast(location[0], location[1], 2, cache_dir)
    except (OSError, ValueError) as exc:
        logger.warning("Wind-Check übersprungen (%s): %s", type(exc).__name__, exc)
        return False
    day = next((f for f in forecasts if f.day == today), forecasts[0] if forecasts else None)
    return bool(day and day.windspeed_max_ms is not None and day.windspeed_max_ms >= QUEST_WINDY_DAY_MIN_MS)


# --- Kampagnen (§10 Typ 3) ---------------------------------------------------


def _utcnow_naive() -> datetime:
    """Aktuelle Zeit als naives UTC — passend zu den naiv-UTC-Startzeiten der DB."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _campaign_state_from_json(data: dict | None) -> CampaignState | None:
    if not data:
        return None
    try:
        return CampaignState(
            campaign_id=str(data["campaign_id"]),
            chapter_index=int(data["chapter_index"]),
            chapter_started_at=datetime.fromisoformat(data["chapter_started_at"]),
            xp_granted_chapters=tuple(data.get("xp_granted_chapters", [])),
        )
    except (KeyError, ValueError, TypeError):
        return None


def _campaign_state_to_json(state: CampaignState) -> dict:
    return {
        "campaign_id": state.campaign_id,
        "chapter_index": state.chapter_index,
        "chapter_started_at": state.chapter_started_at.isoformat(),
        "xp_granted_chapters": list(state.xp_granted_chapters),
    }


def _ride_is_hard(ride: RideRow, calibration: float) -> bool:
    """Eine „harte" Fahrt (Bossfight-Kandidat): kalibrierter Effort ≥ Tages-Schwelle."""
    return ride.effort_score is not None and ride.effort_score * calibration >= HARD_DAY_SCORE


def _hard_rides_by_day(rides: Sequence[RideRow], calibration: float) -> dict[date, int]:
    """Anzahl EINZELNER harter Fahrten je Kalendertag (§ Wochen-Bossfight).

    Bewusst je Fahrt, nicht die Tages-Summe: Der Wochen-Bossfight verlangt eine
    einzelne intensive Einheit — drei lockere Fahrten an einem Tag ergeben keinen
    Bossfight (siehe quests.weekly_progress)."""
    counts: dict[date, int] = defaultdict(int)
    for ride in rides:
        if _ride_is_hard(ride, calibration):
            counts[ride.start_time.date()] += 1
    return dict(counts)


def _chapter_stats(
    rides: Sequence[RideRow], since: datetime, calibration: float
) -> ChapterStats:
    """Verdichtete Kennzahlen der Fahrten seit `since` fürs aktuelle Kapitel.

    Grundlagen-Stunden zählen HÖCHSTENS EINE lockere Einheit je Kalendertag (die
    längste): Eine zweite Runde am selben Tag treibt den Kampagnen-Fortschritt
    nicht weiter — Übertrainings-Bremse (§14), bewusst enger als die reine
    Fahrtenzeit. Fitness/Historie sehen die zweite Fahrt weiter ehrlich (der
    Spiegel bleibt vollständig); nur die spielhafte Kampagnen-Gutschrift ist
    auf einen Trainingstag je Tag gedeckelt."""
    ride_count = hard = 0
    dist_m = ascent = 0.0
    best_dist_km = best_asc = best_speed_kmh = 0.0
    base_s_by_day: dict[date, float] = {}
    for r in rides:
        if r.start_time < since:
            continue
        ride_count += 1
        if _ride_is_hard(r, calibration):
            hard += 1
        else:
            day = r.start_time.date()
            base_s_by_day[day] = max(base_s_by_day.get(day, 0.0), r.moving_time_s or 0.0)
        dist_m += r.distance_m
        best_dist_km = max(best_dist_km, r.distance_m / 1000.0)
        if r.ascent_m is not None:
            ascent += r.ascent_m
            best_asc = max(best_asc, r.ascent_m)
        if r.top_speed_mps is not None:
            best_speed_kmh = max(best_speed_kmh, r.top_speed_mps * 3.6)
    return ChapterStats(
        ride_count=ride_count,
        hard_ride_count=hard,
        base_hours=sum(base_s_by_day.values()) / 3600.0,
        total_distance_km=dist_m / 1000.0,
        total_ascent_m=ascent,
        best_single_distance_km=best_dist_km,
        best_single_ascent_m=best_asc,
        best_single_top_speed_kmh=best_speed_kmh,
    )


def _campaign_view(campaign, state: CampaignState, stats: ChapterStats, stufe, now: datetime) -> dict:
    """API-Sicht der aktiven Kampagne: Kapitel, Ziele, Fortschritt (nachprüfbar, §3)."""
    chapter = campaign.chapters[state.chapter_index]
    if chapter.kind is ChapterKind.RECOVERY:
        # Zeitbasiert (§9): das Kapitel schaltet nach RECOVERY_CHAPTER_DAYS weiter,
        # egal ob gefahren oder geruht — Rast lässt sich nicht „erarbeiten". Der
        # Balken zählt deshalb die verstrichenen TAGE der Erholungswoche. Bewusst
        # NICHT „Rasttage": das behauptete sonst, man habe an den Tagen geruht,
        # auch wenn man gefahren ist (§3 ehrlicher Spiegel).
        tage = max(0, (now - state.chapter_started_at).days)
        goals = [{"label": "Erholungswoche", "current": float(tage), "target": float(RECOVERY_CHAPTER_DAYS), "done": tage >= RECOVERY_CHAPTER_DAYS}]
        fraction = min(1.0, tage / RECOVERY_CHAPTER_DAYS)
    elif stufe is None:
        goals, fraction = [], 0.0
    else:
        prog = evaluate_chapter(chapter, stats, stufe)
        goals = [{"label": g.label, "current": g.current, "target": g.target, "done": g.done} for g in prog.items]
        fraction = prog.fraction
    return {
        "campaign_id": campaign.id,
        "title": campaign.title,
        "subtitle": campaign.subtitle,
        "narrative": campaign.narrative,
        "title_reward": campaign.title_reward,
        "focus": campaign.focus.value,
        "chapter_index": state.chapter_index,
        "chapter_count": len(campaign.chapters),
        "chapter_title": chapter.title,
        "chapter_narrative": chapter.narrative,
        "chapter_workout": chapter.workout,
        "chapter_kind": chapter.kind.value,
        "rides_target": chapter.rides_target,
        "hard_rides_target": chapter.hard_rides_target,
        "goals": goals,
        "fraction": fraction,
        # Kurzliste aller Etappen für den Kartenpfad (Titel + Art je Kapitel).
        "chapters": [{"title": c.title, "kind": c.kind.value} for c in campaign.chapters],
    }


def _campaign_view_readonly(
    user: UserRow, stufe, rides: Sequence[RideRow], calibration: float, now: datetime | None = None
) -> dict | None:
    """Aktive Kampagne NUR ansehen, ohne fortzuschreiben/persistieren (ohne
    Session, z. B. in Tests)."""
    state = _campaign_state_from_json(user.active_campaign)
    if state is None:
        return None
    campaign = CAMPAIGNS.get(state.campaign_id)
    if campaign is None:
        return None
    now = now or _utcnow_naive()
    stats = _chapter_stats(rides, state.chapter_started_at, calibration)
    return _campaign_view(campaign, state, stats, stufe, now)


def sync_campaign(
    session,
    user: UserRow,
    stufe,
    rides: Sequence[RideRow],
    calibration: float,
    now: datetime | None = None,
) -> dict | None:
    """Kampagnen-Fortschritt anhand echter Fahrten fortschreiben + Sicht liefern.

    Schaltet höchstens EIN Kapitel je Aufruf weiter, schreibt Belohnungs-XP gut
    (§5-Ausnahme, verifiziert), trägt eine abgeschlossene Kampagne in die Chronik
    ein und leert dann den aktiven Zustand. Ohne aktive/gültige Kampagne → None.
    """
    state = _campaign_state_from_json(user.active_campaign)
    if state is None:
        return None
    campaign = CAMPAIGNS.get(state.campaign_id)
    if campaign is None:  # unbekannte id (z. B. entfernte Kampagne) → sauber leeren
        user.active_campaign = None
        session.commit()
        return None
    now = now or _utcnow_naive()

    # Vor der Einstufung (§7) wird nicht fortgeschrieben — nur angezeigt.
    if stufe is None:
        return _campaign_view(campaign, state, ChapterStats(), stufe, now)

    # Erholungs-Kapitel: ein harter Reiz (Bossfight) BRICHT die Rast — die Woche
    # beginnt an diesem Tag neu, statt stur die Kalendertage weiterzuzählen. Sonst
    # zeigte der Balken „Erholungswoche 6/7", obwohl man mittendrin hart gefahren
    # ist (§3 ehrlicher Spiegel; §9: Rast = KEIN harter Reiz). Lockere/kurze
    # Fahrten (unter HARD_DAY_SCORE) sind aktive Erholung und setzen NICHT zurück.
    chapter = campaign.chapters[state.chapter_index]
    if chapter.kind is ChapterKind.RECOVERY:
        harte_reize = [
            r.start_time
            for r in rides
            if r.start_time >= state.chapter_started_at and _ride_is_hard(r, calibration)
        ]
        if harte_reize:
            neuer_start = max(harte_reize)
            if neuer_start > state.chapter_started_at:
                state = replace(state, chapter_started_at=neuer_start)
                user.active_campaign = _campaign_state_to_json(state)
                session.commit()

    stats = _chapter_stats(rides, state.chapter_started_at, calibration)
    result = step_campaign(campaign, state, stats, stufe, now)

    changed = False
    if result.reward_awarded:
        user.campaign_bonus_xp = (user.campaign_bonus_xp or 0.0) + result.reward_awarded
        changed = True
    if result.gold_awarded:
        user.gold = (user.gold or 0) + result.gold_awarded
        changed = True
    if result.campaign_completed:
        session.add(
            CampaignRecordRow(
                user_id=user.id,
                campaign_id=campaign.id,
                title=result.title_awarded or campaign.title_reward,
                completed_at=now,
            )
        )
        user.active_campaign = None
        session.commit()
        return {
            "campaign_id": campaign.id,
            "just_completed": True,
            "title_reward": campaign.title_reward,
            "title": campaign.title,
        }
    if result.state is not None and result.state != state:
        user.active_campaign = _campaign_state_to_json(result.state)
        changed = True
    if changed:
        session.commit()

    final = result.state or state
    final_stats = _chapter_stats(rides, final.chapter_started_at, calibration)
    return _campaign_view(campaign, final, final_stats, stufe, now)


def start_campaign(session, user: UserRow, campaign_id: str, now: datetime | None = None) -> None:
    """Kampagne starten. Überschreibt eine laufende (Fortschritt verfällt — die
    UI warnt davor); das ist der bewusst gewählte Wechsel-Weg."""
    if campaign_id not in CAMPAIGNS:
        raise ValueError(f"Unbekannte Kampagne: {campaign_id}")
    now = now or _utcnow_naive()
    user.active_campaign = _campaign_state_to_json(CampaignState(campaign_id, 0, now, ()))
    session.commit()


def abandon_campaign(session, user: UserRow) -> None:
    """Kampagne abbrechen — Fortschritt verfällt, kein Chronik-Eintrag."""
    user.active_campaign = None
    session.commit()


def _form_stufe(user: UserRow, rides: Sequence[RideRow], today: date):
    """Aktuelle Form-Stufe (oder None vor der Einstufung, §7)."""
    ftp = ftp_for_classification(rides)
    if ftp is None:
        return None
    return classify_form_stufe(ftp, user.rider_weight_kg, Sex(user.sex), today.year - user.birth_year)


def _recap_rides(rides: Sequence[RideRow], calibration: float) -> list[RecapRide]:
    """DB-Zeilen → das, was der Rückblick-Kern braucht. Der Effort wird
    RPE-kalibriert übergeben, damit die Monats-XP zu der zählt, die der Held
    real gewonnen hat (dieselbe Kalibrierung wie Status/Formkurve)."""
    return [
        RecapRide(
            day=r.start_time.date(),
            distance_m=r.distance_m,
            ascent_m=r.ascent_m,
            moving_time_s=r.moving_time_s,
            effort_score=(r.effort_score * calibration) if r.effort_score is not None else None,
            best_20min_w=r.best_20min_w,
            top_speed_mps=r.top_speed_mps,
        )
        for r in rides
    ]


def user_recap(
    session, user: UserRow, year: int | None = None, month: int | None = None,
    today: date | None = None,
) -> dict:
    """Monats-Rückblick (§11): der Monat in ehrlichen Zahlen, „Wrapped"-Stil.

    Ohne (year, month) der jüngste Monat mit Fahrten; gibt es gar keine Fahrten,
    fällt es auf den laufenden Monat zurück (leerer, aber gültiger Rückblick).
    Jede Antwort trägt die Liste wählbarer Monate mit, damit die UI den Umschalter
    daraus bauen kann — ein Abruf genügt.
    """
    today = today or date.today()
    rides = list(user.rides)
    calibration = user_calibration(rides)
    recap_rides = _recap_rides(rides, calibration)

    available = months_with_rides(recap_rides)
    if year is None or month is None:
        year, month = available[0] if available else (today.year, today.month)

    recap = monthly_recap(recap_rides, year, month)
    start, end = month_bounds(year, month)

    # Meilensteine, die über die reinen Fahrtzahlen hinausgehen (Service-Wissen).
    # Stufe zu MonatsBEGINN vs. -ENDE: nur Fahrten bis dahin, sonst wäre es kein
    # historischer Vergleich. Die Stufe kann None sein (vor der Einstufung, §7).
    before_start = [r for r in rides if r.start_time.date() < start]
    before_end = [r for r in rides if r.start_time.date() < end]
    stufe_start = _form_stufe(user, before_start, start)
    stufe_end = _form_stufe(user, before_end, end)

    new_pois = session.scalar(
        select(func.count())
        .select_from(PoiDiscoveryRow)
        .where(
            PoiDiscoveryRow.user_id == user.id,
            PoiDiscoveryRow.discovered_at >= _naive_utc_start(start),
            PoiDiscoveryRow.discovered_at < _naive_utc_start(end),
        )
    )

    completed_campaigns = [
        rec.title
        for rec in user.campaign_records
        if start <= rec.completed_at.date() < end
    ]

    return {
        "year": year,
        "month": month,
        "has_rides": recap.has_rides,
        "metrics": _recap_metrics_dict(recap.metrics),
        "previous": _recap_metrics_dict(recap.previous),
        "best": {
            "longest_ride_km": recap.best.longest_ride_km,
            "most_ascent_m": recap.best.most_ascent_m,
            "best_20min_w": recap.best.best_20min_w,
            "top_speed_kmh": recap.best.top_speed_kmh,
        },
        "milestones": {
            "stufe_start": stufe_start.name if stufe_start is not None else None,
            "stufe_end": stufe_end.name if stufe_end is not None else None,
            "new_pois": int(new_pois or 0),
            "completed_campaigns": completed_campaigns,
        },
        "available_months": [{"year": y, "month": m} for y, m in available],
    }


def _recap_metrics_dict(m) -> dict:
    return {
        "ride_count": m.ride_count,
        "distance_km": m.distance_km,
        "ascent_m": m.ascent_m,
        "moving_hours": m.moving_hours,
        "xp": m.xp,
    }


def _naive_utc_start(day: date) -> datetime:
    """Tagesbeginn als naives UTC — dieselbe Konvention wie discovered_at."""
    return datetime(day.year, day.month, day.day)


def campaigns_overview(session, user: UserRow, today: date | None = None) -> dict:
    """Katalog + Vorschlag + aktiver Stand + Chronik (für die Kampagnen-Seite)."""
    today = today or date.today()
    rides = list(user.rides)
    calibration = user_calibration(rides)
    stufe = _form_stufe(user, rides, today)
    active = sync_campaign(session, user, stufe, rides, calibration)
    focus = SkillTree(user.focus) if user.focus else None
    terrain = _terrain_profile(rides).terrain
    catalog = [
        {
            "id": c.id,
            "title": c.title,
            "subtitle": c.subtitle,
            "focus": c.focus.value,
            "narrative": c.narrative,
            "title_reward": c.title_reward,
            "chapter_count": len(c.chapters),
        }
        for c in CAMPAIGNS.values()
    ]
    chronik = [
        {"campaign_id": r.campaign_id, "title": r.title, "completed_at": r.completed_at.isoformat()}
        for r in sorted(user.campaign_records, key=lambda r: r.completed_at, reverse=True)
    ]
    return {
        "active": active if active and not active.get("just_completed") else None,
        "suggested_id": suggest_campaign(focus, terrain).id,
        "catalog": catalog,
        "chronik": chronik,
    }


def _quest_to_payload(quest: Quest) -> dict:
    """Quest → JSON-fähiges Dict fürs Einfrieren (db.models.DailyQuest.payload)."""
    return {
        "quest_type": quest.quest_type.value,
        "title": quest.title,
        "narrative": quest.narrative,
        "workout": quest.workout,
        "duration_min": quest.duration_min,
        "intervals": list(quest.intervals) if quest.intervals is not None else None,
        "reason": quest.reason,
        "title_key": quest.title_key,
        "narrative_key": quest.narrative_key,
        "workout_key": quest.workout_key,
        "reason_key": quest.reason_key,
        "params": dict(quest.params),
    }


def _quest_from_payload(payload: dict) -> Quest:
    """Eingefrorenes Dict → Quest (identisch zur ursprünglich erzeugten)."""
    intervals = payload.get("intervals")
    return Quest(
        quest_type=QuestType(payload["quest_type"]),
        title=payload["title"],
        narrative=payload["narrative"],
        workout=payload["workout"],
        duration_min=payload["duration_min"],
        intervals=tuple(intervals) if intervals is not None else None,
        reason=payload["reason"],
        title_key=payload.get("title_key", ""),
        narrative_key=payload.get("narrative_key", ""),
        workout_key=payload.get("workout_key", ""),
        reason_key=payload.get("reason_key", ""),
        params=payload.get("params", {}),
    )


#: „Harte" Quest-Typen (Intervalle/Boss). Nur diese darf die Bereitschafts-Bremse
#: nachträglich herunterstufen (siehe _frozen_daily_quest).
_HARD_QUEST_TYPES = frozenset({QuestType.HILL_BOSS, QuestType.SPRINT_AMBUSH})


def _is_hard_quest(quest: Quest) -> bool:
    return quest.quest_type in _HARD_QUEST_TYPES


def _should_downgrade_frozen(
    stored: Quest, fresh: Quest, rides_today: Sequence[DailyRideFacts]
) -> bool:
    """Darf die Sicherheit die eingefrorene Quest herunterstufen? Nur wenn ein
    HARTER Auftrag steht, die frische Rechnung heute etwas Lockeres ergibt (Rast/
    Grundlage) UND der harte Auftrag noch NICHT erledigt ist. In EINE Richtung."""
    return (
        _is_hard_quest(stored)
        and not _is_hard_quest(fresh)
        and not daily_quest_done(stored, rides_today)
    )


def _frozen_daily_quest(
    session, user_id: int, day: date, fresh: Quest, rides_today: Sequence[DailyRideFacts] = ()
) -> Quest:
    """Die Tages-Quest des Tages festschreiben und zurückgeben (§9 Gedächtnis).

    Beim ERSTEN Abruf eines Tages wird `fresh` gespeichert; jeder weitere Abruf
    desselben Tages liefert exakt diese Quest — auch wenn inzwischen die Kampagne
    weitergesprungen ist oder das Mana gekippt ist. So bleibt eine erledigte
    Einheit den ganzen Tag „erledigt ✓"; Änderungen wirken erst morgen.

    EINE Ausnahme, in EINE Richtung: Sicherheit darf herunterstufen. Steht ein
    HARTER Auftrag (Boss/Intervalle) fest, den die Bereitschaft heute nicht mehr
    hergibt (`fresh` ist locker — Rast oder Grundlage, z. B. nach einem Logik-Deploy
    oder einer auslaugenden Fahrt), wird der stehende Boss durch die lockere Einheit
    ERSETZT und neu festgeschrieben — außer er ist schon erledigt (dann zählt die
    Leistung, §11). Nie umgekehrt: eine lockere Einheit wird nie zum Boss
    hochgestuft (Stabilität), und ein erledigter Boss bleibt stehen.
    """
    row = session.scalar(
        select(DailyQuestRow).where(
            DailyQuestRow.user_id == user_id, DailyQuestRow.quest_date == day
        )
    )
    if row is not None:
        stored = _quest_from_payload(row.payload)
        if _should_downgrade_frozen(stored, fresh, rides_today):
            row.payload = _quest_to_payload(fresh)
            session.commit()
            return fresh
        return stored
    session.add(
        DailyQuestRow(
            user_id=user_id,
            quest_date=day,
            payload=_quest_to_payload(fresh),
            created_at=datetime.now(timezone.utc).replace(tzinfo=None),
        )
    )
    try:
        session.commit()
    except IntegrityError:
        # Zwei fast gleichzeitige Abrufe: der andere war zuerst da — dessen
        # Fassung gilt, unsere verwerfen und die gespeicherte lesen.
        session.rollback()
        row = session.scalar(
            select(DailyQuestRow).where(
                DailyQuestRow.user_id == user_id, DailyQuestRow.quest_date == day
            )
        )
        if row is not None:
            return _quest_from_payload(row.payload)
    return fresh


def _grant_daily_quest_gold(
    session, user: UserRow, day: date, quest: Quest, rides_today: Sequence[DailyRideFacts]
) -> None:
    """Zahlt QUEST_DAILY_GOLD einmalig aus, sobald die eingefrorene Tages-Quest
    erledigt ist (§11 Ausdrucks-Ökonomie). Bewusst getrennt von
    `_frozen_daily_quest`: die bleibt ausschließlich fürs Einfrieren zuständig,
    hier geht es nur um die EINMALIGE Gutschrift (Idempotenz über
    `DailyQuestRow.gold_granted`, s. db/models.py — der Erledigt-Status selbst
    bleibt aus den Fahrten ableitbar, kein zweiter Wahrheitsspeicher)."""
    if not daily_quest_done(quest, rides_today):
        return
    row = session.scalar(
        select(DailyQuestRow).where(
            DailyQuestRow.user_id == user.id, DailyQuestRow.quest_date == day
        )
    )
    if row is None or row.gold_granted:
        return
    user.gold = (user.gold or 0) + QUEST_DAILY_GOLD
    row.gold_granted = True
    session.commit()


def _grant_weekly_quest_gold(session, user: UserRow, today: date) -> None:
    """Zahlt WEEKLY_CONSISTENCY_GOLD einmalig je Kalenderwoche aus, sobald die
    Wochen-Konsistenz-Quest erfüllt ist — NUR außerhalb einer Kampagne: läuft
    eine, zahlt stattdessen deren Kapitel-Abschluss (campaigns.py CHAPTER_GOLD)
    — keine doppelte Vergütung für dieselbe Woche."""
    monday = today - timedelta(days=today.weekday())
    if user.last_weekly_gold_week == monday:
        return
    user.gold = (user.gold or 0) + WEEKLY_CONSISTENCY_GOLD
    user.last_weekly_gold_week = monday
    session.commit()


def user_quests(
    user: UserRow,
    today: date | None = None,
    *,
    location: tuple[float, float] | None = None,
    cache_dir: Path | None = None,
    session=None,
) -> dict:
    """Tages- und Wochen-Quest für den Quest-Endpoint (§9/§10).

    Die Gates entscheiden über die RPE-kalibrierte Last — wer die Fahrten
    härter erlebt, als das GPS-Modell schätzt, bekommt früher Erholung.

    `location` (§9, standortbasiert): der Ort, für den Gelände + Wetter gelten.
    Übergeben = aktueller Standort (GPS, „ich fahre HIER"); sonst der Start der
    jüngsten Fahrt mit Track. So passen sich Boss-Narrative und Wind dem
    Urlaubsort an, während Form/Mana (der Trainingsstand) mit dem Körper reisen.
    Ohne `cache_dir` (Tests, Offline) bleibt alles fahrtenbasiert wie zuvor."""
    today = today or date.today()
    rides = list(user.rides)
    calibration = user_calibration(rides)
    daily_load = _daily_load(rides, calibration)
    focus = SkillTree(user.focus) if user.focus else None

    stufe = None
    ftp = ftp_for_classification(rides)
    if ftp is not None:
        age_years = today.year - user.birth_year
        stufe = classify_form_stufe(ftp, user.rider_weight_kg, Sex(user.sex), age_years)

    # E-Bike-Explorer (§13): kein Watt-Fitness-Rang (form_stufe bleibt None fürs
    # Display), aber nach der dauerbasierten Prüfung echte Quests + Kampagnen —
    # dosiert auf einer neutralen Default-Stufe (WANDERER). Vor der Prüfung None →
    # Aufnahme-Quest wie beim Muskelrad. `quest_stufe` ist rein die Dosier-/Gate-
    # Stufe; der ANGEZEIGTE Rang (status.form_stufe) bleibt davon unberührt.
    ebike = user_is_ebike_only(user)
    if ebike:
        quest_stufe = FormStufe.WANDERER if onboarding_done(user, rides) else None
    else:
        quest_stufe = stufe

    # Kampagne (§10 Typ 3): schaltet anhand echter Fahrten fort (nur mit Session,
    # sonst nur-lesend) und setzt für ihre Dauer den Fokus. Das aktuelle Kapitel
    # liefert später die Wochenziele. Die Gates bleiben unangetastet.
    campaign_view = None
    if session is not None:
        campaign_view = sync_campaign(session, user, quest_stufe, rides, calibration)
    else:
        campaign_view = _campaign_view_readonly(user, quest_stufe, rides, calibration)
    # Die Kampagne setzt Fokus UND Trainingsphase: eine Aufbau-Etappe gibt
    # Grundlage statt Boss, eine Erholungs-Etappe die Rast — echte Periodisierung.
    campaign_base_phase = False
    campaign_rest = False
    if campaign_view and not campaign_view.get("just_completed"):
        focus = SkillTree(campaign_view["focus"])
        kind = campaign_view.get("chapter_kind")
        campaign_base_phase = kind == "build"
        campaign_rest = kind == "recovery"

    # Ort bestimmen: expliziter Standort (GPS) schlägt den letzten Fahrort.
    if location is not None:
        loc, location_source = location, "gps"
    else:
        loc = _last_ride_location(rides)
        location_source = "last_ride" if loc is not None else None

    # Revier verpackt den harten Slot als „am Anstieg" oder „gegen den Wind"
    # (§9 Gelände-Boss). Vorrang hat das ORTS-Relief (weiß sofort am Urlaubsort,
    # ob es Anstiege gibt); scheitert der Abruf, greift die fahrtenbasierte
    # Ableitung. Unbekanntes wird wie flach behandelt.
    terrain: Terrain | None = None
    terrain_source: str | None = None
    if loc is not None and cache_dir is not None:
        terrain = _location_terrain(loc, cache_dir)
        if terrain is not None:
            terrain_source = "location"
    if terrain is None:
        terrain = _terrain_profile(rides).terrain
        terrain_source = "history" if terrain is not None else None

    windy = (
        _windy_today(loc, cache_dir, today)
        if loc is not None and cache_dir is not None
        else False
    )

    # Nur die 20-Min-Fahrten zaehlen fuer die Pruefung — genau das verspricht
    # der Quest-Text (§7).
    quest = daily_quest(
        daily_load,
        today,
        quest_stufe,
        rest_week=campaign_rest,
        focus=focus,
        rides_done=len(qualifying_ebike_rides(rides) if ebike else qualifying_rides(rides)),
        terrain=terrain,
        windy_today=windy,
        base_phase=campaign_base_phase,
        ebike=ebike,
    )
    # Erledigt-Status der Tages-Quest gegen die HEUTIGEN Fahrten (§10 „verifizierbar",
    # §3.4 gesundes Coaching): Ist sie erfüllt, zeigt der Spiegel „erledigt ✓, jetzt
    # ist Ruhe Teil des Plans" statt weiter zur selben Einheit zu drängen. Eine zweite
    # Einheit ändert daran nichts — der Tages-XP-Cap (§14) bremst das Farmen ohnehin.
    # Steht VOR dem Einfrieren, weil das Sicherheits-Downgrade (unten) wissen muss,
    # ob ein festgeschriebener Boss schon erledigt ist.
    rides_today = [
        DailyRideFacts(moving_time_s=r.moving_time_s, is_hard=_ride_is_hard(r, calibration))
        for r in rides
        if r.start_time.date() == today
    ]
    # Tages-Quest einfrieren (§9 Gedächtnis): Nach der Einstufung wird die eben
    # berechnete Quest beim ersten Abruf des Tages festgeschrieben und danach
    # unverändert wiedergegeben — so kippt sie nicht mitten am Tag um (Kampagnen-
    # Sprung, Mana-Wechsel). Die Aufnahmeprüfung (stufe None) bleibt bewusst
    # lebendig: Sie zählt die Prüf-Ritte mit. Ohne Session (nur-lesend) wird nicht
    # eingefroren — der einzige Aufrufer liefert aber ohnehin eine.
    if quest_stufe is not None and session is not None:
        quest = _frozen_daily_quest(session, user.id, today, quest, rides_today)
        _grant_daily_quest_gold(session, user, today, quest, rides_today)
    # Terra incognita erst nach bestandener Aufnahmeprüfung: Wer neu ist,
    # bekommt genau EINEN Auftrag (§7). Zwei Quests am ersten Tag verwässern
    # den Einstieg — entschieden am 16.07.2026 am echten Neu-Account.
    campaign = campaign_view if (campaign_view and not campaign_view.get("just_completed")) else None
    result: dict = {
        "daily": quest,
        "daily_done": daily_quest_done(quest, rides_today),
        "weekly": None,
        "exploration": _exploration_status(user, rides) if quest_stufe is not None else None,
        "context": {
            "terrain": terrain.value if terrain is not None else None,
            "terrain_source": terrain_source,
            "location_source": location_source,
            "windy": windy,
        },
        "campaign": campaign,
    }
    if quest_stufe is not None:
        progress = weekly_progress(daily_load, today, _hard_rides_by_day(rides, calibration))
        # Läuft eine Kampagne, liefert das aktuelle Kapitel die Wochenziele —
        # EIN stimmiger Zielsatz statt zwei konkurrierender.
        if campaign is not None:
            # Kampagnen-Woche: Titel/Erzählung sind Kampagnen-Inhalt. Das Frontend
            # setzt sie aus dem ohnehin mitgelieferten `campaign`-Objekt zusammen
            # (campaign_id + Kapitel-Index) — darum hier keine eigenen i18n-Keys,
            # nur der deutsche Fallback-Text. Gold zahlt hier NICHT der Wochen-
            # Bonus, sondern der Kapitel-Abschluss (campaign_progress/step_campaign).
            result["weekly"] = {
                "title": f"{campaign['title']} — {campaign['chapter_title']}",
                "narrative": campaign["chapter_narrative"],
                "rides_target": campaign["rides_target"],
                "hard_rides_target": 0 if ebike else campaign["hard_rides_target"],
                "rides_done": progress.rides_done,
                "hard_rides_done": progress.hard_rides_done,
            }
        else:
            weekly = weekly_quest(quest_stufe)
            # E-Bike-Explorer (§13): keine Bossfights fordern — mit Motor sind
            # harte Intervalle sinnlos. Das Wochenziel bleibt reines Volumen
            # (Ausfahrten). Muss VOR dem Gold-Check greifen, sonst verlangt die
            # Auszahlung einen Bossfight, den die Anzeige gar nicht fordert.
            if ebike:
                weekly = replace(weekly, hard_rides_target=0)
            result["weekly"] = {
                "title": weekly.title,
                "narrative": weekly.narrative,
                "rides_target": weekly.rides_target,
                "hard_rides_target": weekly.hard_rides_target,
                "rides_done": progress.rides_done,
                "hard_rides_done": progress.hard_rides_done,
                "title_key": weekly.title_key,
                "narrative_key": weekly.narrative_key,
                "params": dict(weekly.params),
            }
            if session is not None and weekly_quest_done(progress, weekly):
                _grant_weekly_quest_gold(session, user, today)
    return result


def _exploration_status(user: UserRow, rides: Sequence[RideRow]) -> dict:
    """Erkundungs-Quest (§10 Typ 4): leistungsunabhängig — additiv neben dem
    Trainings-Slot, NICHT in der 80/20-Gate-Kaskade. Der Fortschritt ist die
    Historie (entdeckte Zellen) plus der Fund der letzten OSM-Fahrt.

    Der Aufrufer entscheidet, OB sie gezeigt wird: während der Aufnahmeprüfung
    (§7) nicht — siehe user_quests."""
    # „Zuletzt" = jüngste Fahrt; die id bricht Gleichstände bei gleichem
    # start_time nach Upload-Reihenfolge (mehrere Fahrten am selben Tag).
    last_new = next(
        (
            r.new_gravel_m
            for r in sorted(rides, key=lambda r: (r.start_time, r.id), reverse=True)
            if r.new_gravel_m is not None
        ),
        None,
    )
    return {
        "quest": exploration_quest(),
        "explored_cell_count": len(user.explored_cells or []),
        "last_new_gravel_m": round(last_new, 1) if last_new is not None else None,
        "completed": bool(last_new is not None and last_new >= EXPLORATION_MIN_NEW_GRAVEL_M),
    }


#: Gültige Tree-Namen der JSON-Spalte `rides.skill_points`.
_SKILL_TREE_NAMES = frozenset(tree.value for tree in SkillTree)


def _skill_totals(rides: Sequence[RideRow]) -> dict[str, float]:
    """Gesamt-Skillpunkte je Tree (§12) — Summe über alle verbuchten Fahrten."""
    totals = {tree.value: 0.0 for tree in SkillTree}
    for ride in rides:
        for tree, value in (ride.skill_points or {}).items():
            if tree in totals:
                totals[tree] += value
    return {tree: round(value, 1) for tree, value in totals.items()}


def _ride_summary(row: RideRow) -> RideSummary:
    """DB-Zeile -> das, was der Verlauf braucht (der Kern kennt kein SQLAlchemy)."""
    return RideSummary(
        day=row.start_time.date(),
        effort_score=row.effort_score,
        distance_m=row.distance_m,
        duration_s=row.duration_s,
        best_20min_w=row.best_20min_w,
        normalized_power_w=row.normalized_power_w,
        moving_time_s=row.moving_time_s,
        top_speed_mps=row.top_speed_mps,
        # Unbekannte Tree-Namen ignorieren: Die JSON-Spalte ist aelter als jede
        # kuenftige Umbenennung, und ein KeyError beim Zeichnen waere absurd.
        skill_points={
            SkillTree(name): value
            for name, value in (row.skill_points or {}).items()
            if name in _SKILL_TREE_NAMES
        },
    )


def user_history(
    user: UserRow, span: HistorySpan, today: date | None = None
) -> dict:
    """Verlaufskurve fuer die Verlaufsansicht (§3/§5)."""
    today = today or date.today()
    since, bucket = span_window(span, today)
    points = build_history(
        [_ride_summary(r) for r in user.rides], bucket, today=today, since=since
    )
    return {
        "span": span.value,
        "bucket": bucket.value,
        "points": [
            {
                "day": p.day,
                "fitness": round(p.fitness, 2),
                "fatigue": round(p.fatigue, 2),
                "mana": round(p.mana, 4),
                "skills": {tree.value: round(v, 1) for tree, v in p.skills.items()},
                "load": round(p.load, 1),
                "distance_m": round(p.distance_m, 1),
                "duration_s": round(p.duration_s, 1),
                "ride_count": p.ride_count,
                "moving_time_s": round(p.moving_time_s, 1),
                "best_20min_w": round(p.best_20min_w, 1) if p.best_20min_w else None,
                "top_speed_mps": (
                    round(p.top_speed_mps, 2) if p.top_speed_mps is not None else None
                ),
                "avg_speed_mps": (
                    round(p.avg_speed_mps, 2) if p.avg_speed_mps is not None else None
                ),
                "normalized_power_w": (
                    round(p.normalized_power_w, 1)
                    if p.normalized_power_w is not None
                    else None
                ),
            }
            for p in points
        ],
    }


def _suggested_focus(rides: Sequence[RideRow]) -> str | None:
    """Fokus-Vorschlag als roher Tree-Name (§12); None ohne verwertbare Fahrten."""
    totals = {SkillTree(name): value for name, value in _skill_totals(rides).items()}
    suggestion = suggested_focus(totals)
    return suggestion.value if suggestion is not None else None


def user_calibration(rides: Sequence[RideRow]) -> float:
    """RPE-Kalibrier-Faktor des Nutzers (§8) aus allen beantworteten Fahrten."""
    pairs = [
        (srpe_score(r.rpe, r.duration_s), r.effort_score)
        for r in rides
        if r.rpe is not None and r.effort_score is not None
    ]
    return calibration_factor(pairs)


def _daily_load(rides: Sequence[RideRow], calibration: float = 1.0) -> dict[date, float]:
    """Effort-Score-Summe je Kalendertag (UTC) — Futter für PMC und Quest-Engine.

    `calibration` skaliert die Last für Coaching-Zwecke; XP-Rechnungen rufen
    ohne Faktor auf (rohe Scores, §5)."""
    daily: dict[date, float] = defaultdict(float)
    for r in rides:
        if r.effort_score is not None:
            daily[r.start_time.date()] += r.effort_score * calibration
    return dict(daily)


# --- POI-Erkundung (§10.1) ---------------------------------------------------
# Kachel-basiertes Nachladen: Ein Kartenausschnitt wird in ein festes Grad-Raster
# zerlegt; jede berührte Kachel wird EINMAL aus Overpass geholt (Platten-Cache in
# fetch_pois) und ihre POIs per osm_ref in die DB dedupliziert. So füllt sich
# „ganz Deutschland" nach und nach, ohne je einen Massen-Import zu fahren.

#: Kantenlänge einer Nachlade-Kachel [Grad] — ~11 km in der Breite. Grob genug,
#: dass ein Kartenausschnitt wenige Kacheln trifft, fein genug, dass eine Kachel
#: eine überschaubare Overpass-Antwort ergibt.
_POI_TILE_DEG = 0.1

#: Deckel gegen Overpass-Sturm: Ist der Ausschnitt so weit rausgezoomt, dass er
#: mehr Kacheln berührt, wird NICHT nachgeladen (nur DB gezeigt). Bei so kleinem
#: Maßstab will man ohnehin keine POI-Flut, und ein Deutschland-Blick löste sonst
#: Hunderte Abfragen aus.
_POI_MAX_TILES_PER_REQUEST = 16


def _poi_tiles(
    south: float, west: float, north: float, east: float
) -> list[tuple[float, float, float, float]]:
    """Alle Raster-Kacheln (Süd, West, Nord, Ost), die den Ausschnitt berühren."""
    lat0 = math.floor(south / _POI_TILE_DEG)
    lat1 = math.floor(north / _POI_TILE_DEG)
    lon0 = math.floor(west / _POI_TILE_DEG)
    lon1 = math.floor(east / _POI_TILE_DEG)
    tiles: list[tuple[float, float, float, float]] = []
    for lat_idx in range(lat0, lat1 + 1):
        for lon_idx in range(lon0, lon1 + 1):
            tiles.append(
                (
                    lat_idx * _POI_TILE_DEG,
                    lon_idx * _POI_TILE_DEG,
                    (lat_idx + 1) * _POI_TILE_DEG,
                    (lon_idx + 1) * _POI_TILE_DEG,
                )
            )
    return tiles


def _seed_pois_from_osm(
    session, tiles: Sequence[tuple[float, float, float, float]], osm_cache_dir: Path
) -> None:
    """Fehlende POIs der Kacheln aus Overpass holen und per osm_ref deduplizieren.

    Best-effort wie der Untergrund-Abgleich (process_upload): Overpass ist ein
    geteilter Gratis-Dienst, ein Timeout/429 darf die Karte nicht sprengen —
    dann zeigt der Ausschnitt eben nur, was schon in der DB liegt.
    """
    for tile in tiles:
        try:
            candidates = fetch_pois(tile, osm_cache_dir)
        except (OSError, ValueError) as exc:
            logger.warning("POI-Overpass übersprungen (%s): %s", type(exc).__name__, exc)
            continue
        if not candidates:
            continue
        refs = [c.osm_ref for c in candidates]
        existing = set(session.scalars(select(PoiRow.osm_ref).where(PoiRow.osm_ref.in_(refs))))
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        for candidate in candidates:
            if candidate.osm_ref in existing:
                continue
            existing.add(candidate.osm_ref)  # gegen Dubletten INNERHALB des Batches
            session.add(
                PoiRow(
                    source="osm",
                    osm_ref=candidate.osm_ref,
                    category=candidate.category,
                    name=candidate.name,
                    latitude_deg=candidate.latitude_deg,
                    longitude_deg=candidate.longitude_deg,
                    created_at=now,
                )
            )
        session.flush()


def pois_in_bbox(
    session,
    user: UserRow,
    south: float,
    west: float,
    north: float,
    east: float,
    osm_cache_dir: Path,
    *,
    seed: bool = True,
) -> tuple[list[PoiRow], set[int]]:
    """POIs im Kartenausschnitt + die Menge der davon schon entdeckten IDs.

    Lädt fehlende Kacheln vorher aus OSM nach (sofern der Ausschnitt nicht zu weit
    rausgezoomt ist). `seed=False` überspringt das — nützlich für Tests und für
    reine DB-Abfragen.
    """
    if seed:
        tiles = _poi_tiles(south, west, north, east)
        if len(tiles) <= _POI_MAX_TILES_PER_REQUEST:
            _seed_pois_from_osm(session, tiles, osm_cache_dir)

    pois = list(
        session.scalars(
            select(PoiRow).where(
                PoiRow.latitude_deg >= south,
                PoiRow.latitude_deg <= north,
                PoiRow.longitude_deg >= west,
                PoiRow.longitude_deg <= east,
            )
        )
    )
    if not pois:
        return [], set()
    discovered = set(
        session.scalars(
            select(PoiDiscoveryRow.poi_id).where(
                PoiDiscoveryRow.user_id == user.id,
                PoiDiscoveryRow.poi_id.in_([p.id for p in pois]),
            )
        )
    )
    return pois, discovered


@dataclass(frozen=True, slots=True)
class DiscoveryOutcome:
    """Ausgang eines Live-Check-ins (§10.1) — vom Service an die Route gereicht."""

    reason: str  # "ok" | "already" | "too_far" | "accuracy_too_poor"
    distance_m: float
    poi: PoiRow
    discovery: PoiDiscoveryRow | None


def discover_poi(
    session,
    user: UserRow,
    poi_id: int,
    player_lat_deg: float,
    player_lon_deg: float,
    accuracy_m: float | None,
    photo_bytes: bytes | None,
    photo_ext: str,
    photos_dir: Path,
) -> DiscoveryOutcome | None:
    """Live-Check-in verbuchen — oder ablehnen, wenn zu weit/zu ungenau.

    Gibt None zurück, wenn es den POI nicht gibt (die Route macht 404 daraus).
    Der Server rechnet den Abstand IMMER selbst (check_presence), nie dem Client
    vertrauend. Ein schon entdeckter POI liefert "already" mit der alten
    Entdeckung — idempotent, kein Fehler (der zweite Besuch bringt bloß nichts).
    """
    poi = session.get(PoiRow, poi_id)
    if poi is None:
        return None

    existing = session.scalar(
        select(PoiDiscoveryRow).where(
            PoiDiscoveryRow.user_id == user.id,
            PoiDiscoveryRow.poi_id == poi_id,
        )
    )

    radius_m = poi.discovery_radius_m if poi.discovery_radius_m is not None else POI_DISCOVERY_RADIUS_M
    check = check_presence(
        player_lat_deg,
        player_lon_deg,
        accuracy_m,
        poi.latitude_deg,
        poi.longitude_deg,
        radius_m=radius_m,
    )

    if existing is not None:
        return DiscoveryOutcome("already", check.distance_m, poi, existing)
    if not check.within:
        return DiscoveryOutcome(check.reason, check.distance_m, poi, None)

    photo_ref: str | None = None
    if photo_bytes:
        photos_dir = Path(photos_dir)
        photos_dir.mkdir(parents=True, exist_ok=True)
        photo_ref = f"{secrets.token_hex(16)}{photo_ext}"
        (photos_dir / photo_ref).write_bytes(photo_bytes)

    discovery = PoiDiscoveryRow(
        user_id=user.id,
        poi_id=poi_id,
        method="live_gps",
        photo_ref=photo_ref,
        captured_latitude_deg=player_lat_deg,
        captured_longitude_deg=player_lon_deg,
        captured_accuracy_m=accuracy_m,
        distance_m=check.distance_m,
        discovered_at=datetime.now(timezone.utc).replace(tzinfo=None),
    )
    session.add(discovery)
    session.flush()
    return DiscoveryOutcome("ok", check.distance_m, poi, discovery)


# --- Achievements (§11) ------------------------------------------------------


def _is_night_ride(row: RideRow) -> bool:
    """Nachtfahrt? Startstunde (naives UTC) >= 22 oder < 5 — grobe, ehrliche Nacht."""
    hour = row.start_time.hour
    return hour >= 22 or hour < 5


def _achievement_stats(session, user: UserRow) -> AchievementStats:
    """Aggregierte Kennzahlen eines Nutzers als Eingabe der Abzeichen-Auswertung."""
    rides = list(user.rides)
    poi_count = (
        session.scalar(
            select(func.count())
            .select_from(PoiDiscoveryRow)
            .where(PoiDiscoveryRow.user_id == user.id)
        )
        or 0
    )

    def wsum(key: str) -> float:
        return sum((r.weather or {}).get(key, 0.0) or 0.0 for r in rides)

    def temp_ride_count(key: str, keep) -> int:
        n = 0
        for r in rides:
            value = (r.weather or {}).get(key)
            if value is not None and keep(value):
                n += 1
        return n

    return AchievementStats(
        total_distance_km=sum(r.distance_m for r in rides) / 1000.0,
        total_ascent_m=sum(r.ascent_m for r in rides if r.ascent_m is not None),
        longest_ride_km=max((r.distance_m for r in rides), default=0.0) / 1000.0,
        rain_km=wsum("rain_m") / 1000.0,
        snow_km=wsum("snow_m") / 1000.0,
        sun_km=wsum("clear_m") / 1000.0,
        cloud_km=wsum("cloud_m") / 1000.0,
        headwind_km=wsum("headwind_m") / 1000.0,
        cold_rides=temp_ride_count("temp_min_c", lambda t: t < 0.0),
        hot_rides=temp_ride_count("temp_max_c", lambda t: t > 30.0),
        explored_fields=len(user.explored_areas or []),
        discovered_pois=int(poi_count),
        new_gravel_km=sum(r.new_gravel_m for r in rides if r.new_gravel_m is not None) / 1000.0,
        night_rides=sum(1 for r in rides if _is_night_ride(r)),
    )


def user_achievements(session, user: UserRow) -> list[dict]:
    """Alle Abzeichen des Nutzers mit erreichter Stufe und Fortschritt (§11)."""
    stats = _achievement_stats(session, user)
    return [
        {
            "id": p.id,
            "name": p.name,
            "description": p.description,
            "group": p.group,
            "unit": p.unit,
            "value": p.value,
            "tier": p.tier,
            "next_threshold": p.next_threshold,
            "progress": p.progress,
            "thresholds": list(p.thresholds),
        }
        for p in evaluate_achievements(stats)
    ]


def campaign_titles(session, user: UserRow) -> list[dict]:
    """Verdiente Kampagnen-Titel, EINE Zeile je Kampagne — gestapelt (§10 Typ 3).

    Anders als die Chronik (eine Zeile je Abschluss) fasst das hier je
    Kampagnen-id zusammen: `count` = wie oft geschafft. Zusammen mit den
    Abzeichen angezeigt, aber bewusst kein AchievementOut — es gibt keine
    Bronze/Silber/Gold-Stufen, nur einen wachsenden Stapel echter Abschlüsse.
    """
    by_campaign: dict[str, list] = {}
    for rec in user.campaign_records:
        by_campaign.setdefault(rec.campaign_id, []).append(rec)

    result = []
    for campaign_id, records in by_campaign.items():
        campaign = CAMPAIGNS.get(campaign_id)
        latest = max(records, key=lambda r: r.completed_at)
        result.append(
            {
                "campaign_id": campaign_id,
                "campaign_title": campaign.title if campaign else latest.title,
                "title_reward": latest.title,
                "count": len(records),
                "last_completed_at": latest.completed_at.isoformat(),
            }
        )
    result.sort(key=lambda r: r["last_completed_at"], reverse=True)
    return result


def backfill_weather(session, user: UserRow, cache_dir: Path) -> dict:
    """Wetter für bestehende Fahrten MIT gespeichertem Track (neu) berechnen (§11).

    Rückwirkend für die Wetter-Achievements: aus dem Track (Zeit + Ort) das
    historische Wetter holen und einordnen — auch für Fahrten, die schon Wetter
    tragen (damit Verbesserungen an der Einordnung greifen). Bestandsfahrten ohne
    Track lassen sich nicht nachbessern und werden übersprungen. Best-effort: ein
    Netzfehler bei einer Fahrt überspringt nur diese (ihr altes Wetter bleibt).
    """
    updated = 0
    skipped = 0
    for ride in user.rides:
        # Bewusst KEIN „hat schon Wetter"-Überspringen: der Knopf berechnet neu,
        # damit Verbesserungen an der Einordnung (z. B. Niederschlags-Schwelle)
        # auch auf bereits verbuchte Fahrten wirken. Der Wetter-Abruf ist
        # platten-gecacht, ein erneuter Lauf kostet also kaum etwas.
        data = ride.track.data if ride.track is not None else None
        lats = (data or {}).get("lat") or []
        lons = (data or {}).get("lon") or []
        if not lats or len(lats) != len(lons):
            skipped += 1  # keine (brauchbare) Route
            continue
        ts = (data or {}).get("t") or [0] * len(lats)
        base = ride.start_time  # naives UTC
        points = [
            TrackPoint(
                time=base + timedelta(seconds=int(ts[i])),
                latitude_deg=lats[i],
                longitude_deg=lons[i],
            )
            for i in range(len(lats))
        ]
        try:
            hourly = fetch_weather(
                points[0].latitude_deg,
                points[0].longitude_deg,
                points[0].time.date(),
                points[-1].time.date(),
                cache_dir,
            )
            ride.weather = _weather_summary(classify_weather(points, hourly))
            updated += 1
        except (OSError, ValueError) as exc:
            logger.warning("Wetter-Backfill übersprungen (%s): %s", type(exc).__name__, exc)
            skipped += 1
    if updated:
        session.commit()
    return {"updated": updated, "skipped": skipped}


def _last_ride_location(rides: Sequence[RideRow]) -> tuple[float, float] | None:
    """Startpunkt der jüngsten Fahrt MIT Track — das „Fahrgebiet" fürs Radwetter."""
    for ride in sorted(rides, key=lambda r: (r.start_time, r.id), reverse=True):
        data = ride.track.data if ride.track is not None else None
        lats = (data or {}).get("lat") or []
        lons = (data or {}).get("lon") or []
        if lats and lons:
            return (lats[0], lons[0])
    return None


def calendar_busy_days(
    user: UserRow, cache_dir: Path, start: date, end: date
) -> set[date]:
    """Belegte Tage aus dem verbundenen Kalender (§9), best-effort.

    Kein Kalender hinterlegt oder Feed gerade nicht abrufbar → leere Menge: die
    Empfehlung fällt dann still auf reines Wetter + Wochentags-Verfügbarkeit
    zurück, statt zu scheitern.
    """
    url = user.calendar_ics_url
    if not url:
        return set()
    try:
        ics = fetch_ics(url, cache_dir)
        return busy_days_from_ics(ics, start, end)
    except (CalendarError, OSError, ValueError) as exc:
        logger.warning("Kalender übersprungen (%s): %s", type(exc).__name__, exc)
        return set()


def connect_calendar(session, user: UserRow, url: str, cache_dir: Path) -> None:
    """ICS-Adresse prüfen und verbinden (§9).

    Wird die Adresse angenommen, muss sie *jetzt* abrufbar und lesbar sein — so
    bekommt der Nutzer sofort „verbunden" oder einen klaren Fehler, statt später
    still zu scheitern. Wirft CalendarError bei unsicherer/unerreichbarer URL.
    """
    ics = fetch_ics(url, cache_dir)  # wirft CalendarError; prüft auch die URL (SSRF)
    today = date.today()
    busy_days_from_ics(ics, today, today + timedelta(days=14))  # muss parsebar sein
    user.calendar_ics_url = url
    session.commit()


def disconnect_calendar(session, user: UserRow) -> None:
    """Kalender trennen (§9): Adresse löschen, Empfehlung ignoriert Termine wieder."""
    user.calendar_ics_url = None
    session.commit()


def weather_forecast(
    session,
    user: UserRow,
    cache_dir: Path,
    days: int = 7,
    location: tuple[float, float] | None = None,
) -> list[dict]:
    """Radwetter der nächsten Tage am Fahrgebiet (§9/§11) — gute/schlechte Tage.

    `location` (§9): expliziter Ort (GPS-Knopf „ich fahre HIER") — so folgt die
    Vorhersage demselben Ort wie die Quests. Ohne ihn der Start der jüngsten
    Fahrt mit Track (kein Standort-Dialog nötig). Ohne beides gibt es (noch) kein
    Fahrgebiet → leere Liste. Best-effort: ein Netzfehler liefert leer, statt die
    Seite zu sprengen. Ist ein Kalender verbunden, markiert `calendar_busy` die
    durch Termine belegten Tage.
    """
    location = location or _last_ride_location(list(user.rides))
    if location is None:
        return []
    try:
        forecasts = fetch_forecast(location[0], location[1], days, cache_dir)
    except (OSError, ValueError) as exc:
        logger.warning("Vorhersage übersprungen (%s): %s", type(exc).__name__, exc)
        return []
    if forecasts:
        busy = calendar_busy_days(user, cache_dir, forecasts[0].day, forecasts[-1].day)
    else:
        busy = set()
    result: list[dict] = []
    for fc in forecasts:
        r = rideability(fc)
        result.append(
            {
                "date": fc.day.isoformat(),
                "weather_code": fc.weather_code,
                "temp_max_c": fc.temperature_max_c,
                "temp_min_c": fc.temperature_min_c,
                "precip_mm": fc.precipitation_mm,
                "wind_max_ms": fc.windspeed_max_ms,
                "score": r.score,
                "rating": r.rating,
                "calendar_busy": fc.day in busy,
            }
        )
    return result


# --- Automatische Quest-Routen (§10.2) ----------------------------------------


def _user_avg_speed_kmh(user: UserRow) -> float | None:
    """Gemessenes Ø-Fahrtempo des Nutzers [km/h] über alle Fahrten, sonst None.

    Netto gerechnet (Strecke / Fahrzeit): die Bruttodauer enthält Pausen und
    verzerrte das Tempo. Ohne verwertbare Fahrt → None (dann greift der
    Intensitäts-Fallback, §10.2)."""
    dist_m = 0.0
    time_s = 0.0
    for r in user.rides:
        t = r.moving_time_s or r.duration_s
        if r.distance_m and t and t > 0:
            dist_m += r.distance_m
            time_s += t
    if time_s <= 0:
        return None
    return (dist_m / time_s) * 3.6


def _poi_route_candidates(
    session,
    user: UserRow,
    lat: float,
    lon: float,
    radius_km: float,
    osm_cache_dir: Path,
) -> list[Candidate]:
    """POIs nahe dem geplanten Schleifen-Ring als Zwischenziele (§10.2).

    Unentdeckte POIs werden bevorzugt (höhere Priorität) — an ihnen vorbeizufahren
    lohnt doppelt (Entdeckung). Kür, kein Muss: fällt der OSM-Abgleich aus, gibt es
    eben keine POI-Kandidaten, die Route entsteht trotzdem — darum defensiv."""
    try:
        dlat = radius_km / 111.0
        dlon = radius_km / (111.0 * max(0.2, math.cos(math.radians(lat))))
        pois, discovered = pois_in_bbox(
            session, user, lat - dlat, lon - dlon, lat + dlat, lon + dlon, osm_cache_dir
        )
        session.commit()
    except Exception:  # noqa: BLE001 — POIs sind Kür, Ausfall darf die Route nicht kosten
        return []
    out: list[Candidate] = []
    for p in pois:
        d_km = haversine_m(lat, lon, p.latitude_deg, p.longitude_deg) / 1000.0
        if d_km > radius_km:
            continue
        priority = poi_candidate_priority(p.id in discovered, p.category)
        out.append(Candidate(p.latitude_deg, p.longitude_deg, priority))
    return out


def suggest_quest_route(
    session,
    user: UserRow,
    *,
    start_lat: float,
    start_lon: float,
    minutes: float | None,
    intensity: str,
    osm_cache_dir: Path,
    brouter_url: str,
    target_km: float | None = None,
) -> dict:
    """Eine Quest-Route ab dem Standort vorschlagen (§10.2).

    Ziel-Distanz auf zwei Wegen: `target_km` direkt (hat Vorrang) ODER aus der
    Dauer (`minutes` × Ø-Tempo, gemessen sonst Fallback). POIs nahe dem Ring
    kommen als Zwischenziele dazu; BRouter macht daraus eine wege-folgende
    Rundtour, die Feinschliff-Schleife trifft die Ziellänge. Rückgabe als Dict
    (Geometrie, Eckdaten, GPX). Wirft ValueError bei ungültiger Ziellänge und
    BrouterError, wenn keine Route zustande kommt (der Endpoint mappt beides)."""
    # Distanz ist intensitäts-UNABHÄNGIG. Die Intensität fließt in die Spiel-
    # Wertung (XP/Mana, §8), nicht in die Streckenlänge — und dient hier nur noch
    # als Label im GPX-Namen. Die direkte km-Vorgabe hat Vorrang vor der Dauer.
    speed = route_speed_kmh(_user_avg_speed_kmh(user))
    if target_km is not None and target_km > 0:
        effective_km = float(target_km)
        label = f"{int(round(effective_km))}km"
    else:
        effective_km = target_distance_km(minutes or 0.0, speed)
        label = f"{int(round(minutes or 0))}min"
    if effective_km <= 0:
        raise ValueError("Keine Ziel-Distanz — gib eine Distanz oder Dauer an.")
    target_km = effective_km

    # POIs EINMAL holen (Netz), für einen großzügigen Radius, der auch ein
    # hochskaliertes Ziel abdeckt. Neuland dagegen ist rein/billig und wird pro
    # Iteration am skalierten Ring neu bestimmt (candidates_fn) — sonst zöge ein
    # fixer Kandidatensatz die Schleife immer auf dieselbe Größe (Feinschliff
    # liefe leer, beobachtet: 62 km → 43 km).
    poi_radius_km = loop_radius_m(target_km * 1.5, 4) / 1000.0 * 1.6 + 0.5
    poi_candidates = _poi_route_candidates(
        session, user, start_lat, start_lon, poi_radius_km, osm_cache_dir
    )
    explored = user.explored_areas or []

    def _candidates_for(t: float) -> list:
        # Neuland-Bias (§10.2): unerkundete Felder nahe dem (skalierten) Ring als
        # Zwischenziele — Neuland hat die höchste Priorität (core/routes), POIs
        # füllen die übrigen Richtungen.
        return [*poi_candidates, *unexplored_terrain_candidates(start_lat, start_lon, t, explored)]

    plan = plan_loop_route(
        start_lat,
        start_lon,
        target_km,
        router=lambda pts: fetch_route(pts, base_url=brouter_url),
        candidates_fn=_candidates_for,
    )
    # Für die Anzeige: Neuland-Felder nahe dem Ziel-Ring (grobe Kennzahl).
    terrain_candidates = unexplored_terrain_candidates(start_lat, start_lon, target_km, explored)
    gpx = to_gpx(plan.coords, f"Saddlequest {label} {intensity}")
    return {
        "coords": plan.coords,
        "length_km": round(plan.length_m / 1000.0, 2),
        "duration_min": round(plan.duration_s / 60.0, 1),
        "target_km": round(target_km, 2),
        "poi_count": len(poi_candidates),
        "unexplored_count": len(terrain_candidates),
        "gpx": gpx,
    }


def route_between(
    *,
    start_lat: float,
    start_lon: float,
    dest_lat: float,
    dest_lon: float,
    brouter_url: str,
    dest_name: str = "",
) -> dict:
    """Wege-folgende Route von Start zu Ziel (Navigation, §10.2).

    Punkt-zu-Punkt kann BRouter direkt — kein Schleifen-Feinschliff nötig. Rückgabe
    als Dict (Geometrie, Eckdaten, GPX). Wirft BrouterError, wenn keine Route
    zustande kommt (z. B. Region nicht geladen)."""
    # Lange Fernziele in kurze Abschnitte teilen (§10.2) — sonst läuft BRouters
    # Suche auf dem Pi ins 60-s-Limit („pass1 timeout") oder meldet „target island".
    waypoints = densify_path([(start_lat, start_lon), (dest_lat, dest_lon)])
    track = fetch_route(waypoints, base_url=brouter_url)
    label = dest_name.strip() or "Ziel"
    gpx = to_gpx(track.coords, f"Saddlequest → {label}")
    return {
        "coords": track.coords,
        "length_km": round(track.length_m / 1000.0, 2),
        "duration_min": round(track.duration_s / 60.0, 1),
        "dest_name": dest_name.strip(),
        "gpx": gpx,
    }


# --- Community: Freundes-Code + Freundschafts-Graph (§20 Social-Layer) --------
# Der erste Community-Baustein. Bewusst privacy-first (§3): Es gibt KEIN
# durchsuchbares Verzeichnis — man findet einander nur über den teilbaren
# Freundes-Code (core/social.py), und Freundschaft ist immer beidseitig gewollt
# (Anfrage → Bestätigung). Die reine Code-Erzeugung liegt im Kern; hier sitzt
# die Graph-Logik (Zustandsmaschine pending → accepted) samt DB.


class FriendCodeInvalidError(Exception):
    """Die Eingabe ist kein Freundes-Code (Format/Alphabet). API -> 422."""


class FriendCodeUnknownError(Exception):
    """Kein Nutzer trägt diesen Code (nie vergeben oder inzwischen rotiert). -> 404."""


class FriendSelfError(Exception):
    """Man kann sich nicht mit dem eigenen Code selbst adden. API -> 400."""


class AlreadyFriendsError(Exception):
    """Die beiden sind bereits befreundet. API -> 409."""


class FriendRequestExistsError(Exception):
    """Es läuft schon eine offene Anfrage in dieselbe Richtung. API -> 409."""


class FriendRequestNotFoundError(Exception):
    """Anfrage/Freundschaft gibt es nicht oder betrifft diesen Nutzer nicht. -> 404."""


def _assign_new_friend_code(session: Session, user: UserRow) -> str:
    """Würfelt einen eindeutigen Code und schreibt ihn dem Nutzer zu (committet).

    Der UNIQUE-Index auf `friend_code` schließt Kollisionen aus; bei einer (extrem
    unwahrscheinlichen) Doppelung wird einfach neu gewürfelt. Nur für die
    Erstvergabe (§20) — der Code ist danach FIX (Entscheidung 23.09.2026, keine
    Rotation mehr).
    """
    for _ in range(10):
        code = generate_friend_code()
        clash = session.scalar(select(UserRow.id).where(UserRow.friend_code == code))
        if clash is None:
            user.friend_code = code
            session.commit()
            return code
    # 31^8 Möglichkeiten gegen eine Handvoll Nutzer — hierher kommt man realistisch nie.
    raise RuntimeError("Konnte keinen eindeutigen Freundes-Code erzeugen.")


def ensure_friend_code(session: Session, user: UserRow) -> str:
    """Der Freundes-Code des Nutzers — beim ersten Abruf lazy erzeugt (§20)."""
    if user.friend_code:
        return user.friend_code
    return _assign_new_friend_code(session, user)


def _friendship_between(session: Session, a_id: int, b_id: int) -> FriendshipRow | None:
    """Die (höchstens eine) Beziehungszeile zwischen zwei Nutzern, egal welche
    Richtung — eine Freundschaft ist ungerichtet, nur die Anfrage hatte eine
    Richtung."""
    return session.scalar(
        select(FriendshipRow).where(
            or_(
                and_(
                    FriendshipRow.requester_id == a_id,
                    FriendshipRow.addressee_id == b_id,
                ),
                and_(
                    FriendshipRow.requester_id == b_id,
                    FriendshipRow.addressee_id == a_id,
                ),
            )
        )
    )


def send_friend_request(
    session: Session, user: UserRow, raw_code: str
) -> tuple[str, FriendshipRow]:
    """Eine Freundschaftsanfrage per Freundes-Code stellen (§20).

    Deutet den Code, findet den Zielnutzer und legt eine offene Anfrage an.
    Zwei freundliche Sonderfälle: Hat der andere MIR schon eine Anfrage
    geschickt, wird sie hier direkt bestätigt (kein Ping-Pong); sind wir schon
    befreundet oder läuft meine Anfrage bereits, sagt das der jeweilige Fehler.

    Rückgabe: ``("accepted", …)`` wenn eine Gegenanfrage sofort bestätigt wurde,
    sonst ``("requested", …)`` für die frisch gestellte Anfrage.
    """
    code = normalize_friend_code(raw_code)
    if code is None:
        raise FriendCodeInvalidError("Das ist kein gültiger Freundes-Code.")
    target = session.scalar(select(UserRow).where(UserRow.friend_code == code))
    if target is None:
        raise FriendCodeUnknownError("Zu diesem Code gibt es niemanden.")
    if target.id == user.id:
        raise FriendSelfError("Mit dem eigenen Code kann man sich nicht selbst hinzufügen.")

    existing = _friendship_between(session, user.id, target.id)
    if existing is not None:
        if existing.status == "accepted":
            raise AlreadyFriendsError("Ihr seid bereits befreundet.")
        # Offen: entweder hat der andere MIR schon geschrieben (dann bestätige ich
        # jetzt), oder meine eigene Anfrage läuft schon.
        if existing.addressee_id == user.id:
            existing.status = "accepted"
            existing.responded_at = _naive_utc(datetime.now(timezone.utc))
            session.commit()
            return ("accepted", existing)
        raise FriendRequestExistsError("Deine Anfrage läuft bereits.")

    friendship = FriendshipRow(
        requester_id=user.id,
        addressee_id=target.id,
        status="pending",
        created_at=_naive_utc(datetime.now(timezone.utc)),
    )
    session.add(friendship)
    session.commit()
    session.refresh(friendship)
    return ("requested", friendship)


def accept_friend_request(
    session: Session, user: UserRow, friendship_id: int
) -> FriendshipRow:
    """Eine EINGEHENDE offene Anfrage bestätigen (§20).

    Nur der Empfänger (addressee) einer noch offenen Anfrage kann sie annehmen;
    alles andere ist aus seiner Sicht „nicht gefunden" (verrät keine fremden
    Anfragen, §15)."""
    friendship = session.get(FriendshipRow, friendship_id)
    if (
        friendship is None
        or friendship.addressee_id != user.id
        or friendship.status != "pending"
    ):
        raise FriendRequestNotFoundError("Anfrage nicht gefunden.")
    friendship.status = "accepted"
    friendship.responded_at = _naive_utc(datetime.now(timezone.utc))
    session.commit()
    return friendship


def remove_friendship(session: Session, user: UserRow, friendship_id: int) -> None:
    """Eine Beziehung entfernen (§20) — deckt drei Fälle mit einer Geste ab:
    eingehende Anfrage ablehnen, eigene Anfrage zurückziehen, Freundschaft
    beenden. Erlaubt nur, wenn der Nutzer selbst beteiligt ist."""
    friendship = session.get(FriendshipRow, friendship_id)
    if friendship is None or user.id not in (
        friendship.requester_id,
        friendship.addressee_id,
    ):
        raise FriendRequestNotFoundError("Beziehung nicht gefunden.")
    session.delete(friendship)
    session.commit()


def list_friends(
    session: Session, user: UserRow
) -> list[tuple[FriendshipRow, UserRow]]:
    """Alle bestätigten Freunde als (Beziehung, der-andere-Nutzer), nach Name
    sortiert. Die Beziehungs-ID braucht die UI zum Entfernen."""
    rows = (
        session.execute(
            select(FriendshipRow).where(
                FriendshipRow.status == "accepted",
                or_(
                    FriendshipRow.requester_id == user.id,
                    FriendshipRow.addressee_id == user.id,
                ),
            )
        )
        .scalars()
        .all()
    )
    pairs = [
        (fr, fr.addressee if fr.requester_id == user.id else fr.requester)
        for fr in rows
    ]
    return sorted(pairs, key=lambda p: (p[1].name or "").lower())


def pending_requests(
    session: Session, user: UserRow
) -> tuple[list[tuple[FriendshipRow, UserRow]], list[tuple[FriendshipRow, UserRow]]]:
    """Offene Anfragen des Nutzers als (eingehend, ausgehend). Eingehend =
    andere warten auf meine Bestätigung; ausgehend = ich warte auf ihre."""
    rows = (
        session.execute(
            select(FriendshipRow).where(
                FriendshipRow.status == "pending",
                or_(
                    FriendshipRow.requester_id == user.id,
                    FriendshipRow.addressee_id == user.id,
                ),
            )
        )
        .scalars()
        .all()
    )
    incoming = [(fr, fr.requester) for fr in rows if fr.addressee_id == user.id]
    outgoing = [(fr, fr.addressee) for fr in rows if fr.requester_id == user.id]
    incoming.sort(key=lambda p: p[0].created_at, reverse=True)
    outgoing.sort(key=lambda p: p[0].created_at, reverse=True)
    return incoming, outgoing


# --- Community Schritt 2: Statistik-Sichtbarkeit + Freund-Statistiken (§20) ----
# Was ein Fahrer seinen bestätigten Freunden zeigt, steuert er selbst — pro
# Kategorie. Sichtbar wird immer nur, was der ANDERE freigegeben hat (nie, was
# der Betrachter sehen will). Die Politik (Kategorien/Default) liegt im Kern; die
# Zahlen kommen aus denselben Rechnungen wie der eigene Spiegel (kein zweiter
# Wahrheitsspeicher, §3).


class FriendStatsForbiddenError(Exception):
    """Statistik eines Nicht-Freundes (oder unbekannten Nutzers) angefragt. -> 404.

    Bewusst „nicht gefunden" statt „verboten": verrät nicht, ob es den Nutzer
    gibt oder ob eine (unbestätigte) Beziehung besteht (§15)."""


def get_stats_visibility(user: UserRow) -> dict[str, bool]:
    """Die eigene Sichtbarkeits-Einstellung, vollständig aufgelöst (§20)."""
    return resolve_stats_visibility(user.stats_visibility)


def set_stats_visibility(
    session: Session, user: UserRow, updates: dict | None
) -> dict[str, bool]:
    """Sichtbarkeit (teil-)aktualisieren und den vollen, aufgelösten Stand geben.

    Nur bekannte Kategorien wirken; gespeichert wird die zusammengeführte Karte,
    damit spätere Default-Änderungen bewusste Entscheidungen nicht überschreiben."""
    clean = sanitize_stats_visibility_update(updates)
    merged = {**(user.stats_visibility or {}), **clean}
    user.stats_visibility = merged
    session.commit()
    return resolve_stats_visibility(merged)


def _are_friends(session: Session, a_id: int, b_id: int) -> bool:
    """Sind die beiden BESTÄTIGT befreundet (§20)?"""
    fr = _friendship_between(session, a_id, b_id)
    return fr is not None and fr.status == "accepted"


def _weekly_activity(rides: Sequence[RideRow], today: date) -> dict:
    """Aktivität der letzten 7 Tage (inkl. heute) + aktuelle Fahr-Serie (§20).

    Fenster = [today-6 … today]. Die Serie zählt aufeinanderfolgende Kalendertage
    mit mindestens einer Fahrt, endend am jüngsten Fahrtag (0, wenn die letzte
    Fahrt länger als „gestern" her ist — sie ist dann nicht mehr aktuell)."""
    window_start = today - timedelta(days=6)
    dist_m = 0.0
    ascent = 0.0
    count = 0
    ride_days: set[date] = set()
    for r in rides:
        day = r.start_time.date()
        ride_days.add(day)
        if window_start <= day <= today:
            dist_m += r.distance_m or 0.0
            ascent += r.ascent_m or 0.0
            count += 1
    # Serie: nur „lebendig", wenn der jüngste Fahrtag heute oder gestern war.
    streak = 0
    if ride_days:
        newest = max(ride_days)
        if (today - newest).days <= 1:
            cursor = newest
            while cursor in ride_days:
                streak += 1
                cursor = cursor - timedelta(days=1)
    return {
        "week_distance_km": round(dist_m / 1000.0, 1),
        "week_ascent_m": round(ascent),
        "week_ride_count": count,
        "streak_days": streak,
    }


def friend_stats(session: Session, viewer: UserRow, target_id: int) -> dict:
    """Die Statistik EINES Freundes — nur die Kategorien, die er freigegeben hat (§20).

    Zwei Riegel: (1) es muss eine BESTÄTIGTE Freundschaft bestehen, sonst
    „nicht gefunden"; (2) es kommen ausschließlich die Kategorien zurück, die der
    ANDERE sichtbar geschaltet hat (seine Einstellung, nicht die des Betrachters).
    Nicht freigegebene Kategorien sind schlicht ``None`` — die UI zeigt sie gar
    nicht. Die Zahlen stammen aus denselben Rechnungen wie der eigene Spiegel."""
    target = session.get(UserRow, target_id)
    if target is None or not _are_friends(session, viewer.id, target.id):
        raise FriendStatsForbiddenError("Statistik nicht verfügbar.")

    vis = resolve_stats_visibility(target.stats_visibility)
    rides = list(target.rides)
    today = date.today()
    result: dict = {
        "id": target.id,
        "name": target.name,
        "profile": None,
        "activity": None,
        "exploration": None,
        "badges": None,
        "capacity": None,
    }

    # Status einmal rechnen (deckt Profil + Kapazität ab) — nur wenn gebraucht.
    status = user_status(target, today) if (vis["profile"] or vis["capacity"]) else None

    if vis["profile"] and status is not None:
        result["profile"] = {
            "level": status["level"],
            "form_stufe": status["form_stufe"],
            "form_division": status["form_division"],
            "focus": status["focus"],
            "is_ebike": status["is_ebike"],
        }
    if vis["activity"]:
        result["activity"] = _weekly_activity(rides, today)
    if vis["exploration"]:
        poi_count = session.scalar(
            select(func.count())
            .select_from(PoiDiscoveryRow)
            .where(PoiDiscoveryRow.user_id == target.id)
        )
        result["exploration"] = {
            "explored_area_count": len(target.explored_areas or []),
            "discovered_poi_count": int(poi_count or 0),
        }
    if vis["badges"]:
        # Die VOLLE Abzeichen-Liste (wie /me/achievements), damit die Profilseite
        # sie 1:1 wie beim eigenen Spiegel rendern kann — alle Abzeichen, mit Stufe
        # und Fortschritt, nicht nur eine Kurzfassung.
        result["badges"] = user_achievements(session, target)
    if vis["capacity"] and status is not None:
        result["capacity"] = {
            "ftp_w": status["ftp_w"],
            "wkg_age_graded": status["wkg_age_graded"],
        }
    return result


# --- Community Schritt 3: geplante gemeinsame Ausfahrten (§20) -----------------
# Treffpunkt + Termin + Zusagen. Zwei Sichtbarkeiten (§3, Privacy): „public" ist
# über die grobe REGION auffindbar, in der ein Sucher gerade ist (nie über die
# exakte Position); „private" ist nur für eingeladene Freunde sichtbar. Einladen
# kann man ausschließlich BESTÄTIGTE Freunde (kein Zuspammen Fremder).

#: Wie lange eine Ausfahrt nach Startbeginn noch „aktuell" bleibt (in Listen und
#: Discovery sichtbar) — eine gerade laufende Tour soll nicht sofort verschwinden.
_RIDE_STALE_AFTER = timedelta(hours=6)

_RIDE_VISIBILITIES = frozenset({"public", "private"})


class PlannedRideNotFoundError(Exception):
    """Ausfahrt gibt es nicht oder der Nutzer darf sie nicht sehen. API -> 404.

    Bewusst „nicht gefunden" auch bei fehlender Berechtigung: eine private
    Ausfahrt soll für Nicht-Eingeladene gar nicht erst als vorhanden erkennbar
    sein (§15, dieselbe Nicht-Verräter-Haltung wie bei /door)."""


class PlannedRideForbiddenError(Exception):
    """Aktion im falschen Zustand (z. B. Organisator will austreten). API -> 409."""


class RideValidationError(Exception):
    """Ungültige Eingabe (Sichtbarkeit, Termin in der Vergangenheit). API -> 422."""


def _ride_cutoff(now: datetime) -> datetime:
    return now - _RIDE_STALE_AFTER


def _participant(
    session: Session, ride_id: int, user_id: int
) -> RideParticipantRow | None:
    return session.scalar(
        select(RideParticipantRow).where(
            RideParticipantRow.planned_ride_id == ride_id,
            RideParticipantRow.user_id == user_id,
        )
    )


def _can_view_ride(session: Session, viewer: UserRow, ride: PlannedRideRow) -> bool:
    """Darf der Nutzer diese Ausfahrt sehen? Öffentliche ja; private nur der
    Organisator und eingeladene/zugesagte Teilnehmer (§20)."""
    if ride.visibility == "public" or ride.organizer_id == viewer.id:
        return True
    return _participant(session, ride.id, viewer.id) is not None


def create_planned_ride(
    session: Session,
    user: UserRow,
    *,
    title: str,
    note: str | None,
    meetup_lat: float,
    meetup_lon: float,
    meetup_name: str,
    start_time: datetime,
    visibility: str,
    distance_km: float | None,
    invite_user_ids: Sequence[int] | None,
    now: datetime | None = None,
) -> PlannedRideRow:
    """Eine geplante Ausfahrt anlegen (§20). Der Treffpunkt bestimmt die grobe
    Regions-Kachel (Discovery-Schlüssel). Eingeladen werden nur BESTÄTIGTE
    Freunde — Fremde werden still übersprungen (Privacy, kein Zuspammen)."""
    if visibility not in _RIDE_VISIBILITIES:
        raise RideValidationError("Ungültige Sichtbarkeit (public/private).")
    now = now or _naive_utc(datetime.now(timezone.utc))
    start = _naive_utc(start_time)
    if start <= now:
        raise RideValidationError("Der Termin muss in der Zukunft liegen.")

    rx, ry = region_of(meetup_lat, meetup_lon)
    ride = PlannedRideRow(
        organizer_id=user.id,
        title=title.strip(),
        note=(note.strip() or None) if note else None,
        meetup_lat=meetup_lat,
        meetup_lon=meetup_lon,
        meetup_name=meetup_name.strip(),
        region_x=rx,
        region_y=ry,
        start_time=start,
        visibility=visibility,
        distance_km=distance_km,
        created_at=now,
    )
    session.add(ride)
    session.flush()  # ride.id für die Einladungs-Zeilen

    for uid in dict.fromkeys(invite_user_ids or []):  # entdoppelt, Reihenfolge egal
        if uid == user.id or not _are_friends(session, user.id, uid):
            continue  # nur bestätigte Freunde, nie sich selbst
        session.add(
            RideParticipantRow(
                planned_ride_id=ride.id, user_id=uid, status="invited", created_at=now
            )
        )
    session.commit()
    session.refresh(ride)
    return ride


def get_viewable_ride(
    session: Session, viewer: UserRow, ride_id: int
) -> PlannedRideRow:
    """Eine Ausfahrt, die der Nutzer sehen darf — sonst „nicht gefunden" (§20)."""
    ride = session.get(PlannedRideRow, ride_id)
    if ride is None or not _can_view_ride(session, viewer, ride):
        raise PlannedRideNotFoundError("Ausfahrt nicht gefunden.")
    return ride


def join_planned_ride(
    session: Session, viewer: UserRow, ride_id: int
) -> PlannedRideRow:
    """Einer Ausfahrt zusagen (§20). Öffentlich: direkt; privat: nur, wenn man
    eingeladen ist (sonst ist sie ohnehin unsichtbar → 404)."""
    ride = get_viewable_ride(session, viewer, ride_id)
    if ride.organizer_id == viewer.id:
        raise PlannedRideForbiddenError("Als Organisator bist du ohnehin dabei.")
    part = _participant(session, ride.id, viewer.id)
    if part is not None and part.status == "joined":
        raise PlannedRideForbiddenError("Du bist bereits zugesagt.")
    if part is not None:  # war "invited" → jetzt Zusage
        part.status = "joined"
    else:  # öffentliche Ausfahrt, erste Zusage
        session.add(
            RideParticipantRow(
                planned_ride_id=ride.id,
                user_id=viewer.id,
                status="joined",
                created_at=_naive_utc(datetime.now(timezone.utc)),
            )
        )
    session.commit()
    return ride


def leave_planned_ride(session: Session, viewer: UserRow, ride_id: int) -> None:
    """Aus einer Ausfahrt austreten oder eine Einladung ablehnen (§20). Der
    Organisator kann nicht austreten — er löscht die Ausfahrt (409)."""
    ride = session.get(PlannedRideRow, ride_id)
    if ride is None:
        raise PlannedRideNotFoundError("Ausfahrt nicht gefunden.")
    if ride.organizer_id == viewer.id:
        raise PlannedRideForbiddenError("Der Organisator kann nicht austreten — lösche die Ausfahrt.")
    part = _participant(session, ride.id, viewer.id)
    if part is None:
        raise PlannedRideNotFoundError("Du nimmst an dieser Ausfahrt nicht teil.")
    session.delete(part)
    session.commit()


def delete_planned_ride(session: Session, viewer: UserRow, ride_id: int) -> None:
    """Eine Ausfahrt absagen/löschen (§20) — nur der Organisator. Sonst 404
    (verrät nicht, ob es sie gibt)."""
    ride = session.get(PlannedRideRow, ride_id)
    if ride is None or ride.organizer_id != viewer.id:
        raise PlannedRideNotFoundError("Ausfahrt nicht gefunden.")
    session.delete(ride)
    session.commit()


def _ride_role(session: Session, viewer: UserRow, ride: PlannedRideRow) -> str:
    """Die Rolle des Betrachters: organizer | joined | invited | none."""
    if ride.organizer_id == viewer.id:
        return "organizer"
    part = _participant(session, ride.id, viewer.id)
    return part.status if part is not None else "none"


def ride_view(session: Session, viewer: UserRow, ride: PlannedRideRow) -> dict:
    """Anzeige-Sicht einer Ausfahrt: Eckdaten + Teilnehmer (Organisator + Zusagen)
    + die Rolle des Betrachters (steuert die Buttons in der UI)."""
    attendees = [{"id": ride.organizer.id, "name": ride.organizer.name}]
    attendees += [
        {"id": p.user.id, "name": p.user.name}
        for p in ride.participants
        if p.status == "joined"
    ]
    invited_count = sum(1 for p in ride.participants if p.status == "invited")
    return {
        "id": ride.id,
        "title": ride.title,
        "note": ride.note,
        "meetup_lat": ride.meetup_lat,
        "meetup_lon": ride.meetup_lon,
        "meetup_name": ride.meetup_name,
        "start_time": ride.start_time,
        "visibility": ride.visibility,
        "distance_km": ride.distance_km,
        "organizer": {"id": ride.organizer.id, "name": ride.organizer.name},
        "attendees": attendees,
        "attendee_count": len(attendees),
        "invited_count": invited_count,
        "my_role": _ride_role(session, viewer, ride),
    }


def my_planned_rides(
    session: Session, viewer: UserRow, now: datetime | None = None
) -> dict:
    """Alle Ausfahrten, an denen ich beteiligt bin (§20): organisiert, zugesagt,
    eingeladen — jeweils nur kommende (bis 6 h nach Start). Nach Startzeit sortiert."""
    now = now or _naive_utc(datetime.now(timezone.utc))
    cutoff = _ride_cutoff(now)

    organizing_rows = (
        session.execute(
            select(PlannedRideRow)
            .where(
                PlannedRideRow.organizer_id == viewer.id,
                PlannedRideRow.start_time >= cutoff,
            )
            .order_by(PlannedRideRow.start_time)
        )
        .scalars()
        .all()
    )
    part_rows = (
        session.execute(
            select(RideParticipantRow, PlannedRideRow)
            .join(PlannedRideRow, RideParticipantRow.planned_ride_id == PlannedRideRow.id)
            .where(
                RideParticipantRow.user_id == viewer.id,
                PlannedRideRow.start_time >= cutoff,
            )
            .order_by(PlannedRideRow.start_time)
        )
        .all()
    )
    joined = [r for part, r in part_rows if part.status == "joined"]
    invited = [r for part, r in part_rows if part.status == "invited"]
    return {
        "organizing": [ride_view(session, viewer, r) for r in organizing_rows],
        "joined": [ride_view(session, viewer, r) for r in joined],
        "invited": [ride_view(session, viewer, r) for r in invited],
    }


def discover_planned_rides(
    session: Session,
    viewer: UserRow,
    lat: float,
    lon: float,
    now: datetime | None = None,
) -> list[dict]:
    """Öffentliche Ausfahrten in der REGION um (lat, lon) (§20). Grob (3×3
    Regions-Kacheln), nie über die exakte Position. Ausfahrten, an denen ich schon
    beteiligt bin, fallen raus (die stehen in „meine")."""
    now = now or _naive_utc(datetime.now(timezone.utc))
    cutoff = _ride_cutoff(now)
    rx, ry = region_of(lat, lon)

    # Die 3×3-Umgebung ist ein zusammenhängendes Rechteck → einfache BETWEEN-Filter
    # decken sie exakt ab (kein Nachfiltern nötig).
    rows = (
        session.execute(
            select(PlannedRideRow)
            .where(
                PlannedRideRow.visibility == "public",
                PlannedRideRow.start_time >= cutoff,
                PlannedRideRow.region_x >= rx - 1,
                PlannedRideRow.region_x <= rx + 1,
                PlannedRideRow.region_y >= ry - 1,
                PlannedRideRow.region_y <= ry + 1,
                PlannedRideRow.organizer_id != viewer.id,
            )
            .order_by(PlannedRideRow.start_time)
        )
        .scalars()
        .all()
    )
    # Schon-beteiligt (zugesagt/eingeladen) rausfiltern.
    mine = {
        pid
        for (pid,) in session.execute(
            select(RideParticipantRow.planned_ride_id).where(
                RideParticipantRow.user_id == viewer.id
            )
        ).all()
    }
    return [ride_view(session, viewer, r) for r in rows if r.id not in mine]
