"""The pipeline runner and the single pipeline command (ADR 0010).

`run_source` is the one entry point "run Source X", used by tests and later by Airflow:
it checks the terms gate, collects the Source into Bronze (when asked), rebuilds the
Source's Silver tables from Bronze and records one `pipeline_runs` row.

`uv run python -m nyc_registry.pipeline` collects every `approved` Source that is due
under its cadence, rebuilds Silver from Bronze for each, then runs `dbt build`. It exits
non-zero on any failure. Logs are JSON lines on stderr.
"""

import logging
import os
import subprocess
import sys
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from types_boto3_s3 import S3Client

from nyc_registry import logs
from nyc_registry.bronze import BronzeStore
from nyc_registry.collectors import Collector, collectors
from nyc_registry.config import Settings
from nyc_registry.db import Connection, connect, sql
from nyc_registry.fetcher import Fetcher, utc_now
from nyc_registry.sources import Source, load_registry, require_approved
from nyc_registry.storage import ensure_bucket, s3_client
from nyc_registry.warehouse import Schemas, ensure_tables

log = logging.getLogger(__name__)

DBT_PROJECT_DIR = Path(__file__).resolve().parents[2] / "dbt"


class UnknownSourceError(LookupError):
    """The Source is not in the registry, or has no collector yet."""


class DbtError(RuntimeError):
    """A dbt command exited non-zero."""


@dataclass(frozen=True)
class SourceRun:
    """What one run of one Source did, as recorded in `pipeline_runs`."""

    run_id: uuid.UUID
    source_id: str
    collected: bool
    items_fetched: int
    items_new: int
    items_unchanged: int
    silver_rows: int


def _record_start(
    conn: Connection, schemas: Schemas, run_id: uuid.UUID, source_id: str, collect: bool
) -> None:
    with conn.transaction():
        conn.execute(
            sql.SQL(
                "INSERT INTO {table} (run_id, source_id, started_at, collected, status)"
                " VALUES (%s, %s, now(), %s, 'running')"
            ).format(table=sql.Identifier(schemas.observability, "pipeline_runs")),
            (run_id, source_id, collect),
        )


def _record_end(
    conn: Connection,
    schemas: Schemas,
    run_id: uuid.UUID,
    source_id: str,
    *,
    counts: tuple[int, int, int],
    error: str | None,
) -> None:
    with conn.transaction():
        conn.execute(
            sql.SQL(
                "UPDATE {table} SET ended_at = now(), items_fetched = %s, items_new = %s,"
                " items_unchanged = %s, status = %s, error = %s"
                " WHERE run_id = %s AND source_id = %s"
            ).format(table=sql.Identifier(schemas.observability, "pipeline_runs")),
            (*counts, "failed" if error else "succeeded", error, run_id, source_id),
        )


def bronze_store(conn: Connection, s3: S3Client, settings: Settings) -> BronzeStore:
    return BronzeStore(
        conn,
        s3,
        Schemas.from_settings(settings),
        bucket=settings.bronze_bucket,
        key_prefix=settings.bronze_key_prefix,
    )


def _lookup(
    source_id: str, registry: Mapping[str, Source], available: Mapping[str, Collector]
) -> tuple[Source, Collector]:
    source = registry.get(source_id)
    if source is None:
        raise UnknownSourceError(f"Source '{source_id}' is not in the Source Registry")
    require_approved(source)
    collector = available.get(source_id)
    if collector is None:
        raise UnknownSourceError(f"Source '{source_id}' has no collector yet")
    return source, collector


def run_source(
    source_id: str,
    settings: Settings,
    *,
    run_id: uuid.UUID | None = None,
    collect: bool = True,
    registry: Mapping[str, Source] | None = None,
    available: Mapping[str, Collector] | None = None,
    sleep: Callable[[float], None] | None = None,
) -> SourceRun:
    """Run one Source: terms gate, collect into Bronze (if `collect`), rebuild its Silver.

    Records one `pipeline_runs` row. Any failure is logged and re-raised.
    """
    run_id = run_id or uuid.uuid4()
    context = {"source": source_id, "run_id": str(run_id)}
    schemas = Schemas.from_settings(settings)
    registry = load_registry() if registry is None else registry
    available = collectors() if available is None else available
    with connect(settings, connect_timeout=10, autocommit=True) as conn:
        ensure_tables(conn, schemas)
        _record_start(conn, schemas, run_id, source_id, collect)
        fetched = new = unchanged = 0
        try:
            source, collector = _lookup(source_id, registry, available)
            s3 = s3_client(settings)
            ensure_bucket(s3, settings.bronze_bucket)
            store = bronze_store(conn, s3, settings)
            if collect:
                log.info("collecting", extra=context)
                with Fetcher(settings, sleep=sleep) as fetcher:
                    for request in collector.requests(source, settings):
                        recorded = store.record_fetch(
                            source_id=source.id,
                            run_id=run_id,
                            response=fetcher.fetch(request),
                            collector_version=collector.version,
                        )
                        fetched += 1
                        unchanged += recorded.unchanged
                        new += not recorded.unchanged
            silver_rows = collector.load_silver(conn, schemas, store, source, settings)
        except Exception as error:
            log.exception("source run failed", extra=context)
            try:
                _record_end(
                    conn,
                    schemas,
                    run_id,
                    source_id,
                    counts=(fetched, new, unchanged),
                    error=f"{type(error).__name__}: {error}",
                )
            except Exception:
                # Never let a failure to record the failure hide the original error.
                log.exception("could not record the failed run", extra=context)
            raise
        _record_end(conn, schemas, run_id, source_id, counts=(fetched, new, unchanged), error=None)
    result = SourceRun(run_id, source_id, collect, fetched, new, unchanged, silver_rows)
    log.info(
        "source run succeeded",
        extra={
            **context,
            "collected": collect,
            "items_fetched": fetched,
            "items_new": new,
            "items_unchanged": unchanged,
            "silver_rows": silver_rows,
        },
    )
    return result


