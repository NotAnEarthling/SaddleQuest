"""auth: Nutzernamen case-insensitiv eindeutig

Bisher war nur die exakte Schreibweise eindeutig (`uq_users_username`):
„NotAnEarthling" und „notanearthling" konnten zwei verschiedene Konten sein —
Verwechslungs-/Nachahmungsgefahr, und der Login traf nur die exakte Form.
Neu: funktionaler Unique-Index auf lower(username) (SQLite ≥ 3.9 und Postgres
können das beide). Die gewählte Schreibweise bleibt gespeichert und sichtbar.

Bestands-Kollisionen würden den Index (und damit den ganzen Deploy, s.
migrate-Service) scheitern lassen. Darum werden sie VORHER aufgelöst: Das
älteste Konto (kleinste id) behält seinen Namen, jedes weitere bekommt ein
Suffix `_2`, `_3`, … — die Anmeldung per E-Mail funktioniert für sie
unverändert, „Nutzername vergessen" nennt den neuen Namen. Jede Umbenennung
wird geloggt (sichtbar im Log des migrate-Containers).

Hinweis: Autogenerate kann Ausdrucks-Indizes auf SQLite nicht reflektieren
(und test_migrations damit nicht vergleichen) — tests/test_security_p1.py
prüft den Index darum ausdrücklich.

Revision ID: bd2fadd9d7bc
Revises: b6f0dde8d95e
Create Date: 2026-11-11

"""
import logging
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'bd2fadd9d7bc'
down_revision: Union[str, Sequence[str], None] = 'b6f0dde8d95e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

logger = logging.getLogger("alembic.runtime.migration")

_MAX_LEN = 40


def _resolve_collisions() -> None:
    users = sa.table("users", sa.column("id", sa.Integer()), sa.column("username", sa.String()))
    bind = op.get_bind()
    rows = bind.execute(
        sa.select(users.c.id, users.c.username)
        .where(users.c.username.is_not(None))
        .order_by(users.c.id)
    ).all()
    belegt = {name.lower() for _, name in rows}
    gesehen: set[str] = set()
    for user_id, name in rows:
        key = name.lower()
        if key not in gesehen:
            gesehen.add(key)
            continue
        n = 2
        while True:
            suffix = f"_{n}"
            kandidat = name[: _MAX_LEN - len(suffix)] + suffix
            if kandidat.lower() not in belegt:
                break
            n += 1
        belegt.add(kandidat.lower())
        gesehen.add(kandidat.lower())
        bind.execute(sa.update(users).where(users.c.id == user_id).values(username=kandidat))
        logger.warning(
            "Nutzername-Kollision: Konto %s von %r in %r umbenannt", user_id, name, kandidat
        )


def upgrade() -> None:
    _resolve_collisions()
    op.create_index(
        "uq_users_username_lower",
        "users",
        [sa.text("lower(username)")],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("uq_users_username_lower", table_name="users")
