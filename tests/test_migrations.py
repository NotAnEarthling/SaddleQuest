"""Migrationen gegen die Modelle — der Drift-Waechter.

Der Kern-Test ist `test_migrationen_treffen_die_modelle`: Er faehrt die
Migrationen auf eine leere DB und laesst Alembic das Ergebnis gegen
`Base.metadata` diffen. Ein leerer Diff heisst: Was die Migrationen bauen, ist
exakt das, was der Code erwartet. Wer kuenftig eine Spalte in models.py
ergaenzt und die Revision vergisst, faellt hier auf — genau die Luecke, die
frueher `_ensure_new_columns()` von Hand stopfen musste.

Laeuft auf SQLite — derselben Datenbank wie in Produktion. Der Lauf beweist
zusaetzlich, dass die Migrationen den Dialekt ohne ALTER COLUMN vertragen.
"""

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import inspect

from saddlequest.db.migrate import upgrade_head
from saddlequest.db.models import Base
from saddlequest.db.session import make_engine


def _migrated_engine(tmp_path):
    url = f"sqlite:///{tmp_path / 'migrated.db'}"
    upgrade_head(url)
    return make_engine(url)


def test_migrationen_treffen_die_modelle(tmp_path):
    engine = _migrated_engine(tmp_path)
    with engine.connect() as connection:
        context = MigrationContext.configure(connection)
        diff = compare_metadata(context, Base.metadata)
    assert diff == [], f"Schema weicht von models.py ab: {diff}"


def test_baseline_legt_beide_tabellen_an(tmp_path):
    engine = _migrated_engine(tmp_path)
    assert set(inspect(engine).get_table_names()) >= {"users", "rides"}


def test_baseline_enthaelt_die_frueheren_mini_migrationen(tmp_path):
    """Die Spalten, die bis hierher nur per ALTER TABLE nachgezogen wurden.

    Explizit statt nur ueber den Metadaten-Diff: Diese sieben sind der Grund,
    warum die Baseline ueberhaupt heikel war (PROJECT-Auftrag Punkt 3).
    """
    engine = _migrated_engine(tmp_path)
    inspector = inspect(engine)
    ride_columns = {col["name"] for col in inspector.get_columns("rides")}
    user_columns = {col["name"] for col in inspector.get_columns("users")}
    assert ride_columns >= {
        "rpe",
        "skill_points",
        "score_source",
        "best_20min_hr",
        "new_gravel_m",
    }
    assert user_columns >= {"focus", "explored_cells"}


def test_upgrade_head_ist_idempotent(tmp_path):
    """Der Pi baut alle 2 min neu und faehrt `migrate` bei jedem Start."""
    url = f"sqlite:///{tmp_path / 'twice.db'}"
    upgrade_head(url)
    upgrade_head(url)  # darf nicht werfen
    engine = make_engine(url)
    assert "users" in inspect(engine).get_table_names()


def test_werkstatt_migration_teilt_reifen_und_belaege_in_vorn_und_hinten(tmp_path):
    """Bestehende Reifen/Beläge werden zu „hinten" plus Zwilling „vorn" mit
    kopiertem Serviceheft (ohne Gold); ausgebaute Teile bleiben einzeln."""
    from alembic import command
    from sqlalchemy import text

    from saddlequest.db.migrate import alembic_config

    url = f"sqlite:///{tmp_path / 'split.db'}"
    config = alembic_config(url)
    command.upgrade(config, "f56b6b914410")
    engine = make_engine(url)
    with engine.begin() as conn:
        conn.execute(text(
            "INSERT INTO users (id, name, rider_weight_kg, sex, birth_year, explored_cells) "
            "VALUES (1, 'MaxMuster', 70, 'male', 1990, '[]')"
        ))
        conn.execute(text(
            "INSERT INTO bikes (id, user_id, name, bike_type, bike_weight_kg) "
            "VALUES (1, 1, 'Gravel', 'gravel', 10)"
        ))
        for cid, kind, removed in ((1, 'tires', None), (2, 'brake_pads', None), (3, 'chain', None),
                                   (4, 'tires', '2026-12-10 00:00:00')):
            conn.execute(text(
                "INSERT INTO bike_components (id, bike_id, kind, installed_at, removed_at, "
                "start_offset_km, hidden, inventory_pending, created_at) VALUES "
                "(:id, 1, :kind, '2026-12-01 00:00:00', :removed, 250, 0, 0, '2026-12-01 00:00:00')"
            ), {"id": cid, "kind": kind, "removed": removed})
        conn.execute(text(
            "INSERT INTO maintenance_events (component_id, task, result, done_at, was_due, "
            "gold_granted, created_at) VALUES (1, 'check', 'ok', '2026-12-20 00:00:00', 1, 3, "
            "'2026-12-20 00:00:00')"
        ))
    engine.dispose()

    command.upgrade(config, "head")
    engine = make_engine(url)
    with engine.connect() as conn:
        comps = conn.execute(text(
            "SELECT id, kind, position, start_offset_km, removed_at FROM bike_components ORDER BY id"
        )).all()
        events = conn.execute(text(
            "SELECT component_id, gold_granted FROM maintenance_events ORDER BY component_id"
        )).all()
        reminders = conn.execute(text("SELECT workshop_reminders FROM users")).scalar_one()
    by = {(c.kind, c.position, c.removed_at is None): c for c in comps}
    assert ("tires", "rear", True) in by and ("tires", "front", True) in by
    assert ("brake_pads", "rear", True) in by and ("brake_pads", "front", True) in by
    assert ("chain", None, True) in by
    assert ("tires", "rear", False) in by  # ausgebaut: kein Zwilling
    assert len(comps) == 6
    assert by[("tires", "front", True)].start_offset_km == 250
    front_id = by[("tires", "front", True)].id
    assert (1, 3) in events and (front_id, 0) in events
    assert reminders == 1
