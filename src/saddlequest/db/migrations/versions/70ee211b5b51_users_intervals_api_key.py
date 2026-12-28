"""users.intervals_api_key: API-Schlüssel für den intervals.icu-Export

Bewusst op.add_column statt batch_alter_table: Ein Batch-Neubau von users
verliert den Ausdrucks-Index uq_users_username_lower.

Revision ID: 70ee211b5b51
Revises: 892930dd7bed
Create Date: 2026-12-28 14:30:18.701776

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '70ee211b5b51'
down_revision: Union[str, Sequence[str], None] = '892930dd7bed'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("users", sa.Column("intervals_api_key", sa.String(length=128), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("users", "intervals_api_key")
