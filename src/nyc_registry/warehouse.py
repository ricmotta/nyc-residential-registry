"""Database schemas and the tables written by Python (dbt owns everything else).

- `bronze.fetch`: one metadata row per Fetch; the bytes live in object storage. Append-only:
  a trigger rejects UPDATE, DELETE and TRUNCATE, so no code path can change history.
- `observability.pipeline_runs`: one row per pipeline run and Source.
- `silver.nta_2020`: the 2020 NTA polygons, rebuilt from the latest Bronze Fetch.

Every schema name carries `Settings.schema_prefix` (empty in the real environment).
"""

from dataclasses import dataclass

from nyc_registry.config import Settings
from nyc_registry.db import Connection, sql


@dataclass(frozen=True)
class Schemas:
    bronze: str
    silver: str
    observability: str

    @classmethod
    def from_settings(cls, settings: Settings) -> "Schemas":
        prefix = settings.schema_prefix
        return cls(
            bronze=f"{prefix}bronze",
            silver=f"{prefix}silver",
            observability=f"{prefix}observability",
        )


_DDL = """
CREATE SCHEMA IF NOT EXISTS {bronze};
CREATE SCHEMA IF NOT EXISTS {silver};
CREATE SCHEMA IF NOT EXISTS {observability};

CREATE TABLE IF NOT EXISTS {bronze}.fetch (
    fetch_id          uuid        PRIMARY KEY,
    source_id         text        NOT NULL,
    run_id            uuid        NOT NULL,
    url               text        NOT NULL,
    request_params    jsonb       NOT NULL,
    fetched_at        timestamptz NOT NULL,
    http_status       integer     NOT NULL,
    content_sha256    text        NOT NULL CHECK (content_sha256 ~ '^[0-9a-f]{{64}}$'),
    content_length    bigint      NOT NULL,
    content_type      text,
    object_key        text        NOT NULL,
    etag              text,
    last_modified     text,
    collector_version text        NOT NULL
);
CREATE INDEX IF NOT EXISTS fetch_source_request_idx
    ON {bronze}.fetch (source_id, url, fetched_at);

CREATE OR REPLACE FUNCTION {bronze}.reject_change() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Bronze is append-only: % on %.% is not allowed',
        TG_OP, TG_TABLE_SCHEMA, TG_TABLE_NAME;
END;
$$;
CREATE OR REPLACE TRIGGER fetch_append_only
    BEFORE UPDATE OR DELETE ON {bronze}.fetch
    FOR EACH ROW EXECUTE FUNCTION {bronze}.reject_change();
CREATE OR REPLACE TRIGGER fetch_no_truncate
    BEFORE TRUNCATE ON {bronze}.fetch
    FOR EACH STATEMENT EXECUTE FUNCTION {bronze}.reject_change();

CREATE TABLE IF NOT EXISTS {observability}.pipeline_runs (
    run_id          uuid        NOT NULL,
    source_id       text        NOT NULL,
    started_at      timestamptz NOT NULL,
    ended_at        timestamptz,
    collected       boolean     NOT NULL,
    items_fetched   integer     NOT NULL DEFAULT 0,
    items_new       integer     NOT NULL DEFAULT 0,
    items_unchanged integer     NOT NULL DEFAULT 0,
    status          text        NOT NULL CHECK (status IN ('running', 'succeeded', 'failed')),
    error           text,
    PRIMARY KEY (run_id, source_id)
);

CREATE TABLE IF NOT EXISTS {silver}.nta_2020 (
    nta_code     text                        PRIMARY KEY,
    nta_name     text                        NOT NULL,
    borough_name text                        NOT NULL,
    geometry     geometry(MultiPolygon, 4326) NOT NULL,
    source_id    text                        NOT NULL,
    fetch_id     uuid                        NOT NULL,
    fetched_at   timestamptz                 NOT NULL
);
"""


def ensure_tables(conn: Connection, schemas: Schemas) -> None:
    """Create the schemas and Python-written tables if missing. Safe to run every time."""
    statement = sql.SQL(_DDL).format(
        bronze=sql.Identifier(schemas.bronze),
        silver=sql.Identifier(schemas.silver),
        observability=sql.Identifier(schemas.observability),
    )
    with conn.transaction():
        conn.execute(statement)
