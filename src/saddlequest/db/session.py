"""Engine-Fabrik + Session-Dependency.

MLP-Stand: Schema per create_all (Alembic-Migrationen folgen, sobald sich das
Schema unter echten Nutzern bewegt).
"""

from __future__ import annotations

import os

from sqlalchemy import create_engine, inspect, text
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
    _ensure_new_columns(engine)
    return engine


def _ensure_new_columns(engine: Engine) -> None:
    """Mini-Migration: create_all legt nur TABELLEN an, keine neuen Spalten.

    Ergänzt nachträglich eingeführte, nullable Spalten in bestehenden DBs per
    ALTER TABLE (funktioniert in SQLite und Postgres gleich). Bewusst simpel —
    ersetzt Alembic erst, sobald sich das Schema unter echten Nutzern bewegt.
    """
    new_columns: dict[str, dict[str, str]] = {
        "rides": {
            "rpe": "INTEGER",
            "skill_points": "JSON",
            "score_source": "VARCHAR(8)",
            "best_20min_hr": "FLOAT",
            "new_gravel_m": "FLOAT",
        },
        "users": {"focus": "VARCHAR(16)", "explored_cells": "JSON"},
    }
    inspector = inspect(engine)
    for table, columns in new_columns.items():
        existing = {col["name"] for col in inspector.get_columns(table)}
        for column, ddl_type in columns.items():
            if column not in existing:
                with engine.begin() as connection:
                    connection.execute(
                        text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl_type}")
                    )


def get_session():
    """FastAPI-Dependency-Platzhalter — wird von create_app() überschrieben."""
    raise RuntimeError("Session-Dependency nicht konfiguriert; App über create_app() bauen")
