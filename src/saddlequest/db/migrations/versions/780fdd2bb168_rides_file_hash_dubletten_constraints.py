"""rides.file_hash + Dubletten-Constraints

Der Riegel gegen zweifach verbuchte Fahrten (PROJECT.md §15.1): Der Hash faengt
die identische Datei, (user_id, start_time) dieselbe Fahrt aus anderer Quelle.

Vertraeglich mit Bestandsdaten: file_hash ist nullable, Altfahrten behalten
NULL — und NULL kollidiert weder in SQLite noch in Postgres mit einem Unique.
Die vier Fahrten auf dem Pi haben verschiedene Startzeiten, das Unique greift
dort also ohne Umbau und ohne Backfill.

Die erste Migration mit echtem ALTER: batch_alter_table baut die Tabelle auf
SQLite neu (copy-and-move, weil SQLite kein ADD CONSTRAINT kennt) und macht auf
Postgres ein normales ALTER. Genau dafuer steht render_as_batch=True in env.py.

Revision ID: 780fdd2bb168
Revises: 1edcb45b2fd7
Create Date: 2026-07-16 22:06:28.293327

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '780fdd2bb168'
down_revision: Union[str, Sequence[str], None] = '1edcb45b2fd7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('rides', schema=None) as batch_op:
        batch_op.add_column(sa.Column('file_hash', sa.String(length=64), nullable=True))
        batch_op.create_unique_constraint('uq_rides_user_file_hash', ['user_id', 'file_hash'])
        batch_op.create_unique_constraint('uq_rides_user_start_time', ['user_id', 'start_time'])


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('rides', schema=None) as batch_op:
        batch_op.drop_constraint('uq_rides_user_start_time', type_='unique')
        batch_op.drop_constraint('uq_rides_user_file_hash', type_='unique')
        batch_op.drop_column('file_hash')
