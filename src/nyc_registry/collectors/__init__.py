"""Source collectors: how each Source becomes requests (Bronze) and Silver rows.

A Source in the registry without a collector here is not collected yet.
"""

from collections.abc import Callable
from dataclasses import dataclass

from nyc_registry.bronze import BronzeStore
from nyc_registry.config import Settings
from nyc_registry.db import Connection
from nyc_registry.fetcher import FetchRequest
from nyc_registry.sources import Source
from nyc_registry.warehouse import Schemas


@dataclass(frozen=True)
class Collector:
    version: str
    """Stored with every Fetch; bump it when the requests or the parsing change."""
    requests: Callable[[Source, Settings], list[FetchRequest]]
    """The requests one collection of the Source makes."""
    load_silver: Callable[[Connection, Schemas, BronzeStore, Source, Settings], int]
    """Rebuild the Source's Silver tables from its latest Fetches. Returns rows loaded."""


def collectors() -> dict[str, Collector]:
    """Collectors by Source id."""
    from nyc_registry.collectors import nta_2020

    return {"nta_2020": nta_2020.COLLECTOR}
