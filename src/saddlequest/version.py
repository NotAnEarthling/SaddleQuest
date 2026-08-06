"""Version-/Build-Auskunft (§21 Betriebssicherheit).

Beim Deploy-Debugging fehlte genau diese eine Frage: „Welcher Commit läuft
eigentlich auf dem Pi?" Der Endpoint ``/api/version`` macht das nachprüfbar.

Die Werte werden beim Docker-Build als Build-Args ins Image gebrannt (Dockerfile
``ARG`` → ``ENV``) — das ``.git``-Verzeichnis liegt bewusst NICHT im Image (der
Dockerfile kopiert nur ``pyproject.toml`` und ``src/``). Ohne diese Env (lokale
Dev-Umgebung) fällt es auf das echte Git im Arbeitsbaum zurück, sonst auf
„unknown". So lügt der Endpoint nie (§3): Er sagt entweder die Wahrheit oder
„weiß ich nicht", nie etwas Erfundenes.
"""

from __future__ import annotations

import os
import subprocess
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as _pkg_version

_UNKNOWN = "unknown"


def _git_commit_fallback() -> str:
    """Der Commit aus dem Arbeitsbaum — nur für die Dev-Umgebung ohne Build-Env.

    Im Container gibt es weder git noch ``.git``; dann greift ohnehin die Env.
    Scheitert der Aufruf (kein git, kein Repo, Timeout), bleibt es bei „unknown"."""
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=2,
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return _UNKNOWN
    return result.stdout.strip() or _UNKNOWN


def _package_version() -> str:
    try:
        return _pkg_version("saddlequest")
    except PackageNotFoundError:
        return _UNKNOWN


def version_info() -> dict[str, str]:
    """Version, Commit und Build-Zeit der laufenden Instanz."""
    commit = os.environ.get("SADDLEQUEST_GIT_COMMIT") or _git_commit_fallback()
    build_time = os.environ.get("SADDLEQUEST_BUILD_TIME") or _UNKNOWN
    return {
        "version": _package_version(),
        "commit": commit,
        "commit_short": commit[:7] if commit != _UNKNOWN else _UNKNOWN,
        "build_time": build_time,
    }
