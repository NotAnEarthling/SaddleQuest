"""Fahrt-Upload: Parsen, Physik, Gelände/Wetter/Schotter anreichern, speichern.

Teil der Service-Schicht (api/services/, s. dortiges __init__.py)."""

from __future__ import annotations

import hashlib
import logging
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path


from ...core.activity import implausible_avg_speed_mps, is_ebike_sport, non_cycling_reason
from ...core.constants import (
    BEST_EFFORT_LONG_WINDOW_S,
    BEST_EFFORT_SHORT_WINDOW_S,
    CRR_DEFAULTS,
    INDOOR_KM_IN_TOTALS,
    MAX_PLAUSIBLE_AVG_SPEED_MPS,
    Surface,
    TOP_SPEED_WINDOW_S,
)
from ...core.correction import points_from_track, smooth_elevations
from ...core.effort import ebike_activity_score, effort_score
from ...core.exploration import Cell, RideTrace, gravel_cells, new_gravel_by_ride
from ...core.ftp import best_effort_w
from ...core.indoor import indoor_moving_time_s
from ...core.hr import (
    has_usable_hr,
    hr_intensity,
    hr_series,
    hr_tss,
)
from ...core.areas import tiles_from_track
from ...core.parsers import parse_ride
from ...core.physics import estimate_ride_power, track_distance_m
from ...core.sensors import has_usable_power, recorded_power_w
from ...core.skills import skill_points, skill_shares, total_ascent_m
from ...core.speed import best_window_speed_mps, moving_time_s
from ...core.track import TrackExtents, TrackSample, compress_track, track_extents
from ...core.surfaces import match_surfaces, surface_shares
from ...core.weather import HourWeather, RideWeather, classify_weather, segment_headwind_mps
from ...core.zones import zone2_seconds_hr, zone2_seconds_power
from ...db.models import Bike as BikeRow
from ...db.models import Ride as RideRow
from ...db.models import RideTrack as RideTrackRow
from ...db.models import User as UserRow

from .bikes import (
    physics_params_for,
)
from .progress import (
    user_ftp_w,
    user_lthr,
)
from . import extern

logger = logging.getLogger(__name__)


