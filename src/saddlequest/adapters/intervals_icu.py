"""intervals.icu-Adapter: die Tagesquest als geplantes Workout in den Kalender.

intervals.icu reicht geplante Workouts an die angeschlossenen Geräte weiter
(offiziell Garmin, Wahoo, Coros, Hammerhead; iGPSPORT/Bryton per Community-
Tool). So erreicht ein Workout auch Radcomputer, die keine Datei importieren
können — Entscheidung des Nutzers 28.12.2026.

Anmeldung mit dem persönlichen API-Schlüssel des Nutzers (intervals.icu →
Einstellungen → Developer Settings): HTTP Basic mit Benutzer ``API_KEY``,
Athlet ``0`` = der Besitzer des Schlüssels. Nur ausgehend, kein Webhook.
Nur diese Datei spricht Netz; die Workout-Beschreibung baut der Kern
(core/workout.to_intervals_text).
"""

from __future__ import annotations

import base64
import json
import urllib.error
import urllib.request
from datetime import date

API_BASE = "https://intervals.icu/api/v1"
_TIMEOUT_S = 15


class IntervalsError(Exception):
    """Fehler bei intervals.icu. ``code``: "auth" (Schlüssel ungültig),
    "unreachable" (Netz/Server) oder "rejected" (Anfrage abgelehnt)."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def _auth_header(api_key: str) -> str:
    raw = f"API_KEY:{api_key}".encode()
    return "Basic " + base64.b64encode(raw).decode("ascii")


def _request(method: str, path: str, api_key: str, body: object | None = None) -> object:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        API_BASE + path,
        data=data,
        method=method,
        headers={
            "Authorization": _auth_header(api_key),
            "Accept": "application/json",
            **({"Content-Type": "application/json"} if data is not None else {}),
            "User-Agent": "SaddleQuest",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=_TIMEOUT_S) as resp:  # noqa: S310 (feste https-URL)
            payload = resp.read()
    except urllib.error.HTTPError as err:
        if err.code in (401, 403):
            raise IntervalsError("auth", "intervals.icu hat den API-Schlüssel abgelehnt.") from err
        raise IntervalsError("rejected", f"intervals.icu antwortet mit HTTP {err.code}.") from err
    except (urllib.error.URLError, TimeoutError, OSError) as err:
        raise IntervalsError("unreachable", "intervals.icu ist gerade nicht erreichbar.") from err
    try:
        return json.loads(payload) if payload else None
    except ValueError as err:
        raise IntervalsError("rejected", "intervals.icu lieferte keine gültige Antwort.") from err


def check_api_key(api_key: str) -> str:
    """Prüft den Schlüssel und gibt den Athletennamen zurück (für „verbunden als …")."""
    athlete = _request("GET", "/athlete/0", api_key)
    if not isinstance(athlete, dict):
        raise IntervalsError("rejected", "intervals.icu lieferte kein Athletenprofil.")
    return str(athlete.get("name") or athlete.get("id") or "")


def push_planned_workout(
    api_key: str, day: date, name: str, description: str, external_id: str
) -> None:
    """Geplantes Rad-Workout für ``day`` anlegen oder ersetzen.

    ``upsert`` mit fester ``external_id`` je Tag: Erneutes Senden (z. B. nach
    einem Quest-Tausch) ersetzt das Workout, statt ein zweites anzulegen."""
    event = {
        "category": "WORKOUT",
        "type": "Ride",
        "start_date_local": f"{day.isoformat()}T00:00:00",
        "name": name,
        "description": description,
        "external_id": external_id,
    }
    _request("POST", "/athlete/0/events/bulk?upsert=true", api_key, [event])
