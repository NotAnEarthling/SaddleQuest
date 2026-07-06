"""FastAPI-App-Fabrik: dünne Web-Schicht um den reinen Domänen-Kern (§17/§19).

Start (Entwicklung):
    .venv/bin/uvicorn --factory saddlequest.api:create_app --reload
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from sqlalchemy.orm import sessionmaker

from ..db.session import get_session, make_engine
from .routes import router


def create_app(
    database_url: str | None = None,
    osm_cache_dir: str | Path = "cache/overpass",
) -> FastAPI:
    engine = make_engine(database_url)
    session_factory = sessionmaker(engine, expire_on_commit=False)

    app = FastAPI(title="Saddlequest API", version="0.1.0")
    app.state.osm_cache_dir = Path(osm_cache_dir)

    def _session():
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_session] = _session
    app.include_router(router)
    return app
