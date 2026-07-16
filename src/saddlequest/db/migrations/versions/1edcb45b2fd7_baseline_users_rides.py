"""Baseline: users + rides

Der IST-Zustand, wie ihn bis hierher `create_all()` + `_ensure_new_columns()`
(db/session.py) erzeugt haben — beide sind mit dieser Revision entfallen.

Enthaelt ausdruecklich auch die Spalten, die frueher NUR die Mini-Migration
nachzog: rides.rpe, rides.skill_points, rides.score_source, rides.best_20min_hr,
rides.new_gravel_m sowie users.focus und users.explored_cells. Sie stehen alle
in models.py, deshalb trifft das Autogenerate gegen eine leere DB den IST-Zustand
exakt. Bewacht wird das dauerhaft von tests/test_migrations.py, das die
migrierte DB gegen Base.metadata diffed.

Reines CREATE TABLE, also ohne Dialekt-Fallstricke: SQLite (lokal) und
Postgres (Pi) bekommen dasselbe Schema. Die Integer-Primaerschluessel gehen
durch denselben SQLAlchemy-DDL-Compiler wie zuvor create_all — auf Postgres
also SERIAL, auf SQLite INTEGER PRIMARY KEY.

Revision ID: 1edcb45b2fd7
Revises:
Create Date: 2026-07-16 20:18:55.789804

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '1edcb45b2fd7'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('users',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=80), nullable=False),
    sa.Column('rider_weight_kg', sa.Float(), nullable=False),
    sa.Column('bike_weight_kg', sa.Float(), nullable=False),
    sa.Column('bike_type', sa.String(length=16), nullable=False),
    sa.Column('sex', sa.String(length=8), nullable=False),
    sa.Column('birth_year', sa.Integer(), nullable=False),
    sa.Column('focus', sa.String(length=16), nullable=True),
    sa.Column('explored_cells', sa.JSON(), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('rides',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=200), nullable=True),
    sa.Column('source_format', sa.String(length=8), nullable=False),
    sa.Column('start_time', sa.DateTime(), nullable=False),
    sa.Column('duration_s', sa.Float(), nullable=False),
    sa.Column('distance_m', sa.Float(), nullable=False),
    sa.Column('best_5min_w', sa.Float(), nullable=True),
    sa.Column('best_20min_w', sa.Float(), nullable=True),
    sa.Column('best_20min_hr', sa.Float(), nullable=True),
    sa.Column('normalized_power_w', sa.Float(), nullable=True),
    sa.Column('intensity_factor', sa.Float(), nullable=True),
    sa.Column('effort_score', sa.Float(), nullable=True),
    sa.Column('rpe', sa.Integer(), nullable=True),
    sa.Column('score_source', sa.String(length=8), nullable=True),
    sa.Column('surface_shares', sa.JSON(), nullable=False),
    sa.Column('skill_points', sa.JSON(), nullable=False),
    sa.Column('new_gravel_m', sa.Float(), nullable=True),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id')
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('rides')
    op.drop_table('users')
