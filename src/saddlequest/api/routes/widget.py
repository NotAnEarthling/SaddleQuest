"""Home-Bildschirm-Widget: eigene Einstellung (/me/widget) und der öffentliche,
schmale Opt-in-Feed (/widget/{username}) samt Avatar-Porträt.

Ein Widget kann sich nicht anmelden und soll kein Passwort/Token tragen. Darum
liefert der Feed NUR, wenn der Nutzer ihn eingeschaltet hat, und NUR Level,
Quests und das Porträt — keine Orte, Watt oder Gesundheitswerte. Ist er aus
(oder den Namen gibt es nicht), antworten beide Wege gleich mit 404: Der Feed
verrät nicht, welche Nutzernamen existieren.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from ...db.models import User, WidgetPortrait
from ...db.session import get_session
from .. import services
from ..schemas import WidgetFeedOut, WidgetSettingsIn, WidgetSettingsOut
from .common import _api_error, get_current_user

router = APIRouter()

#: Antwort für „gibt es nicht / nicht freigegeben" — absichtlich identisch.
_NOT_FOUND = ("widget_not_found", "Kein Widget unter diesem Namen.")


def _settings(session: Session, user: User) -> WidgetSettingsOut:
    return WidgetSettingsOut(
        enabled=bool(user.widget_public),
        username=user.username,
        has_portrait=session.get(WidgetPortrait, user.id) is not None,
    )


@router.get("/me/widget", response_model=WidgetSettingsOut)
def get_widget_settings(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> WidgetSettingsOut:
    return _settings(session, user)


@router.put("/me/widget", response_model=WidgetSettingsOut)
def set_widget_settings(
    payload: WidgetSettingsIn,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> WidgetSettingsOut:
    """Feed ein- oder ausschalten. Ausschalten löscht auch das Porträt."""
    user.widget_public = payload.enabled
    if not payload.enabled:
        user.widget_portrait = None
    session.commit()
    services.clear_widget_cache(user.id)
    return _settings(session, user)


@router.put("/me/widget/portrait", response_model=WidgetSettingsOut)
async def upload_widget_portrait(
    request: Request,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> WidgetSettingsOut:
    """Porträt des 3D-Avatars (PNG, Body roh) — nur bei eingeschaltetem Widget."""
    if not user.widget_public:
        raise _api_error(409, "widget_disabled", "Das Widget ist ausgeschaltet.")
    data = b""
    async for chunk in request.stream():
        data += chunk
        if len(data) > services.PORTRAIT_MAX_BYTES:
            raise _api_error(413, "portrait_too_large", "Das Bild ist zu groß.")
    try:
        services.save_portrait(session, user, data)
    except ValueError as err:
        raise _api_error(422, "invalid_portrait", str(err)) from err
    return _settings(session, user)


@router.get("/widget/{username}", response_model=WidgetFeedOut)
def get_widget_feed(
    username: str,
    response: Response,
    session: Session = Depends(get_session),
) -> dict:
    user = services.find_public_user(session, username)
    if user is None:
        raise _api_error(404, *_NOT_FOUND)
    response.headers["Cache-Control"] = "no-store"
    return services.widget_feed(session, user)


@router.get("/widget/{username}/portrait.png")
def get_widget_portrait(
    username: str,
    session: Session = Depends(get_session),
) -> Response:
    user = services.find_public_user(session, username)
    row = session.get(WidgetPortrait, user.id) if user is not None else None
    if row is None:
        raise _api_error(404, *_NOT_FOUND)
    return Response(
        content=row.png,
        media_type="image/png",
        headers={
            "Cache-Control": "public, max-age=3600",
            "X-Content-Type-Options": "nosniff",
        },
    )
