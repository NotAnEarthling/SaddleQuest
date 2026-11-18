"""Version und Build-Metadaten (§21)."""

from __future__ import annotations


from fastapi import (
    APIRouter,
)

from ..schemas import (
    VersionOut,
)
from ...version import version_info



router = APIRouter()


@router.get("/version", response_model=VersionOut)
def get_version() -> dict[str, str]:
    """Welcher Commit + Build läuft hier? (§21) Öffentlich, ohne Anmeldung —
    reine Betriebs-Metadaten, genau das, was beim Deploy-Debugging fehlte."""
    return version_info()