def is_due(source: Source, collector: Collector, settings: Settings, *, now: datetime) -> bool:
    """True when any of the Source's requests has no Fetch within its refresh cadence."""
    schemas = Schemas.from_settings(settings)
    cadence = timedelta(days=source.refresh_cadence_days)
    with connect(settings, connect_timeout=10, autocommit=True) as conn:
        ensure_tables(conn, schemas)
        store = bronze_store(conn, s3_client(settings), settings)
        for request in collector.requests(source, settings):
            latest = store.latest_fetch(source.id, request)
            if latest is None or now - latest.fetched_at >= cadence:
                return True
    return False


def dbt_env(settings: Settings) -> dict[str, str]:
    """The environment dbt reads (dbt/profiles.yml and the models), taken from Settings."""
    return {
        **os.environ,
        "POSTGRES_HOST": settings.postgres_host,
        "POSTGRES_PORT": str(settings.postgres_port),
        "REGISTRY_DB_NAME": settings.registry_db_name,
        "REGISTRY_DB_USER": settings.registry_db_user,
        "REGISTRY_DB_PASSWORD": settings.registry_db_password.get_secret_value(),
        "SCHEMA_PREFIX": settings.schema_prefix,
        "SCOPE_NTA_CODES": ",".join(settings.scope_nta_codes),
    }


def run_dbt(settings: Settings, *args: str) -> None:
    """Run one dbt command on the project; raise DbtError if it fails."""
    command = [
        sys.executable,
        "-m",
        "dbt.cli.main",
        *args,
        "--project-dir",
        str(DBT_PROJECT_DIR),
        "--profiles-dir",
        str(DBT_PROJECT_DIR),
    ]
    log.info("running dbt", extra={"dbt_args": list(args)})
    result = subprocess.run(command, env=dbt_env(settings), check=False)
    if result.returncode != 0:
        raise DbtError(f"dbt {' '.join(args)} exited with {result.returncode}")


def run_pipeline(
    settings: Settings,
    *,
    now: datetime | None = None,
    registry: Mapping[str, Source] | None = None,
    available: Mapping[str, Collector] | None = None,
    sleep: Callable[[float], None] | None = None,
) -> bool:
    """Collect every due `approved` Source, rebuild Silver, run `dbt build`. True if all passed.

    A failing Source does not stop the others (it keeps its last good Silver load); every
    failure is logged and makes the result False.
    """
    run_id = uuid.uuid4()
    now = now or utc_now()
    registry = load_registry() if registry is None else registry
    available = collectors() if available is None else available
    ok = True
    for source in registry.values():
        context = {"source": source.id, "run_id": str(run_id)}
        if source.terms_status != "approved":
            log.info("skipped: Terms Status is not approved", extra=context)
            continue
        collector = available.get(source.id)
        if collector is None:
            log.info("skipped: no collector yet", extra=context)
            continue
        try:
            due = is_due(source, collector, settings, now=now)
            run_source(
                source.id,
                settings,
                run_id=run_id,
                collect=due,
                registry=registry,
                available=available,
                sleep=sleep,
            )
        except Exception:
            log.exception("source failed; continuing with the others", extra=context)
            ok = False
    try:
        run_dbt(settings, "deps")
        run_dbt(settings, "build")
    except (DbtError, OSError):
        log.exception("dbt failed", extra={"run_id": str(run_id)})
        ok = False
    log.info("pipeline finished", extra={"run_id": str(run_id), "ok": ok})
    return ok


def main() -> int:
    logs.configure()
    settings = Settings()  # type: ignore[call-arg]
    return 0 if run_pipeline(settings) else 1


if __name__ == "__main__":
    sys.exit(main())
