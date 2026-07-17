"""rides.gravel_cells

Schotter-Meter je Rasterzelle pro Fahrt — die Grundlage dafuer, dass Neuland
nach der FAHRT-Chronologie zaehlt statt nach der Upload-Reihenfolge (§10 Typ 4).

Kein Backfill moeglich: Die Trackpunkte werden bewusst nicht gespeichert
(models.py). Bestandsfahrten bekommen {} und behalten ihr gespeichertes
new_gravel_m; ihr Terrain steckt weiterhin in users.explored_cells und geht als
"Vorgeschichte" in die Rechnung ein (services._recompute_new_gravel).

Revision ID: 5323274f3f91
Revises: 780fdd2bb168
Create Date: 2026-07-17 08:14:26.434267

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '5323274f3f91'
down_revision: Union[str, Sequence[str], None] = '780fdd2bb168'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # HANDKORREKTUR am Autogenerate: Es schlug `nullable=False` OHNE
    # server_default vor. Auf einer leeren DB geht das; auf dem Pi stehen echte
    # Fahrten, und Postgres braeche mit "column contains null values" ab — der
    # Deploy stuende. Darum in zwei Schritten: erst mit Default anlegen
    # (Bestandszeilen bekommen {}), dann den Default wieder wegnehmen, damit das
    # Schema exakt den Modellen entspricht (dort fuellt `default=dict` in
    # Python). Genau der Fall, vor dem CLAUDE.md warnt: Autogenerate sieht die
    # Modelle, nie die Daten.
    with op.batch_alter_table('rides', schema=None) as batch_op:
        batch_op.add_column(
            sa.Column('gravel_cells', sa.JSON(), nullable=False, server_default='{}')
        )
    with op.batch_alter_table('rides', schema=None) as batch_op:
        batch_op.alter_column('gravel_cells', server_default=None)


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('rides', schema=None) as batch_op:
        batch_op.drop_column('gravel_cells')
