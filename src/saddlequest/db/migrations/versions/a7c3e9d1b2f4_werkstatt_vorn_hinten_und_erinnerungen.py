"""Werkstatt: Reifen/Beläge vorn und hinten, Handy-Erinnerungen

Revision ID: a7c3e9d1b2f4
Revises: f56b6b914410
Create Date: 2026-12-27 19:00:00

- bike_components.position ("front"/"rear" bei Reifen und Belägen)
- users.workshop_reminders (Standard an)
- Daten: Jedes aktive Reifen-/Belag-Teil ohne Position wird zu „hinten“, und ein
  Zwilling „vorn“ entsteht mit gleichem Einbau, Offset, Intervallen und dem
  Serviceheft (Einträge kopiert, Gold 0 — das Gold wurde schon einmal gezahlt).
  So zeigen beide Seiten nach dem Update denselben Stand wie vorher das eine Teil.
  Ausgebaute (Historie) bekommen nur „hinten“, keinen Zwilling.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'a7c3e9d1b2f4'
down_revision: Union[str, Sequence[str], None] = 'f56b6b914410'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_SPLIT_KINDS = ("tires", "brake_pads")


def upgrade() -> None:
    with op.batch_alter_table('bike_components', schema=None) as batch_op:
        batch_op.add_column(sa.Column('position', sa.String(length=8), nullable=True))
    # users: schlichtes ADD COLUMN, kein Tabellen-Neubau (ein Neubau per batch
    # verliert den Ausdrucks-Index uq_users_username_lower).
    op.add_column(
        'users',
        sa.Column('workshop_reminders', sa.Boolean(), server_default=sa.text('1'), nullable=False),
    )

    conn = op.get_bind()
    comp_cols = (
        "bike_id, kind, label, installed_at, removed_at, start_offset_km, "
        "interval_overrides, snoozed_until, hidden, inventory_pending, replaces_id, created_at"
    )
    rows = conn.execute(
        sa.text(
            f"SELECT id, {comp_cols} FROM bike_components "
            "WHERE position IS NULL AND kind IN ('tires', 'brake_pads')"
        )
    ).mappings().all()
    for row in rows:
        conn.execute(
            sa.text("UPDATE bike_components SET position = 'rear' WHERE id = :id"), {"id": row["id"]}
        )
        if row["removed_at"] is not None:
            continue
        params = {k: row[k] for k in row.keys() if k != "id"}
        # Den Vorgänger-Verweis nicht kopieren: Die Historie gehört zu „hinten“.
        params["replaces_id"] = None
        new_id = conn.execute(
            sa.text(
                f"INSERT INTO bike_components ({comp_cols}, position) VALUES ("
                ":bike_id, :kind, :label, :installed_at, :removed_at, :start_offset_km, "
                ":interval_overrides, :snoozed_until, :hidden, :inventory_pending, :replaces_id, "
                ":created_at, 'front')"
            ),
            params,
        ).lastrowid
        conn.execute(
            sa.text(
                "INSERT INTO maintenance_events "
                "(component_id, task, result, done_at, note, was_due, gold_granted, created_at) "
                "SELECT :new_id, task, result, done_at, note, was_due, 0, created_at "
                "FROM maintenance_events WHERE component_id = :old_id"
            ),
            {"new_id": new_id, "old_id": row["id"]},
        )


def downgrade() -> None:
    conn = op.get_bind()
    # Die „vorn“-Zwillinge wieder entfernen (Einträge hängen per CASCADE dran,
    # SQLite braucht dafür aber PRAGMA foreign_keys — darum ausdrücklich).
    conn.execute(sa.text(
        "DELETE FROM maintenance_events WHERE component_id IN "
        "(SELECT id FROM bike_components WHERE position = 'front')"
    ))
    conn.execute(sa.text("DELETE FROM bike_components WHERE position = 'front'"))
    op.drop_column('users', 'workshop_reminders')
    with op.batch_alter_table('bike_components', schema=None) as batch_op:
        batch_op.drop_column('position')
