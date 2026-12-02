"""The collector HTTP client: the only module that imports httpx (ADR 0006).

A simple fetcher for now: generic User-Agent from configuration, a timeout, and retries
with exponential backoff on transport errors, 429 and 5xx. The full politeness rules
(robots.txt, Content-Signal, Retry-After, per-host delay, circuit breaker, conditional
requests) come with #15 and belong here too.
"""

import logging
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime

import httpx

from nyc_registry.config import Settings

log = logging.getLogger(__name__)

RETRYABLE_STATUSES = frozenset({429, 500, 502, 503, 504})


class FetchError(RuntimeError):
    """A request failed: a non-success status, or retries ran out."""


@dataclass(frozen=True)
class FetchRequest:
    """One request to a Source. `params` are stored with the Fetch; `headers` are not,
    because they may carry secrets such as an app token."""

    url: str
    params: Mapping[str, str] = field(default_factory=dict)
    headers: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class FetchResponse:
    request: FetchRequest
    fetched_at: datetime
    status: int
    body: bytes
    content_type: str | None
    etag: str | None
    last_modified: str | None


def utc_now() -> datetime:
    return datetime.now(UTC)


class Fetcher:
    """Fetches requests for Sources; returns the response or raises FetchError."""

    def __init__(
        self,
        settings: Settings,
        *,
        sleep: Callable[[float], None] | None = None,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self._max_attempts = settings.fetch_max_attempts
        self._backoff = settings.fetch_backoff_seconds
        self._sleep = sleep or time.sleep
        self._clock = clock
        self._client = httpx.Client(
            headers={"User-Agent": settings.user_agent},
            timeout=settings.http_timeout_seconds,
            follow_redirects=False,
        )

    def __enter__(self) -> "Fetcher":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        self._client.close()

    def fetch(self, request: FetchRequest) -> FetchResponse:
        for attempt in range(1, self._max_attempts + 1):
            fetched_at = self._clock()
            try:
                response = self._client.get(
                    request.url, params=dict(request.params), headers=dict(request.headers)
                )
            except httpx.TransportError as error:
                reason = f"{type(error).__name__}: {error}"
            else:
                if response.is_success:
                    return FetchResponse(
                        request=request,
                        fetched_at=fetched_at,
                        status=response.status_code,
                        body=response.content,
                        content_type=response.headers.get("content-type"),
                        etag=response.headers.get("etag"),
                        last_modified=response.headers.get("last-modified"),
                    )
                reason = f"HTTP {response.status_code}"
                if response.status_code not in RETRYABLE_STATUSES:
                    raise FetchError(f"GET {request.url} failed: {reason}")
            if attempt == self._max_attempts:
                raise FetchError(
                    f"GET {request.url} failed after {attempt} attempts; last error: {reason}"
                )
            delay = self._backoff * 2 ** (attempt - 1)
            log.warning(
                "fetch failed, retrying",
                extra={"url": request.url, "attempt": attempt, "reason": reason, "delay": delay},
            )
            self._sleep(delay)
        raise AssertionError("unreachable")  # the loop always returns or raises
