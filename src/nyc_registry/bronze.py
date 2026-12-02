"""The Bronze store: every Fetch as an object (S3 API) plus one metadata row (ADR 0001).

Append-only. Objects are content-addressed (`<source_id>/sha256/<hash>`, after
`Settings.bronze_key_prefix`), so a Fetch whose
content equals an earlier one adds a metadata row and no new object. There is no update
or delete here, and `bronze.fetch` has a trigger that rejects both.
"""

import hashlib
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from types_boto3_s3 import S3Client

from nyc_registry.db import Connection, Jsonb, sql
from nyc_registry.fetcher import FetchRequest, FetchResponse
from nyc_registry.storage import get_object, put_object_if_absent
from nyc_registry.warehouse import Schemas


@dataclass(frozen=True)
class FetchRecord:
    """One Fetch as recorded in Bronze."""

    fetch_id: uuid.UUID
    source_id: str
    url: str
    request_params: dict[str, Any]
    fetched_at: datetime
    content_sha256: str
    object_key: str


@dataclass(frozen=True)
class RecordedFetch:
    record: FetchRecord
    stored_object: bool
    """A new object was written (no earlier Fetch had these bytes)."""
    unchanged: bool
    """The content hash equals the previous Fetch of the same request."""


class BronzeStore:
    def __init__(
        self,
        conn: Connection,
        s3: S3Client,
        schemas: Schemas,
        *,
        bucket: str,
        key_prefix: str = "",
    ) -> None:
        self._conn = conn
        self._s3 = s3
        self._bucket = bucket
        self._key_prefix = key_prefix
        self._table = sql.Identifier(schemas.bronze, "fetch")

    def object_key(self, source_id: str, content_sha256: str) -> str:
        return f"{self._key_prefix}{source_id}/sha256/{content_sha256}"

    def record_fetch(
        self,
        *,
        source_id: str,
        run_id: uuid.UUID,
        response: FetchResponse,
        collector_version: str,
    ) -> RecordedFetch:
        """Store the response bytes (unless already stored) and add one metadata row."""
        sha256 = hashlib.sha256(response.body).hexdigest()
        key = self.object_key(source_id, sha256)
        previous = self.latest_fetch(source_id, response.request)
        # The object first: a row must never point to an object that is not there.
        stored = put_object_if_absent(
            self._s3, self._bucket, key, response.body, content_type=response.content_type
        )
        record = FetchRecord(
            fetch_id=uuid.uuid4(),
            source_id=source_id,
            url=response.request.url,
            request_params=dict(response.request.params),
            fetched_at=response.fetched_at,
            content_sha256=sha256,
            object_key=key,
        )
        with self._conn.transaction():
            self._conn.execute(
                sql.SQL(
                    "INSERT INTO {table} (fetch_id, source_id, run_id, url, request_params,"
                    " fetched_at, http_status, content_sha256, content_length, content_type,"
                    " object_key, etag, last_modified, collector_version)"
                    " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"
                ).format(table=self._table),
                (
                    record.fetch_id,
                    source_id,
                    run_id,
                    record.url,
                    Jsonb(record.request_params),
                    record.fetched_at,
                    response.status,
                    sha256,
                    len(response.body),
                    response.content_type,
                    key,
                    response.etag,
                    response.last_modified,
                    collector_version,
                ),
            )
        unchanged = previous is not None and previous.content_sha256 == sha256
        return RecordedFetch(record=record, stored_object=stored, unchanged=unchanged)

    def latest_fetch(self, source_id: str, request: FetchRequest) -> FetchRecord | None:
        """The most recent Fetch of exactly this request (URL and parameters), if any."""
        row = self._conn.execute(
            sql.SQL(
                "SELECT fetch_id, source_id, url, request_params, fetched_at, content_sha256,"
                " object_key FROM {table}"
                " WHERE source_id = %s AND url = %s AND request_params = %s"
                " ORDER BY fetched_at DESC, fetch_id LIMIT 1"
            ).format(table=self._table),
            (source_id, request.url, Jsonb(dict(request.params))),
        ).fetchone()
        if row is None:
            return None
        return FetchRecord(*row)

    def read(self, record: FetchRecord) -> bytes:
        """The original response bytes of a Fetch."""
        return get_object(self._s3, self._bucket, record.object_key)
