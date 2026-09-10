from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations


def load_migration() -> ModuleType:
    path = Path(__file__).resolve().parents[1] / "alembic" / "versions" / "0030_taf_preferences.py"
    spec = importlib.util.spec_from_file_location("taf_preferences_migration_0030", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_taf_migration_is_additive_reversible_and_constrained() -> None:
    engine = sa.create_engine("sqlite+pysqlite:///:memory:")
    with engine.connect() as connection:
        connection.exec_driver_sql("CREATE TABLE accounts (id VARCHAR(36) PRIMARY KEY)")
        connection.exec_driver_sql(
            "CREATE TABLE leaderboard_profiles (account_id VARCHAR(36) PRIMARY KEY)"
        )
        connection.exec_driver_sql("INSERT INTO accounts (id) VALUES ('account-1')")
        connection.exec_driver_sql("INSERT INTO leaderboard_profiles (account_id) VALUES ('account-1')")
        migration = load_migration()
        assert migration.revision == "0030"
        assert migration.down_revision == "0029"
        migration.op = Operations(MigrationContext.configure(connection))

        migration.upgrade()
        connection.commit()

        inspector = sa.inspect(connection)
        assert "taf_preferences" in inspector.get_table_names()
        assert {column["name"] for column in inspector.get_columns("taf_preferences")} == {
            "account_id",
            "taf_code",
            "preference_rank",
            "created_at",
            "updated_at",
        }
        assert inspector.get_pk_constraint("taf_preferences")["constrained_columns"] == [
            "account_id",
            "taf_code",
        ]
        assert {unique["name"] for unique in inspector.get_unique_constraints("taf_preferences")} >= {
            "uq_taf_preferences_account_rank",
        }
        assert inspector.get_foreign_keys("taf_preferences")[0]["referred_table"] == "accounts"
        assert connection.exec_driver_sql("SELECT count(*) FROM leaderboard_profiles").scalar_one() == 1

        connection.exec_driver_sql(
            "INSERT INTO taf_preferences "
            "(account_id, taf_code, preference_rank, created_at, updated_at) "
            "VALUES ('account-1', 'NetCloud', 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
        )
        connection.commit()
        with pytest.raises(sa.exc.IntegrityError):
            connection.exec_driver_sql(
                "INSERT INTO taf_preferences "
                "(account_id, taf_code, preference_rank, created_at, updated_at) "
                "VALUES ('account-1', 'Cyber', 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
            )
        connection.rollback()

        migration.downgrade()

        assert "taf_preferences" not in sa.inspect(connection).get_table_names()
        assert {"accounts", "leaderboard_profiles"}.issubset(sa.inspect(connection).get_table_names())


def test_taf_migration_rejects_unknown_code_and_invalid_rank() -> None:
    engine = sa.create_engine("sqlite+pysqlite:///:memory:")
    with engine.connect() as connection:
        connection.exec_driver_sql("CREATE TABLE accounts (id VARCHAR(36) PRIMARY KEY)")
        connection.exec_driver_sql("INSERT INTO accounts (id) VALUES ('account-1')")
        migration = load_migration()
        migration.op = Operations(MigrationContext.configure(connection))
        migration.upgrade()
        connection.commit()

        for code, rank in (("Other", 1), ("NetCloud", 0), ("NetCloud", 11)):
            with pytest.raises(sa.exc.IntegrityError):
                connection.exec_driver_sql(
                    "INSERT INTO taf_preferences "
                    "(account_id, taf_code, preference_rank, created_at, updated_at) "
                    "VALUES (?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                    ("account-1", code, rank),
                )
            connection.rollback()
