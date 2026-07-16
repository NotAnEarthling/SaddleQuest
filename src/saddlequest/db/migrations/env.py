"""Alembic-Umgebung.

Zwei Eigenheiten, beide bewusst:

* Die DB-URL kommt aus `resolve_database_url()` (db/session.py), nicht aus der
  alembic.ini. Damit zeigen App und Migrationen zwangsläufig auf dieselbe DB —
  lokal SQLite, auf dem Pi Postgres via SADDLEQUEST_DATABASE_URL.
* `render_as_batch=True`: SQLite kennt kein ALTER COLUMN und kein DROP COLUMN
  mit Constraints. Alembic baut die Tabelle dafür neu (copy-and-move); auf
  Postgres bleibt es beim echten ALTER. Die Baseline ist reines CREATE TABLE
  und damit ohnehin portabel — das hier ist die Vorsorge für den ersten
  echten Schema-Umbau.
"""

from __future__ import annotations

from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

from saddlequest.db.models import Base
from saddlequest.db.session import resolve_database_url

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _database_url() -> str:
    # Programmatisch gesetzt (db/migrate.py, Tests) schlaegt die Env-Var.
    return config.get_main_option("sqlalchemy.url") or resolve_database_url()


def run_migrations_offline() -> None:
    context.configure(
        url=_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = create_engine(_database_url(), poolclass=pool.NullPool)
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=True,
        )
        with context.begin_transaction():
            context.run_migrations()
    connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
