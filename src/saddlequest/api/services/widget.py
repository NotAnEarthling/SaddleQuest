"""Home-Bildschirm-Widget (17.12.2026): ein schmaler, öffentlicher Opt-in-Feed.

Ein Widget auf dem Handy kann sich nicht anmelden und soll weder Passwort noch
Sitzungs-Token tragen. Darum gibt es einen bewusst eingeschalteten Feed
(``User.widget_public``) unter dem Nutzernamen, der NUR zeigt, was das Widget
braucht: Level, die aktuellen Quests und das Avatar-Porträt. Keine Orte, keine
Watt, keine Gesundheitswerte (Gewicht, HF, Mana/Frische).

Der Feed rechnet die Quests rein lesend (kein Einfrieren, kein Gold — das bleibt
der App) und ohne Netz-Abrufe (kein Wetter/Relief): Ein öffentlicher Endpunkt
darf den Pi nicht zu externen Diensten treiben. Kurz zwischengespeichert, damit
viele Abrufe den Pi nicht belasten.
"""

from __future__ import annotations

import struct
import time
from datetime import date, datetime, timezone

from sqlalchemy import func, select

from ...db.models import User as UserRow
from ...db.models import WidgetPortrait
from .progress import user_status
from .quests import user_quests

#: Wie lange ein berechneter Feed gilt [s]. Das Widget lädt ohnehin nur alle
#: 30 min; 5 min reichen, damit eine frische Fahrt bald sichtbar wird.
WIDGET_CACHE_SECONDS = 300

#: Porträt-Grenzen: ein PNG, höchstens so groß (Bytes) und so breit/hoch (px).
PORTRAIT_MAX_BYTES = 400_000
PORTRAIT_MIN_SIDE = 64
PORTRAIT_MAX_SIDE = 1024
_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

_cache: dict[int, tuple[float, dict]] = {}


def clear_widget_cache(user_id: int | None = None) -> None:
    """Zwischenspeicher leeren — für einen Nutzer (nach Änderungen) oder ganz (Tests)."""
    if user_id is None:
        _cache.clear()
    else:
        _cache.pop(user_id, None)


def check_portrait_png(data: bytes) -> tuple[int, int]:
    """Prüft, dass `data` ein PNG in erlaubter Größe ist; gibt (Breite, Höhe) zurück.

    Kein Bild-Decoder auf dem Server (kein Pillow): Signatur + IHDR-Kopf genügen,
    ausgeliefert wird ohnehin nur als image/png mit nosniff."""
    if len(data) > PORTRAIT_MAX_BYTES:
        raise ValueError("Das Bild ist zu groß.")
    if len(data) < 33 or not data.startswith(_PNG_SIGNATURE) or data[12:16] != b"IHDR":
        raise ValueError("Das ist kein PNG-Bild.")
    width, height = struct.unpack(">II", data[16:24])
    for side in (width, height):
        if not PORTRAIT_MIN_SIDE <= side <= PORTRAIT_MAX_SIDE:
            raise ValueError("Das Bild hat eine unpassende Größe.")
    return width, height


def find_public_user(session, username: str) -> UserRow | None:
    """Der Nutzer hinter einem Widget-Feed — nur, wenn er ihn eingeschaltet hat.

    Nutzernamen sind ohne Groß-/Kleinschreibung eindeutig (models.User)."""
    name = (username or "").strip().lower()
    if not name or len(name) > 40:
        return None
    return session.scalar(
        select(UserRow).where(
            func.lower(UserRow.username) == name, UserRow.widget_public.is_(True)
        )
    )


def _daily_detail(quest) -> str:
    if quest.intervals is not None:
        count, minutes = quest.intervals
        return f"{count} × {minutes} min"
    if quest.duration_min:
        return f"{quest.duration_min} min"
    return ""


def _build_feed(session, user: UserRow, today: date) -> dict:
    status = user_status(user, today)
    q = user_quests(user, today, read_session=session)
    quests: list[dict] = []
    daily = q["daily"]
    quests.append(
        {
            "kind": "daily",
            "title": daily.title,
            "detail": _daily_detail(daily),
            "done": bool(q["daily_done"]),
            "count": None,
            "target": None,
        }
    )
    weekly = q.get("weekly")
    if weekly:
        target = int(weekly["rides_target"])
        done_rides = int(weekly["rides_done"])
        hard_target = int(weekly["hard_rides_target"])
        hard_done = int(weekly["hard_rides_done"])
        quests.append(
            {
                "kind": "weekly",
                "title": weekly["title"],
                "detail": (
                    f"{min(hard_done, hard_target)}/{hard_target} Bossfights" if hard_target else ""
                ),
                "done": done_rides >= target and hard_done >= hard_target,
                "count": min(done_rides, target),
                "target": target,
            }
        )
    exploration = q.get("exploration")
    if exploration:
        quests.append(
            {
                "kind": "exploration",
                "title": exploration["quest"].title,
                "detail": f"{exploration['explored_cell_count']} Felder entdeckt",
                "done": bool(exploration["completed"]),
                "count": None,
                "target": None,
            }
        )
    campaign = q.get("campaign")
    if campaign:
        quests.append(
            {
                "kind": "campaign",
                "title": campaign["title"],
                "detail": campaign["chapter_title"],
                "done": False,
                "count": int(campaign["chapter_index"]) + 1,
                "target": int(campaign["chapter_count"]),
            }
        )
    portrait = session.get(WidgetPortrait, user.id)
    return {
        "username": user.username,
        "level": status["level"],
        "xp_into_level": round(float(status["xp_into_level"]), 1),
        "xp_for_next_level": round(float(status["xp_for_next_level"]), 1),
        "portrait_version": (
            int(portrait.updated_at.replace(tzinfo=timezone.utc).timestamp())
            if portrait is not None
            else None
        ),
        "quests": quests,
    }


def widget_feed(session, user: UserRow, today: date | None = None) -> dict:
    """Der Feed eines Nutzers (zwischengespeichert, je Tag)."""
    today = today or date.today()
    now = time.monotonic()
    hit = _cache.get(user.id)
    if hit is not None and hit[0] > now and hit[1].get("_day") == today.isoformat():
        return {k: v for k, v in hit[1].items() if k != "_day"}
    feed = _build_feed(session, user, today)
    _cache[user.id] = (now + WIDGET_CACHE_SECONDS, {**feed, "_day": today.isoformat()})
    return feed


def save_portrait(session, user: UserRow, data: bytes) -> datetime:
    """Speichert (oder ersetzt) das Porträt. Wirft ValueError bei ungültigem Bild."""
    check_portrait_png(data)
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    row = session.get(WidgetPortrait, user.id)
    if row is None:
        session.add(WidgetPortrait(user_id=user.id, png=data, updated_at=now))
    else:
        row.png = data
        row.updated_at = now
    session.commit()
    clear_widget_cache(user.id)
    return now
