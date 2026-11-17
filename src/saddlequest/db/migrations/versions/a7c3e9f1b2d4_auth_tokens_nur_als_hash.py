"""auth: Session-, Reset- und Bestätigungs-Tokens nur noch als SHA-256

Reine Daten-Migration, kein Schema-Wechsel (die Spalten sind schon
String(64) = Länge eines SHA-256-Hex-Hashes). Bestehende Zeilen werden an Ort
und Stelle gehasht — dadurch bleiben alle Nutzer angemeldet und offene
Mail-Links gültig: Cookie bzw. Link tragen weiter das rohe Token, und
api/security.hash_token(roh) ergibt genau den neuen Spaltenwert.

Einweg: Aus dem Hash lässt sich das Token nicht zurückgewinnen. Der Downgrade
löscht die Zeilen darum (alle müssen sich einmal neu anmelden, Links neu
anfordern) — besser als Zeilen, die nie mehr passen.

Revision ID: a7c3e9f1b2d4
Revises: bd2fadd9d7bc
Create Date: 2026-11-17 12:00:00

"""
import hashlib
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a7c3e9f1b2d4'
down_revision: Union[str, Sequence[str], None] = 'bd2fadd9d7bc'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TABLES = ("sessions", "password_reset_tokens", "email_verification_tokens")


def _sha256(token: str) -> str:
    # Bewusst hier dupliziert statt api.security importiert: Eine Migration
    # muss für immer dasselbe tun, auch wenn sich der App-Code später ändert.
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def upgrade() -> None:
    bind = op.get_bind()
    for name in _TABLES:
        table = sa.table(name, sa.column("token", sa.String(64)))
        rows = bind.execute(sa.select(table.c.token)).scalars().all()
        for raw in rows:
            bind.execute(
                table.update().where(table.c.token == raw).values(token=_sha256(raw))
            )


def downgrade() -> None:
    for name in _TABLES:
        op.execute(sa.table(name).delete())
