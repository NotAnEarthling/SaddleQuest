"""Service-Schicht: verdrahtet API/DB mit dem reinen Kern — nach Bereichen getrennt.

Die Routen rufen weiterhin ``services.<name>`` — dieses Paket re-exportiert dafür
alle Namen seiner Module. Die eigentliche Logik liegt in:

- ``extern``        — alle Netzwerk-Adapter (BRouter, Overpass, Wetter, Relief,
  Kalender) an EINER Stelle. Tests patchen ``services.extern.fetch_*``.
- ``bikes``         — Räder (Stall) und Physik-Parameter je Fahrt
- ``rides``         — Fahrt-Upload: parsen, anreichern, speichern
- ``progress``      — Level, FTP/LTHR, Aufnahmeprüfung, Belohnung
- ``campaigns``     — Kampagnen / Story-Bögen und Rückblick
- ``quests``        — Tages- und Wochen-Quests
- ``history``       — Verlauf, Skill-Summen, Kalibrierung, Trainingslast
- ``pois``          — POI-Erkundung (Tests patchen ``services.pois.pois_in_bbox``)
- ``achievements``  — Achievements samt Wetter-Nachtrag
- ``forecast``      — Kalender-Anbindung und Wettervorhersage
- ``routing``       — automatische Quest-Routen und Routen zu einem Ziel
- ``friends``       — Freundes-Code, Freundschaften, Sichtbarkeit
- ``planned_rides`` — geplante Ausfahrten
- ``widget``        — öffentlicher Opt-in-Feed fürs Home-Bildschirm-Widget
- ``maintenance``   — Werkstatt: Bauteile, Serviceheft, Wartungs-Quests
- ``workouts``      — Tagesquest als FIT-/ZWO-Workout fürs Radgerät

Wichtig für ``monkeypatch``: einen Namen dort ersetzen, wo er BENUTZT wird —
also im Untermodul (z. B. ``services.extern.fetch_route``), nicht hier im Paket.
"""

from . import extern  # noqa: F401

from .bikes import (  # noqa: F401
    physics_params_for,
    active_bikes,
    default_bike,
    resolve_upload_bike,
    user_is_ebike_only,
    BikeNotFoundError,
    LastBikeError,
    _BIKE_TYPE_NAMES,
    default_bike_name,
    _owned_bike,
    _make_sole_default,
    add_bike,
    update_bike,
    archive_bike,
)

from .history import (  # noqa: F401
    _exploration_status,
    _SKILL_TREE_NAMES,
    _skill_totals,
    _ride_summary,
    user_history,
    _suggested_focus,
    user_calibration,
    _daily_load,
)

from .progress import (  # noqa: F401
    qualifying_rides,
    ftp_for_classification,
    _EBIKE_ONBOARDING_MIN_DURATION_S,
    qualifying_ebike_rides,
    onboarding_done,
    user_level,
    user_ftp_w,
    user_lthr,
    _terrain_profile,
    availability_of,
    user_status,
    ride_reward,
    _location_terrain,
    _windy_today,
)

from .rides import (  # noqa: F401
    _cells_to_json,
    _cells_from_json,
    _track_payload,
    _weather_summary,
    _recompute_new_gravel,
    _naive_utc,
    DuplicateRideError,
    NonCyclingActivityError,
    ImplausibleRideError,
    NoElevationError,
    delete_ride,
    process_upload,
    recompute_ride_elevation,
)

from .forecast import (  # noqa: F401
    _last_ride_location,
    calendar_busy_days,
    connect_calendar,
    disconnect_calendar,
    weather_forecast,
)

from .campaigns import (  # noqa: F401
    _utcnow_naive,
    _campaign_state_from_json,
    _campaign_state_to_json,
    _ride_is_hard,
    _hard_rides_by_day,
    _chapter_stats,
    _campaign_view,
    _campaign_view_readonly,
    sync_campaign,
    start_campaign,
    abandon_campaign,
    _form_stufe,
    _recap_rides,
    user_recap,
    _recap_metrics_dict,
    _naive_utc_start,
    campaigns_overview,
)

from .quests import (  # noqa: F401
    _quest_to_payload,
    _quest_from_payload,
    _HARD_QUEST_TYPES,
    _is_hard_quest,
    _should_downgrade_frozen,
    _frozen_daily_quest,
    _grant_daily_quest_gold,
    _grant_weekly_quest_gold,
    SwapError,
    swap_daily_quest,
    user_quests,
)

from .pois import (  # noqa: F401
    _POI_TILE_DEG,
    _POI_MAX_TILES_PER_REQUEST,
    _poi_tiles,
    _seed_pois_from_osm,
    pois_in_bbox,
    DiscoveryOutcome,
    discover_poi,
)

from .achievements import (  # noqa: F401
    _is_night_ride,
    _achievement_stats,
    user_achievements,
    cosmetic_context,
    campaign_titles,
    backfill_weather,
)

from .routing import (  # noqa: F401
    _user_avg_speed_kmh,
    _poi_route_candidates,
    suggest_quest_route,
    route_between,
)

from .friends import (  # noqa: F401
    FriendCodeInvalidError,
    FriendCodeUnknownError,
    FriendSelfError,
    AlreadyFriendsError,
    FriendRequestExistsError,
    FriendRequestNotFoundError,
    _assign_new_friend_code,
    ensure_friend_code,
    _friendship_between,
    send_friend_request,
    accept_friend_request,
    remove_friendship,
    list_friends,
    pending_requests,
    FriendStatsForbiddenError,
    get_stats_visibility,
    set_stats_visibility,
    _are_friends,
    _weekly_activity,
    friend_stats,
)

from .planned_rides import (  # noqa: F401
    _RIDE_STALE_AFTER,
    _RIDE_VISIBILITIES,
    PlannedRideNotFoundError,
    PlannedRideForbiddenError,
    RideValidationError,
    _ride_cutoff,
    _participant,
    _can_view_ride,
    create_planned_ride,
    get_viewable_ride,
    join_planned_ride,
    leave_planned_ride,
    delete_planned_ride,
    _ride_role,
    ride_view,
    my_planned_rides,
    discover_planned_rides,
)

from .widget import (  # noqa: F401
    PORTRAIT_MAX_BYTES,
    check_portrait_png,
    clear_widget_cache,
    find_public_user,
    save_portrait,
    widget_feed,
)

from .workouts import (  # noqa: F401
    WorkoutExportError,
    WorkoutFile,
    connect_intervals,
    disconnect_intervals,
    export_daily_workout,
    push_daily_workout_to_intervals,
    workout_export_info,
    workout_targets,
)

from .maintenance import (  # noqa: F401
    ComponentNotFoundError,
    EventNotFoundError,
    UndoExpiredError,
    InvalidTaskError,
    ensure_components,
    bike_workshop,
    due_overview,
    log_event,
    undo_event,
    update_component,
    add_custom_component,
    setup_bike,
    ride_wear,
    reminders as workshop_reminders,
    reminder_lang,
    set_reminders as set_workshop_reminders,
    set_chain_lube,
)
