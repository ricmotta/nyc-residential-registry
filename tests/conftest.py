"""End-to-end test harness (spec #8, Seam 1).

Tests run against real PostgreSQL + PostGIS and SeaweedFS in containers: the local
environment (`docker compose up -d`) on a laptop, the same Compose services in CI. Each
test gets its own schema prefix and Bronze key prefix, so it never sees or changes real
Bronze, and a fake HTTP server that replays recorded Source responses. Nothing calls a
real Source (ADR 0007).

Cleanup below deletes only what the test itself created, under its unique prefixes.
"""

import uuid
from collections.abc import Iterator
from dataclasses import dataclass

import pytest

from fake_http import FakeServer
from nyc_registry.config import Settings
from nyc_registry.db import Connection, connect, sql
from nyc_registry.storage import ensure_bucket, s3_client
from nyc_registry.warehouse import Schemas


@dataclass(frozen=True)
class Harness:
    settings: Settings
    schemas: Schemas
    server: FakeServer

    def connect(self) -> Connection:
        return connect(self.settings, connect_timeout=10, autocommit=True)

    def bronze_keys(self) -> list[str]:
        client = s3_client(self.settings)
        pages = client.get_paginator("list_objects_v2").paginate(
            Bucket=self.settings.bronze_bucket, Prefix=self.settings.bronze_key_prefix
        )
        return [item["Key"] for page in pages for item in page.get("Contents", [])]


def _drop_test_schemas(settings: Settings) -> None:
    with connect(settings, connect_timeout=10, autocommit=True) as conn:
        rows = conn.execute(
            "SELECT nspname FROM pg_namespace WHERE starts_with(nspname, %s)",
            (settings.schema_prefix,),
        ).fetchall()
        for (name,) in rows:
            conn.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(name)))


@pytest.fixture
def harness() -> Iterator[Harness]:
    tag = uuid.uuid4().hex[:10]
    with FakeServer().running() as server:
        # Everything else comes from the environment and .env, as in the real pipeline.
        settings = Settings(  # type: ignore[call-arg]
            schema_prefix=f"test_{tag}_",
            bronze_key_prefix=f"_test/{tag}/",
            socrata_base_url=server.url,
            socrata_app_token=None,
            fetch_backoff_seconds=0,
        )
        assert settings.schema_prefix and settings.bronze_key_prefix  # never real Bronze
        ensure_bucket(s3_client(settings), settings.bronze_bucket)
        harness = Harness(settings, Schemas.from_settings(settings), server)
        try:
            yield harness
        finally:
            client = s3_client(settings)
            for key in harness.bronze_keys():
                client.delete_object(Bucket=settings.bronze_bucket, Key=key)
            _drop_test_schemas(settings)
