"""Engine-Fabrik + Session-Dependency.

Das Schema gehört Alembic (`saddlequest.db.migrate`), nicht dieser Datei:
`make_engine` verbindet nur noch. Wer eine leere DB bespielt — Tests wie der
`migrate`-Service im Compose — fährt vorher `upgrade_head()`.
"""

from __future__ import annotations

import os

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

DEFAULT_DATABASE_URL = "sqlite:///./saddlequest.db"


def resolve_database_url(database_url: str | None = None) -> str:
    """Einzige Quelle der DB-URL: Argument > Env-Var > SQLite-Default.

    Auch von den Migrationen benutzt (db/migrate.py), damit App und Alembic
    unmöglich auf verschiedene Datenbanken zeigen können.
    """
    return database_url or os.environ.get("SADDLEQUEST_DATABASE_URL", DEFAULT_DATABASE_URL)


def make_engine(database_url: str | None = None) -> Engine:
    url = resolve_database_url(database_url)
    connect_args = {}
    if url.startswith("sqlite"):
        # FastAPI bedient Requests aus mehreren Threads.
        connect_args["check_same_thread"] = False
    return create_engine(url, connect_args=connect_args)


def get_session():
    """FastAPI-Dependency-Platzhalter — wird von create_app() überschrieben."""
    raise RuntimeError("Session-Dependency nicht konfiguriert; App über create_app() bauen")
