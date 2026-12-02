"""The simple fetcher against the fake server: identification, retries and failures."""

import socket
from collections.abc import Iterator

import pytest

from fake_http import FakeServer, Reply
from nyc_registry.config import Settings
from nyc_registry.fetcher import Fetcher, FetchError, FetchRequest

SETTINGS = Settings(
    registry_db_name="registry",
    registry_db_user="registry",
    registry_db_password="pw",  # type: ignore[arg-type]
    s3_endpoint_url="http://localhost:8333",
    s3_access_key="key",  # type: ignore[arg-type]
    s3_secret_key="secret",  # type: ignore[arg-type]
    user_agent="nyc-residential-registry/9.9.9",
    fetch_max_attempts=3,
    fetch_backoff_seconds=2.0,
    http_timeout_seconds=5.0,
    _env_file=None,  # type: ignore[call-arg]
)


@pytest.fixture
def server() -> Iterator[FakeServer]:
    with FakeServer().running() as running:
        yield running


@pytest.fixture
def sleeps() -> list[float]:
    return []


@pytest.fixture
def fetcher(sleeps: list[float]) -> Iterator[Fetcher]:
    with Fetcher(SETTINGS, sleep=sleeps.append) as client:
        yield client


def test_success_returns_body_status_and_validators(server: FakeServer, fetcher: Fetcher) -> None:
    server.routes["/data"] = [
        Reply(200, b"{}", {"ETag": '"abc"', "Last-Modified": "Mon, 02 Nov 2026 19:20:20 GMT"})
    ]
    response = fetcher.fetch(FetchRequest(f"{server.url}/data", {"$limit": "10"}))
    assert (response.status, response.body) == (200, b"{}")
    assert response.etag == '"abc"'
    assert response.last_modified == "Mon, 02 Nov 2026 19:20:20 GMT"
    assert server.received[0].query == {"$limit": "10"}


def test_sends_the_configured_generic_user_agent_and_request_headers(
    server: FakeServer, fetcher: Fetcher
) -> None:
    server.routes["/data"] = [Reply(200, b"ok")]
    fetcher.fetch(FetchRequest(f"{server.url}/data", headers={"X-App-Token": "token"}))
    headers = server.received[0].headers
    assert headers["User-Agent"] == "nyc-residential-registry/9.9.9"
    assert headers["X-App-Token"] == "token"


def test_retries_a_503_with_exponential_backoff_then_succeeds(
    server: FakeServer, fetcher: Fetcher, sleeps: list[float]
) -> None:
    server.routes["/data"] = [Reply(503), Reply(503), Reply(200, b"ok")]
    assert fetcher.fetch(FetchRequest(f"{server.url}/data")).body == b"ok"
    assert sleeps == [2.0, 4.0]


def test_gives_up_after_the_maximum_attempts(
    server: FakeServer, fetcher: Fetcher, sleeps: list[float]
) -> None:
    server.routes["/data"] = [Reply(429)]
    with pytest.raises(FetchError, match=r"after 3 attempts.*HTTP 429"):
        fetcher.fetch(FetchRequest(f"{server.url}/data"))
    assert len(server.received) == 3
    assert sleeps == [2.0, 4.0]


def test_a_404_fails_at_once_without_retrying(
    server: FakeServer, fetcher: Fetcher, sleeps: list[float]
) -> None:
    with pytest.raises(FetchError, match="HTTP 404"):
        fetcher.fetch(FetchRequest(f"{server.url}/missing"))
    assert len(server.received) == 1
    assert sleeps == []


def closed_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port: int = sock.getsockname()[1]
    return port  # nothing listens here once the socket is closed


def test_a_connection_error_is_retried_then_raised(sleeps: list[float]) -> None:
    url = f"http://127.0.0.1:{closed_port()}/data"
    with (
        Fetcher(SETTINGS, sleep=sleeps.append) as client,
        pytest.raises(FetchError, match=r"after 3 attempts.*ConnectError"),
    ):
        client.fetch(FetchRequest(url))
    assert sleeps == [2.0, 4.0]