def counted_distance_m(ride: RideRow) -> float:
    """Strecke dieser Fahrt für Summen über mehrere Fahrten (Erfolge, Kampagnen,
    Wochen-km, eigenes Tempo). Indoor-km (virtuell, core/indoor.py) zählen nur
    bei INDOOR_KM_IN_TOTALS — die Fahrt selbst zeigt sie immer."""
    if ride.indoor and not INDOOR_KM_IN_TOTALS:
        return 0.0
    return ride.distance_m or 0.0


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
    Dialekts zu verlassen.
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
    indoor: bool = False,
) -> RideRow:
    """Hochgeladene FIT-/GPX-Datei -> verbuchte Fahrt mit Kennzahlen.

    `bike` ist das Rad aus dem Stall (§13), mit dem gefahren wurde: Es bestimmt
    Physik (Crr/CdA, Masse) und ob Watt unterdrückt werden (E-Bike). None nur in
    Alt-Aufrufen/Tests — dann greifen Rennrad-Standardwerte und keine E-Bike-Regel.

    Score wird gegen die FTP inkl. dieser Fahrt gerechnet (beim Onboarding
    gibt es noch keine ältere Schwelle). None, solange keine 5-Min-Anstrengung
    existiert.

    `indoor`: Der Nutzer sagt „Heimtrainer" (core/indoor.py, Stufe 3). Auch
    ohne den Schalter erkennt der Parser Zwift & Co. und Dateien ganz ohne GPS.
    Eine Indoor-Fahrt zählt fürs Training voll (Watt/Puls sind gemessen), deckt
    aber nichts auf der Karte auf und holt weder OSM noch Wetter.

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
        ride = parse_ride(tmp.name, force_indoor=indoor)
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
    # Indoor: Die Punkte tragen keine Weltposition (core/indoor.py) — die
    # Distanz kommt vom Trainer, nicht aus Koordinaten.
    distance_m = (
        (ride.indoor_distance_m or 0.0) if ride.indoor else track_distance_m(ride.points)
    )
    too_fast = implausible_avg_speed_mps(distance_m, ride.duration.total_seconds())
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

    # Heimtrainer: keine Strecke in der Welt → kein OSM, keine Erkundung, kein
    # Wetter. Virtuelle Koordinaten (Watopia im Pazifik) hat der Parser schon
    # verworfen; hier schaltet ein Flag alle Geo-Schritte auf einmal ab.
    geo = not ride.indoor
    use_osm = use_osm and geo
    use_weather = use_weather and geo

    surfaces = None
    shares: dict[str, float] = {}
    if use_osm:
        try:
            ways = extern.fetch_ways(points, osm_cache_dir)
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
    felder = tiles_from_track(points) if geo else set()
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
            hourly = extern.fetch_weather(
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
    watts: list[float] | None
    if has_usable_power(points):
        watts = recorded_power_w(points)
        score_source = "power"
    elif ride.indoor:
        # Rolle ohne Watt: Die GPS-Physik braucht Steigung und Position, beides
        # gibt es drinnen nicht — eine Watt-Schätzung wäre erfunden (§3). Puls
        # liefert den hrTSS-Score, sonst bleibt der Aktivitäts-Score (unten).
        watts = None
        score_source = "hr" if has_usable_hr(points) else None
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
    honest_watts = watts is not None and ((not ebike) or score_source == "power")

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
        moving_time_s=(
            indoor_moving_time_s(ride.points, moving_time_s(ride.points))
            if ride.indoor
            else moving_time_s(ride.points)
        ),
        # Indoor-Tempo ist gerechnet (virtuelle Steigung, Windschatten) — eine
        # „Höchstgeschwindigkeit" daraus wäre keine (§3).
        top_speed_mps=(
            None if ride.indoor else best_window_speed_mps(ride.points, TOP_SPEED_WINDOW_S)
        ),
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
        distance_m=distance_m,
        indoor=ride.indoor,
        # E-Bike ohne Powermeter: keine Watt-Bestwerte (Motor-Anteil nicht
        # trennbar). None hält die Fahrt automatisch aus FTP (user_ftp_w) und
        # Aufnahmeprüfung (qualifying_rides) heraus — kein zweiter Filter nötig.
        best_5min_w=(
            best_effort_w(watts, times, BEST_EFFORT_SHORT_WINDOW_S)
            if honest_watts and watts is not None
            else None
        ),
        best_20min_w=(
            best_effort_w(watts, times, BEST_EFFORT_LONG_WINDOW_S)
            if honest_watts and watts is not None
            else None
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
    payload = _track_payload(
        compress_track(points, honest_watts_values),
        track_extents(points, honest_watts_values),
    )
    if ride.indoor:
        # Keine Weltposition → keine Karte. Leere Arrays statt Platzhalter-
        # Nullen, damit niemand (Karte, Prognose, Erfolge) 0/0 für einen Ort hält.
        payload["lat"] = []
        payload["lon"] = []
        payload["indoor"] = True
    row.track = RideTrackRow(data=payload)

    ftp = user_ftp_w([*existing_rides, row])
    if ftp is not None:
        # HF ersetzt den LAST-Score, wenn keine Power-Messung vorliegt und eine
        # LTHR schätzbar ist. Ohne LTHR (noch keine 20-Min-HF) ehrlich zurück
        # auf die GPS-Schätzung — kein Raten (§15).
        lthr = user_lthr([*existing_rides, row])
        if score_source == "hr" and lthr is not None:
            row.zone2_s = zone2_seconds_hr(hr_vals or [], times, lthr)
            row.effort_score = hr_tss(points, times, lthr)
            row.intensity_factor = hr_intensity(points, times, lthr)
            row.normalized_power_w = None
        elif honest_watts and watts is not None:
            if score_source == "hr":
                score_source = "gps"
                row.score_source = "gps"
            score = effort_score(watts, times, ftp)  # Watt-Score (Power oder Physik)
            # Zonen nur mit Messdaten (Entscheidung 18.12.2026): Powermeter-Watt
            # gegen die FTP. Die GPS-Physik bleibt für Zonen zu unscharf → None.
            if score_source == "power":
                row.zone2_s = zone2_seconds_power(watts, times, ftp)
            row.normalized_power_w = score.normalized_power_w
            row.intensity_factor = score.intensity_factor
            row.effort_score = score.score
        # else: E-Bike, GPS-only — es gibt keine ehrliche Lastzahl, also keinen
        # Score und keine XP für diese Fahrt. Keine Zahl ist ehrlicher als eine
        # erfundene (§3); mit Brustgurt oder Powermeter gäbe es eine.
        if honest_watts and watts is not None and row.effort_score is not None:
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
    # Dasselbe für die Rolle ohne Watt und ohne verwertbaren Puls: gefahren ist
    # gefahren, aber eine Watt-Zahl gäbe es nur erfunden.
    if (ebike or ride.indoor) and row.effort_score is None:
        row.effort_score = ebike_activity_score(row.moving_time_s, row.duration_s)
        if ride.indoor:
            row.score_source = "time"  # Bewegungszeit, keine Last-Messung

    # Neuland fuer ALLE Fahrten bestimmen, nicht nur fuer diese: Eine nachge-
    # reichte aeltere Fahrt verschiebt, wer welches Terrain zuerst gesehen hat.
    _recompute_new_gravel(user, [*existing_rides, row])
    return row


# --- Nachträgliche Korrektur (Höhe glätten, Fahrt löschen) ----------------------


class NoElevationError(Exception):
    """Die Fahrt hat keine gespeicherte Höhenserie — nichts zu glätten."""


def _weighted_crr_params(params, shares: Mapping[str, float]):
    """Basis-Crr aus den gespeicherten Belag-Anteilen der Fahrt.

    Die Zuordnung Punkt → Belag liegt nach dem Upload nicht mehr vor, nur die
    Anteile (`surface_shares`). Ihr gewichtetes Mittel trifft den Rollwiderstand
    der Fahrt im Ganzen, ohne den OSM-Abgleich (auf dem Pi Minuten) zu
    wiederholen. „unmatched" und Unbekanntes zählen als Asphalt — so wie beim
    Upload (physics_params_for)."""
    total = sum(shares.values())
    if total <= 0:
        return params
    crr = 0.0
    for key, share in shares.items():
        try:
            crr += CRR_DEFAULTS[Surface(key)] * share
        except ValueError:
            crr += params.crr * share
    return replace(params, crr=crr / total)


def recompute_ride_elevation(user: UserRow, ride: RideRow) -> RideRow:
    """Höhe einer gespeicherten Fahrt glätten und, was daran hängt, neu rechnen.

    Ausgangspunkt ist IMMER die Rohhöhe (`ele_raw`, beim ersten Mal aus `ele`
    gesichert) — wiederholtes Drücken glättet also nicht immer weiter, und das
    Original geht nie verloren. Neu gerechnet werden:

    - Höhenmeter (`ascent_m`) und das Höhenprofil im Track;
    - bei reiner GPS-Physik (score_source "gps", kein E-Bike): Watt, Bestwerte,
      Normalized Power, Effort-Score und Skillpunkte — dort steckte die
      Phantom-Steigung drin. Gerechnet auf der verdichteten Serie (auf 1 Hz
      interpoliert, core/correction), weil die Rohdatei weg ist: eine
      Näherung, die der Nutzer ausdrücklich anfordert. Der Wind vom Upload ist
      nicht gespeichert → windstill.
    - Powermeter-/Puls-Fahrten: Der Score hängt nicht an der Höhe (gemessen,
      §15) und bleibt, wie er ist; nur Höhenmeter und Profil ändern sich.

    Wirft NoElevationError ohne gespeicherte Höhenserie.
    """
    track = ride.track
    data = dict(track.data) if track is not None and track.data else {}
    raw = data.get("ele_raw") or data.get("ele")
    if not raw or all(e is None for e in raw):
        raise NoElevationError("Diese Fahrt hat keine gespeicherten Höhendaten.")

    data["ele_raw"] = list(raw)
    smoothed = smooth_elevations(data["lat"], data["lon"], raw)
    data["ele"] = smoothed
    data["ele_corrected"] = True
    ranges = dict(data.get("ranges") or {})
    present = [e for e in smoothed if e is not None]
    ranges["ele"] = [min(present), max(present)]

    start = ride.start_time.replace(tzinfo=timezone.utc)
    points, anchor = points_from_track(data, start)
    ride.ascent_m = total_ascent_m(points)

    if ride.score_source == "gps" and not ride.is_ebike:
        times = [p.time for p in points]
        params = _weighted_crr_params(physics_params_for(user, ride.bike), ride.surface_shares or {})
        watts = estimate_ride_power(points, params)
        ride.best_5min_w = best_effort_w(watts, times, BEST_EFFORT_SHORT_WINDOW_S)
        ride.best_20min_w = best_effort_w(watts, times, BEST_EFFORT_LONG_WINDOW_S)
        if "power" in data:
            data["power"] = [round(watts[i]) for i in anchor]
            ranges["power"] = [min(watts), max(watts)]
        ftp = user_ftp_w(list(user.rides))
        if ftp is not None:
            score = effort_score(watts, times, ftp)
            ride.normalized_power_w = score.normalized_power_w
            ride.intensity_factor = score.intensity_factor
            ride.effort_score = score.score
            if score.score is not None:
                shares = skill_shares(points, watts, times, ftp, params.total_mass_kg)
                ride.skill_points = {
                    tree.value: round(value, 2)
                    for tree, value in skill_points(score.score, shares).items()
                }

    data["ranges"] = ranges
    # Neues dict zuweisen: Die JSON-Spalte erkennt In-place-Änderungen nicht.
    track.data = data
    return ride


def delete_ride(user: UserRow, ride: RideRow) -> None:
    """Fahrt aus der Wertung nehmen: abgeleitete Werte der übrigen Fahrten
    nachziehen. Das eigentliche session.delete + der Verweis von POI-Funden
    macht die Route (DB-Sitzung).

    Was bleibt, bewusst: aufgedeckte Karte (explored_areas/explored_cells) und
    schon ausgezahltes Gold — beides ist ein monotones Ledger, kein Abbild der
    Fahrten (§10/§9). Alles andere (XP, Level, Form, Mana, Quests, Bestwerte)
    rechnet die App ohnehin jedes Mal aus den vorhandenen Fahrten."""
    remaining = [r for r in user.rides if r.id != ride.id]
    _recompute_new_gravel(user, remaining)
