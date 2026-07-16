"""Migrationen programmatisch fahren — ohne alembic.ini, ohne festes CWD.

Warum programmatisch: Das Backend-Image kopiert nur `pyproject.toml` und `src/`
(Dockerfile). Eine alembic.ini im Repo-Root käme dort nie an, und ein CLI-Aufruf
haengt am Arbeitsverzeichnis. `upgrade_head()` findet seine Skripte relativ zu
dieser Datei und laeuft damit ueberall gleich: im `migrate`-Service auf dem Pi,
in den Tests, von Hand in WSL.

    docker:  python -m saddlequest.db.migrate
    Python:  from saddlequest.db.migrate import upgrade_head; upgrade_head(url)

Die alembic.ini im Repo-Root ist reines Dev-Werkzeug (autogenerate, history).
"""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config

from .session import resolve_database_url

SCRIPT_LOCATION = Path(__file__).parent / "migrations"


def alembic_config(database_url: str | None = None) -> Config:
    if not SCRIPT_LOCATION.is_dir():
        # Kann nur passieren, wenn das Paket ohne die Migrations-Skripte
        # ausgeliefert wird (z. B. aus site-packages statt aus /app/src, wo der
        # Dockerfile die Quellen ablegt und PYTHONPATH hinzeigt). Lieber hier
        # klar scheitern als in Alembic mit einem Pfad-Ratespiel.
        raise RuntimeError(f"Migrations-Skripte fehlen: {SCRIPT_LOCATION}")
    config = Config()
    config.set_main_option("script_location", str(SCRIPT_LOCATION))
    config.set_main_option("sqlalchemy.url", resolve_database_url(database_url))
    return config


def upgrade_head(database_url: str | None = None) -> None:
    """Bringt die DB auf den neuesten Stand. Idempotent: schon aktuell = No-Op."""
    command.upgrade(alembic_config(database_url), "head")


if __name__ == "__main__":  # pragma: no cover - Container-Entrypoint
    url = resolve_database_url()
    # Passwort nicht mitloggen: der Pi haengt die Postgres-URL inkl. Credentials
    # aus dem Compose-Env herein.
    print(f"Alembic: upgrade head -> {url.split('@')[-1]}", flush=True)
    upgrade_head()
    print("Alembic: Schema aktuell.", flush=True)
