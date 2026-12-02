"""Bronze is append-only (ADR 0001): no code path updates or deletes a Bronze object or row."""

import re
from pathlib import Path

import pytest

from conftest import Harness
from fake_http import NTA_PATH, nta_reply
from nyc_registry.db import DatabaseError, sql
from nyc_registry.pipeline import run_source

SRC = Path(__file__).resolve().parents[1] / "src" / "nyc_registry"

# S3 calls that remove or replace objects. Writing goes through put_object_if_absent only.
S3_DESTRUCTIVE = re.compile(r"\b(delete_object|delete_objects|delete_bucket|copy_object)\b")
# The SQL verb that starts each statement string, such as "INSERT INTO {table} ...".
SQL_VERB = re.compile(r'"(SELECT|INSERT|UPDATE|DELETE|TRUNCATE|DROP|ALTER|MERGE)\b')

# The smoke check removes the one throwaway object it writes under `_smoke/` to prove the
# bucket accepts writes; that object is never part of Bronze.
ALLOWED = {("smoke.py", "delete_object")}


def source_files() -> list[Path]:
    return sorted(SRC.rglob("*.py"))


def test_no_source_module_deletes_or_replaces_bronze_objects() -> None:
    found = {
        (path.name, match)
        for path in source_files()
        for match in S3_DESTRUCTIVE.findall(path.read_text(encoding="utf-8"))
    }
    assert found <= ALLOWED, f"Bronze objects must never be deleted or replaced: {found - ALLOWED}"


def test_only_the_bronze_store_and_the_ddl_name_the_bronze_schema() -> None:
    naming = {p.name for p in source_files() if "schemas.bronze" in p.read_text(encoding="utf-8")}
    assert naming == {"bronze.py", "warehouse.py"}


def test_the_bronze_store_only_inserts_and_selects() -> None:
    verbs = set(SQL_VERB.findall((SRC / "bronze.py").read_text(encoding="utf-8")))
    assert verbs == {"INSERT", "SELECT"}


def test_the_put_never_overwrites_an_existing_object() -> None:
    storage = (SRC / "storage.py").read_text(encoding="utf-8")
    assert storage.count("put_object(") == 1
    assert "if object_exists(client, bucket, key):" in storage
    assert 'IfNoneMatch="*"' in storage


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE {table} SET http_status = 500",
        "DELETE FROM {table}",
        "TRUNCATE {table}",
    ],
)
def test_the_database_rejects_changes_to_fetch_rows(harness: Harness, statement: str) -> None:
    harness.server.routes[NTA_PATH] = [nta_reply()]
    run_source("nta_2020", harness.settings)
    table = sql.Identifier(harness.schemas.bronze, "fetch")
    with harness.connect() as conn:
        with pytest.raises(DatabaseError, match="append-only"):
            conn.execute(sql.SQL(statement).format(table=table))
        assert conn.execute(sql.SQL("SELECT count(*) FROM {}").format(table)).fetchone() == (1,)
