"""2020 NTAs end to end: fake Socrata -> Bronze -> Silver -> dbt `scope_nta` (Seam 1)."""

import hashlib
import json
import logging
from datetime import timedelta
from typing import Any

import pytest

from conftest import Harness
from fake_http import FIXTURES, NTA_PATH, Reply, nta_reply
from nyc_registry.db import sql
from nyc_registry.fetcher import FetchError, utc_now
from nyc_registry.pipeline import run_pipeline, run_source
from nyc_registry.sources import TermsNotApprovedError, load_registry
from nyc_registry.storage import get_object, s3_client

RECORDED = (FIXTURES / "nta_2020" / "scope.geojson").read_bytes()
RECORDED_HEADERS = json.loads((FIXTURES / "nta_2020" / "scope.headers.json").read_text())
SCOPE = ["MN0701", "MN0702", "MN0703", "QN0201"]


def rows(h: Harness, query: str, schema: str, table: str) -> list[tuple[Any, ...]]:
    with h.connect() as conn:
        statement = sql.SQL(query).format(table=sql.Identifier(schema, table))
        return conn.execute(statement).fetchall()


def fetch_rows(h: Harness) -> list[tuple[Any, ...]]:
    return rows(
        h,
        "SELECT url, request_params, http_status, content_sha256, content_length, object_key,"
        " etag, last_modified, collector_version, fetched_at FROM {table} ORDER BY fetched_at",
        h.schemas.bronze,
        "fetch",
    )


def run_rows(h: Harness) -> list[tuple[Any, ...]]:
    return rows(
        h,
        "SELECT source_id, collected, items_fetched, items_new, items_unchanged, status, error,"
        " ended_at IS NOT NULL FROM {table} ORDER BY started_at",
        h.schemas.observability,
        "pipeline_runs",
    )


def scope_nta(h: Harness) -> list[tuple[Any, ...]]:
    return rows(
        h,
        "SELECT nta_code, nta_name, borough_name, GeometryType(geometry), ST_SRID(geometry),"
        " source_id FROM {table} ORDER BY nta_code",
        h.schemas.silver,
        "scope_nta",
    )


def test_clean_run_fills_bronze_silver_and_scope_nta(harness: Harness) -> None:
    harness.server.routes[NTA_PATH] = [nta_reply()]

    assert run_pipeline(harness.settings) is True

    (request,) = harness.server.requests_to(NTA_PATH)
    assert request.query["$where"] == "nta2020 in ('MN0701', 'MN0702', 'MN0703', 'QN0201')"
    assert request.headers["User-Agent"] == harness.settings.user_agent

    sha256 = hashlib.sha256(RECORDED).hexdigest()
    (fetch,) = fetch_rows(harness)
    url, params, status, digest, length, key, etag, last_modified, version, fetched_at = fetch
    assert url == f"{harness.server.url}{NTA_PATH}"
    assert params == request.query
    assert (status, digest, length) == (200, sha256, len(RECORDED))
    assert (etag, last_modified) == (RECORDED_HEADERS["ETag"], RECORDED_HEADERS["Last-Modified"])
    assert version == "nta_2020/1"
    assert fetched_at is not None
    assert harness.bronze_keys() == [key]
    assert key == f"{harness.settings.bronze_key_prefix}nta_2020/sha256/{sha256}"
    client = s3_client(harness.settings)
    assert get_object(client, harness.settings.bronze_bucket, key) == RECORDED

    assert run_rows(harness) == [("nta_2020", True, 1, 1, 0, "succeeded", None, True)]

    polygon = ("MULTIPOLYGON", 4326, "nta_2020")
    assert scope_nta(harness) == [
        ("MN0701", "Upper West Side-Lincoln Square", "Manhattan", *polygon),
        ("MN0702", "Upper West Side (Central)", "Manhattan", *polygon),
        ("MN0703", "Upper West Side-Manhattan Valley", "Manhattan", *polygon),
        ("QN0201", "Long Island City-Hunters Point", "Queens", *polygon),
    ]


