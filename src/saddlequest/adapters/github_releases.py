"""GitHub-Releases-Adapter für den In-App-Updater (Android-Stufe 3).

Warum server-seitig statt in der App: Das Repo ist privat, die GitHub-API verlangt
also ein Token — und ein Token gehört NIE in eine verteilte APK (jeder könnte es
auslesen). Darum fragt die App den Pi, und der Pi holt hier Release-Info und die
APK-Datei mit einem read-only Token (Env ``SADDLEQUEST_GITHUB_TOKEN``). Das Token
bleibt auf dem Server; die App bekommt nur „es gibt vX.Y.Z" plus einen kurzlebigen
Download-Link auf denselben Pi.

Testbarkeit wie bei den anderen Adaptern (brouter/nominatim): URL-Bau, Parsing und
Versionsvergleich sind reine Funktionen; die Netz-Zugriffe sind injizierbar, sodass
die Logik ohne echten GitHub-Aufruf prüfbar ist.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass

#: owner/repo, aus dem die Releases kommen. Überschreibbar für Forks/Tests.
DEFAULT_REPO = os.environ.get("SADDLEQUEST_GITHUB_REPO", "NotAnEarthling/SaddleQuest")

_USER_AGENT = "Saddlequest/0.1 (self-hosted Fahrrad-RPG)"
_API_VERSION = "2022-11-28"


class GithubReleaseError(Exception):
    """Release-Info/APK nicht abrufbar — kein Token, keine Releases, Netzfehler oder
    unverständliche Antwort. Der Updater bietet dann einfach nichts an (Feature aus),
    statt zu raten."""


@dataclass(frozen=True, slots=True)
class ReleaseAsset:
    """Eine an ein Release gehängte Datei (hier: die APK)."""

    name: str
    api_url: str  # api.github.com/…/releases/assets/<id> — mit Token abrufbar
    size: int


@dataclass(frozen=True, slots=True)
class LatestRelease:
    """Das neueste Release, auf das Nötige reduziert."""

    tag: str  # z. B. "v1.2.0"
    version: str  # normalisiert, ohne führendes v: "1.2.0"
    name: str
    notes: str
    apk: ReleaseAsset | None  # None, wenn (noch) keine APK angehängt ist


# --- Versionsvergleich (rein) ------------------------------------------------


def normalize_version(tag: str) -> str:
    """Tag → nackte Versionsnummer: führendes ``v``/``V`` weg, Rest getrimmt.

    ``"v1.2.0"`` → ``"1.2.0"``. Unverständliches bleibt, wie es ist — der Vergleich
    behandelt es dann als 0.0.0.
    """
    return re.sub(r"^[vV]", "", (tag or "").strip())


def parse_version(v: str) -> tuple[int, ...]:
    """Versionsstring → Zahlen-Tupel für den Vergleich. Rein, robust.

    Nimmt die führenden Zahlengruppen (``1.2.0`` → ``(1, 2, 0)``); alles ohne
    erkennbare Zahlen wird ``(0,)``. So kann ein kaputter/leerer Wert nie ein
    „Update" vortäuschen.
    """
    nums = re.findall(r"\d+", normalize_version(v))
    return tuple(int(n) for n in nums) if nums else (0,)


def is_newer(candidate: str, current: str) -> bool:
    """Ist ``candidate`` eine höhere Version als ``current``? Rein."""
    return parse_version(candidate) > parse_version(current)


# --- Parsing (rein) ----------------------------------------------------------


def build_latest_release_url(repo: str = DEFAULT_REPO) -> str:
    """API-URL für das neueste Release eines Repos. Rein."""
    return f"https://api.github.com/repos/{repo}/releases/latest"


def parse_release(data: dict) -> LatestRelease:
    """GitHub-Release-JSON → LatestRelease. Rein.

    Sucht unter den Assets die erste ``*.apk``. Fehlt ``tag_name``, ist es keine
    gültige Release-Antwort (z. B. „Not Found", wenn es noch gar kein Release gibt).
    """
    tag = data.get("tag_name")
    if not tag:
        raise GithubReleaseError(f"Keine gültige Release-Antwort: {data!r:.200}")
    apk: ReleaseAsset | None = None
    for asset in data.get("assets", []) or []:
        name = asset.get("name", "")
        if name.lower().endswith(".apk"):
            apk = ReleaseAsset(
                name=name,
                api_url=asset.get("url", ""),
                size=int(asset.get("size", 0) or 0),
            )
            break
    return LatestRelease(
        tag=tag,
        version=normalize_version(tag),
        name=data.get("name") or tag,
        notes=data.get("body") or "",
        apk=apk,
    )


# --- Netz (injizierbar) ------------------------------------------------------


def _http_get_json(url: str, token: str, timeout_s: float) -> bytes:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": _USER_AGENT,
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": _API_VERSION,
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response:
            return response.read()
    except urllib.error.HTTPError as err:
        # 404 = „(noch) kein Release" — häufig und harmlos; als GithubReleaseError
        # durchreichen, der Endpoint macht daraus „kein Update".
        body = ""
        try:
            body = err.read().decode("utf-8", "replace").strip()[:200]
        except Exception:  # noqa: BLE001
            pass
        raise GithubReleaseError(f"GitHub {err.code}: {body or err.reason}") from err
    except urllib.error.URLError as err:
        raise GithubReleaseError(str(err)) from err


class _StripAuthRedirect(urllib.request.HTTPRedirectHandler):
    """Bei Weiterleitung den Authorization-Header entfernen.

    GitHub antwortet auf einen Asset-Download mit 302 auf eine bereits signierte
    Speicher-URL (codeload/S3). Schickt man DORTHIN noch den ``Authorization:
    Bearer``-Header mit, lehnt der Speicher die Anfrage ab („nur ein Auth-Mechanismus
    erlaubt"). Also den Header genau an der Umleitungsgrenze streichen.
    """

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[override]
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None:
            for key in list(new.headers):
                if key.lower() == "authorization":
                    del new.headers[key]
        return new


def _http_get_asset(asset_api_url: str, token: str, timeout_s: float) -> bytes:
    request = urllib.request.Request(
        asset_api_url,
        headers={
            "User-Agent": _USER_AGENT,
            # octet-stream → GitHub liefert die Binärdatei (per Redirect auf den
            # Speicher) statt der Asset-Metadaten.
            "Accept": "application/octet-stream",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": _API_VERSION,
        },
    )
    opener = urllib.request.build_opener(_StripAuthRedirect())
    try:
        with opener.open(request, timeout=timeout_s) as response:
            return response.read()
    except urllib.error.HTTPError as err:
        raise GithubReleaseError(f"GitHub {err.code}: {err.reason}") from err
    except urllib.error.URLError as err:
        raise GithubReleaseError(str(err)) from err


def fetch_latest_release(
    repo: str = DEFAULT_REPO,
    token: str = "",
    *,
    timeout_s: float = 15.0,
    http_get: Callable[[str, str, float], bytes] = _http_get_json,
) -> LatestRelease:
    """Neuestes Release holen. ``http_get`` injizierbar (Tests ohne Netz).

    Wirft GithubReleaseError ohne Token, bei Netzfehler oder wenn es (noch) kein
    Release gibt.
    """
    if not token:
        raise GithubReleaseError("Kein GitHub-Token konfiguriert (SADDLEQUEST_GITHUB_TOKEN leer).")
    raw = http_get(build_latest_release_url(repo), token, timeout_s)
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, ValueError) as err:
        text = raw.decode("utf-8", "replace")[:200] if isinstance(raw, bytes) else str(raw)
        raise GithubReleaseError(f"GitHub-Antwort kein JSON: {text}") from err
    return parse_release(data)


def fetch_asset_bytes(
    asset_api_url: str,
    token: str = "",
    *,
    timeout_s: float = 60.0,
    http_get: Callable[[str, str, float], bytes] = _http_get_asset,
) -> bytes:
    """Die APK-Bytes einer Release-Datei laden (server-seitig, mit Token).

    Der Endpoint reicht diese Bytes an die App weiter — so braucht die App selbst
    nie ein Token und nie GitHub-Zugriff.
    """
    if not token:
        raise GithubReleaseError("Kein GitHub-Token konfiguriert.")
    if not asset_api_url:
        raise GithubReleaseError("Keine Asset-URL — Release ohne APK?")
    return http_get(asset_api_url, token, timeout_s)
