"""Engine-Fabrik + Session-Dependency.

MLP-Stand: Schema per create_all (Alembic-Migrationen folgen, sobald sich das
Schema unter echten Nutzern bewegt).
"""

from __future__ import annotations

import os

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

from .models import Base

DEFAULT_DATABASE_URL = "sqlite:///./saddlequest.db"


def make_engine(database_url: str | None = None) -> Engine:
    url = database_url or os.environ.get("SADDLEQUEST_DATABASE_URL", DEFAULT_DATABASE_URL)
    connect_args = {}
    if url.startswith("sqlite"):
        # FastAPI bedient Requests aus mehreren Threads.
        connect_args["check_same_thread"] = False
    engine = create_engine(url, connect_args=connect_args)
    Base.metadata.create_all(engine)
    return engine


def get_session():
    """FastAPI-Dependency-Platzhalter — wird von create_app() überschrieben."""
    raise RuntimeError("Session-Dependency nicht konfiguriert; App über create_app() bauen")