def test_scope_nta_column_types_match_its_contract(harness: Harness) -> None:
    harness.server.routes[NTA_PATH] = [nta_reply()]
    assert run_pipeline(harness.settings) is True
    with harness.connect() as conn:
        types = conn.execute(
            "SELECT a.attname, format_type(a.atttypid, a.atttypmod) FROM pg_attribute a"
            " WHERE a.attrelid = %s::regclass AND a.attnum > 0 AND NOT a.attisdropped"
            " ORDER BY a.attnum",
            (f'"{harness.schemas.silver}".scope_nta',),
        ).fetchall()
    assert types == [
        ("nta_code", "text"),
        ("nta_name", "text"),
        ("borough_name", "text"),
        ("geometry", "geometry(MultiPolygon,4326)"),
        ("source_id", "text"),
        ("fetched_at", "timestamp with time zone"),
    ]


def test_repeat_run_with_identical_content_adds_a_fetch_row_but_no_object(
    harness: Harness,
) -> None:
    harness.server.routes[NTA_PATH] = [nta_reply()]

    first = run_source("nta_2020", harness.settings)
    second = run_source("nta_2020", harness.settings)

    assert (first.items_new, first.items_unchanged) == (1, 0)
    assert (second.items_new, second.items_unchanged) == (0, 1)
    fetches = fetch_rows(harness)
    assert len(fetches) == 2
    assert fetches[0][3] == fetches[1][3]  # same content hash
    assert fetches[0][9] < fetches[1][9]  # two distinct fetch times
    assert len(harness.bronze_keys()) == 1
    assert run_rows(harness) == [
        ("nta_2020", True, 1, 1, 0, "succeeded", None, True),
        ("nta_2020", True, 1, 0, 1, "succeeded", None, True),
    ]
    assert rows(harness, "SELECT count(*) FROM {table}", harness.schemas.silver, "nta_2020") == [
        (4,)
    ]


def test_a_source_that_is_not_due_is_rebuilt_from_bronze_without_a_request(
    harness: Harness,
) -> None:
    harness.server.routes[NTA_PATH] = [nta_reply()]
    run_source("nta_2020", harness.settings)
    harness.server.received.clear()

    assert run_pipeline(harness.settings, now=utc_now() + timedelta(days=1)) is True

    assert harness.server.requests_to(NTA_PATH) == []
    assert len(fetch_rows(harness)) == 1
    assert run_rows(harness)[-1] == ("nta_2020", False, 0, 0, 0, "succeeded", None, True)
    assert [row[0] for row in scope_nta(harness)] == SCOPE


def test_a_source_is_due_again_once_its_cadence_has_passed(harness: Harness) -> None:
    harness.server.routes[NTA_PATH] = [nta_reply()]
    run_source("nta_2020", harness.settings)
    cadence = load_registry()["nta_2020"].refresh_cadence_days

    assert run_pipeline(harness.settings, now=utc_now() + timedelta(days=cadence)) is True

    assert len(harness.server.requests_to(NTA_PATH)) == 2
    assert run_rows(harness)[-1][:5] == ("nta_2020", True, 1, 0, 1)


def test_a_source_that_is_not_approved_is_refused_before_any_request(harness: Harness) -> None:
    harness.server.routes[NTA_PATH] = [nta_reply()]
    registry = dict(load_registry())
    registry["nta_2020"] = registry["nta_2020"].model_copy(update={"terms_status": "pending"})

    with pytest.raises(TermsNotApprovedError, match="nta_2020"):
        run_source("nta_2020", harness.settings, registry=registry)

    assert harness.server.received == []
    assert fetch_rows(harness) == []
    ((source_id, _, *_, status, error, ended),) = run_rows(harness)
    assert (source_id, status, ended) == ("nta_2020", "failed", True)
    assert "Terms Status is 'pending'" in error


def test_a_failed_fetch_is_logged_with_source_and_run_id_and_propagated(
    harness: Harness, caplog: pytest.LogCaptureFixture
) -> None:
    harness.server.routes[NTA_PATH] = [Reply(404, b"not found")]

    with caplog.at_level(logging.ERROR), pytest.raises(FetchError, match="404"):
        run_source("nta_2020", harness.settings)

    (record,) = [r for r in caplog.records if r.getMessage() == "source run failed"]
    assert record.__dict__["source"] == "nta_2020"
    ((*_, status, error, _),) = run_rows(harness)
    assert record.__dict__["run_id"]
    assert status == "failed"
    assert "HTTP 404" in error
    assert fetch_rows(harness) == []


def test_the_pipeline_reports_failure_when_a_source_fails(harness: Harness) -> None:
    harness.server.routes[NTA_PATH] = [Reply(500, b"oops")]

    assert run_pipeline(harness.settings) is False

    assert run_rows(harness)[-1][5] == "failed"
