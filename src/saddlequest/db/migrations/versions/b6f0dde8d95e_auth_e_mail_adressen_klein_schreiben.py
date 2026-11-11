"""auth: E-Mail-Adressen klein schreiben

Reine Daten-Migration (kein Schema-Wechsel): Ab jetzt speichert die API jede
Adresse normalisiert (api/schemas.normalize_email, getrimmt + klein). Diese
Revision zieht die Bestandsdaten nach, damit Login, Passwort-Reset und der
Admin-Abgleich (saddlequest.admin, case-insensitiv) dieselbe Schreibweise sehen.

Kollisionen (zwei Konten, die sich nur in der Groß-/Kleinschreibung
unterscheiden) werden NICHT automatisch aufgelöst — welches Konto das echte
ist, kann nur ein Mensch entscheiden. Diese Zeilen bleiben unverändert (die
Unique-Constraint würde sonst den ganzen Deploy abbrechen); sie sind über
`/door` sichtbar und lassen sich dort bereinigen.

Revision ID: b6f0dde8d95e
Revises: 6fe467fb2d5b
Create Date: 2026-11-11 09:56:20.192092

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b6f0dde8d95e'
down_revision: Union[str, Sequence[str], None] = '6fe467fb2d5b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    users = sa.table("users", sa.column("id", sa.Integer()), sa.column("email", sa.String()))
    bind = op.get_bind()
    rows = bind.execute(sa.select(users.c.id, users.c.email).where(users.c.email.is_not(None))).all()
    by_norm: dict[str, list[int]] = {}
    for user_id, email in rows:
        by_norm.setdefault(email.strip().lower(), []).append(user_id)
    current = {user_id: email for user_id, email in rows}
    for norm, ids in by_norm.items():
        if len(ids) != 1:
            continue  # Kollision: bewusst manuell (s. Docstring)
        (user_id,) = ids
        if current[user_id] != norm:
            bind.execute(sa.update(users).where(users.c.id == user_id).values(email=norm))


def downgrade() -> None:
    # Die ursprüngliche Schreibweise ist verloren — und wird auch nicht gebraucht.
    pass
