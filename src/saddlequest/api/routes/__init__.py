"""HTTP-Endpoints der API, nach Bereichen aufgeteilt (18.11.2026).

Vorher stand alles in einer 2.400-Zeilen-Datei `routes.py`. Jetzt hat jeder
Bereich sein eigenes Modul mit eigenem `APIRouter`; hier werden sie zu dem
einen `router` zusammengesteckt, den `create_app()` einbindet.

    common      Sitzung/Cookie, get_current_user, require_admin, Fehlerformat
    mails       Konto-Mails (Bestätigung, Passwort-Reset, Nutzername)
    system      /version
    auth        /auth/*: Registrieren, Login, Passwort-Reset, Konto löschen
    account     /me/... eigenes Konto: Profil, Räder, E-Mail, Passwort, Export
    rides       /me/rides: Upload, Liste, Spur, Belohnung
    explore     Kacheln, POIs, Erkundungs-Felder, Routen, Geocoding
    progress    Status, Verlauf, Quests, Kampagnen, Abzeichen, Wetter
    downloads   APK-Updater und GPX-Export über kurzlebige Links
    community   Freunde, Statistik-Sichtbarkeit, geplante Ausfahrten
    appearance  Aussehen, Kosmetik-Shop, Charakter
    widget      Home-Bildschirm-Widget: /me/widget + öffentlicher Opt-in-Feed
    workshop    Werkstatt: Bauteile, Serviceheft, Wartungs-Quests
    admin       /door (interne Verwaltung)

Die Reihenfolge unten entspricht der früheren Reihenfolge in der Datei: Bei
überlappenden Pfaden (z. B. `/me/planned-rides/discover` vor
`/me/planned-rides/{ride_id}`) gewinnt in FastAPI die zuerst registrierte Route.
Neue Routen ins passende Modul, nicht hierher.

Tests, die etwas ersetzen (monkeypatch), müssen das Modul treffen, das den
Namen BENUTZT — z. B. `routes.mails.send_mail`, nicht `routes.send_mail`.
"""

from fastapi import APIRouter

from . import (
    account,
    admin,
    appearance,
    auth,
    common,
    community,
    downloads,
    explore,
    mails,
    progress,
    rides,
    system,
    widget,
    workshop,
)
from .common import get_current_user, require_admin

router = APIRouter()
for _modul in (system, auth, account, rides, explore, progress, downloads, community, appearance, widget, workshop, admin):
    router.include_router(_modul.router)

__all__ = [
    "router",
    "get_current_user",
    "require_admin",
    "account",
    "admin",
    "appearance",
    "auth",
    "common",
    "community",
    "downloads",
    "explore",
    "mails",
    "progress",
    "rides",
    "system",
    "widget",
    "workshop",
]
