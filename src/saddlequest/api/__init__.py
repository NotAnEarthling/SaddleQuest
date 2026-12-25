"""FastAPI-App-Fabrik: dünne Web-Schicht um den reinen Domänen-Kern (§17/§19).

Start (Entwicklung):
    .venv/bin/uvicorn --factory saddlequest.api:create_app --reload
"""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI
from sqlalchemy.orm import sessionmaker

from ..db.session import get_session, make_engine
from .routes import router


def create_app(
    database_url: str | None = None,
    osm_cache_dir: str | Path = "cache/overpass",
    tile_cache_dir: str | Path = "cache/tiles",
    photos_dir: str | Path = "photos",
) -> FastAPI:
    engine = make_engine(database_url)
    session_factory = sessionmaker(engine, expire_on_commit=False)

    # Swagger-UI/ReDoc/OpenAPI-Schema: in der Entwicklung praktisch, öffentlich
    # aber eine fertige Landkarte aller Endpunkte samt Feldern. Produktion
    # (docker-compose.dev.yml) schaltet sie per SADDLEQUEST_API_DOCS=false ab.
    docs = os.environ.get("SADDLEQUEST_API_DOCS", "true").strip().lower() not in (
        "0",
        "false",
        "no",
        "off",
    )
    app = FastAPI(
        title="Saddlequest API",
        version="0.1.0",
        docs_url="/docs" if docs else None,
        redoc_url="/redoc" if docs else None,
        openapi_url="/openapi.json" if docs else None,
    )
    app.state.osm_cache_dir = Path(osm_cache_dir)
    # OSM-Kachel-Cache (§15-Proxy, adapters/tiles.py): der Pi holt die
    # Hintergrundkacheln der Detailkarte und liefert sie unter eigener Origin —
    # kein Dritter sieht am Ausschnitt, wo der Nutzer fährt.
    app.state.tile_cache_dir = Path(tile_cache_dir)
    # Trophäen-Fotos der POI-Entdeckungen (§10.1). Nutzer-DATEN, kein Cache —
    # gehört auf ein persistentes Volume (docker-compose*.yml), nicht neben den
    # verwerfbaren OSM-Cache. Der POI-Service legt das Verzeichnis bei Bedarf an.
    app.state.photos_dir = Path(photos_dir)
    # Fürs Testen zugänglich (z. B. Prüfung auf verwaiste Zeilen nach dem
    # Löschen); der Request-Pfad nutzt weiter die get_session-Dependency.
    app.state.session_factory = session_factory
    # Kurzlebige Download-Tokens des In-App-Updaters (Android-Stufe 3): der
    # System-Browser lädt die APK darüber, ohne App-Session-Cookie. Nur im
    # Prozessspeicher — ein Neustart verwirft sie folgenlos.
    app.state.apk_tokens = {}
    # Kurzlebige GPX-Download-Tokens (§10.2 Export): In der nativen App öffnet der
    # System-Browser den GPX über eine token-authentifizierte URL (dort gibt es
    # kein App-Session-Cookie), lädt die Datei und bietet „Öffnen mit …" an. Nur
    # im Prozessspeicher; ein Neustart verwirft sie folgenlos (Link ist Sekunden alt).
    app.state.gpx_tokens = {}
    app.state.workout_tokens = {}

    def _session():
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_session] = _session
    app.include_router(router)
    return app
