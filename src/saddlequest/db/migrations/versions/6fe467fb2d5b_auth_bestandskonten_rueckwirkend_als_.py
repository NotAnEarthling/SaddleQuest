"""auth: Bestandskonten von der Pflicht-Verifizierung ausnehmen

Schema- UND Daten-Migration (§17, Nutzerentscheidung 08.10.2026): Verifizierung
wird Pflicht (Login-Gate + Lösch-Frist), aber NUR für Konten, die NACH diesem
Rollout registriert werden — "Alte haben Glück". Neue Spalte
`verification_exempt` (einmalig gesetzt, nie wieder verändert — bewusst
UNABHÄNGIG von `email_verified_at`, das ein späterer E-Mail-Wechsel zurück-
setzen darf, siehe db/models.py) markiert alle zu diesem Zeitpunkt bestehenden
Konten dauerhaft als ausgenommen. Zusätzlich wird ihr `email_verified_at`
gesetzt, rein für die Anzeige (keine "bitte bestätigen"-Erinnerung für ein
Konto, das es nie musste).

Revision ID: 6fe467fb2d5b
Revises: 46eb9b6d4c72
Create Date: 2026-10-08 10:10:48.136888

"""
from datetime import datetime, timezone
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '6fe467fb2d5b'
down_revision: Union[str, Sequence[str], None] = '46eb9b6d4c72'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                'verification_exempt', sa.Boolean(), nullable=False, server_default=sa.false()
            )
        )

    # Literaler Python-Zeitstempel statt DB-seitigem now(): dieselbe Konvention
    # wie überall sonst im Projekt (naives UTC, in Python berechnet) — kein
    # Postgres/SQLite-Unterschied bei server-seitigen Zeitfunktionen.
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    # Spalten MIT Typ deklarieren (nicht nur sa.column(name)) — sonst bindet
    # SQLAlchemy den Python-datetime roh statt über den DateTime-Type, was auf
    # SQLite den (seit 3.12 deprecated) impliziten sqlite3-Adapter triggert.
    users = sa.table(
        "users",
        sa.column("id"),
        sa.column("email_verified_at", sa.DateTime()),
        sa.column("verification_exempt", sa.Boolean()),
    )
    op.execute(
        users.update()
        .where(users.c.email_verified_at.is_(None))
        .values(email_verified_at=now, verification_exempt=True)
    )


def downgrade() -> None:
    # Die Daten-Seite ist absichtlich nicht rückholbar: welche Konten vor
    # diesem Rollout schon existierten (und darum "Glück" haben sollen), lässt
    # sich danach nicht mehr von echten, später bestätigten Konten unter-
    # scheiden — ein Downgrade dürfte email_verified_at also nicht blind
    # zurücksetzen. Nur die Spalte selbst geht wieder weg.
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.drop_column('verification_exempt')
