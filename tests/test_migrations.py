"""Migrationen gegen die Modelle — der Drift-Waechter.

Der Kern-Test ist `test_migrationen_treffen_die_modelle`: Er faehrt die
Migrationen auf eine leere DB und laesst Alembic das Ergebnis gegen
`Base.metadata` diffen. Ein leerer Diff heisst: Was die Migrationen bauen, ist
exakt das, was der Code erwartet. Wer kuenftig eine Spalte in models.py
ergaenzt und die Revision vergisst, faellt hier auf — genau die Luecke, die
frueher `_ensure_new_columns()` von Hand stopfen musste.

Laeuft auf SQLite. Produktiv steht Postgres (Pi), aber die Baseline ist reines
CREATE TABLE; der SQLite-Lauf beweist zusaetzlich, dass die Migrationen den
Dialekt ohne ALTER COLUMN vertragen.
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
