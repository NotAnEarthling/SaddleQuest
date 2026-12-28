"""bikes chain_lube (Kettenwachs oder Öl)

Revision ID: b4d2f81c6e3a
Revises: 892930dd7bed
Create Date: 2026-12-28 15:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'b4d2f81c6e3a'
down_revision: Union[str, Sequence[str], None] = '892930dd7bed'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('bikes', schema=None) as batch_op:
        batch_op.add_column(sa.Column('chain_lube', sa.String(length=16), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('bikes', schema=None) as batch_op:
        batch_op.drop_column('chain_lube')
