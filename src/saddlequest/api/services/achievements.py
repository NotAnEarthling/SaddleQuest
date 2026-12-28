"""Achievements / Abzeichen (§11) samt Wetter-Nachtrag.

Teil der Service-Schicht (api/services/, s. dortiges __init__.py)."""

from __future__ import annotations

import logging
from datetime import timedelta
from pathlib import Path

from sqlalchemy import func, select

from ...core.campaigns import (
    CAMPAIGNS,
)
from ...core.achievements import AchievementStats, evaluate as evaluate_achievements
from ...core.models import TrackPoint
from ...core.weather import classify_weather
from ...db.models import PoiDiscovery as PoiDiscoveryRow
from ...db.models import Ride as RideRow
from ...db.models import User as UserRow

from .rides import (
    counted_distance_m,
    _weather_summary,
)
from . import extern

logger = logging.getLogger(__name__)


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
        total_distance_km=sum(counted_distance_m(r) for r in rides) / 1000.0,
        total_ascent_m=sum(r.ascent_m for r in rides if r.ascent_m is not None),
        longest_ride_km=max((counted_distance_m(r) for r in rides), default=0.0) / 1000.0,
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
        maintenance_entries=sum(
            1
            for b in user.bikes
            for c in b.components
            for e in c.events
            if (e.gold_granted or 0) > 0
        ),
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
            hourly = extern.fetch_weather(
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


def cosmetic_context(session, user: UserRow) -> dict:
    """Alles, was `cosmetics.is_owned` über den Nutzer wissen muss (als kwargs):
    gekaufte Teile, Level, erreichte Abzeichen-Stufen und abgeschlossene Kampagnen.
    Die Abzeichen werden nur ausgewertet, wenn der Katalog ein Teil daran knüpft."""
    from ... import cosmetics
    from .progress import user_level

    badges: dict[str, str | None] = {}
    if any(i.unlock_badge for i in cosmetics.CATALOG):
        badges = {p.id: p.tier for p in evaluate_achievements(_achievement_stats(session, user))}
    return {
        "unlocked": set(user.unlocked_cosmetics or []),
        "level": user_level(user),
        "badges": badges,
        "campaigns": len(user.campaign_records),
    }
