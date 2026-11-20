import pytest
from app.database import engine
from sqlalchemy.exc import DBAPIError


@pytest.mark.parametrize("table", ["academic_imports", "academic_changes"])
def test_academic_journal_rejects_direct_mutations(table):
    with engine.connect() as connection:
        for statement in (
            f"UPDATE {table} SET account_id = account_id",
            f"DELETE FROM {table}",
            f"TRUNCATE {table} CASCADE",
        ):
            with pytest.raises(DBAPIError, match="append-only"), connection.begin_nested():
                connection.exec_driver_sql(statement)
