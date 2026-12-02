"""2020 Neighborhood Tabulation Areas (DCP, NYC Open Data `9nt8-h7nd`), ladder step 1.

A reference Source: its polygons define the project scope (ADR 0009). One Socrata GeoJSON
request, filtered at the API to the scope NTAs from configuration. Silver keeps the
scope polygons as PostGIS MultiPolygons in SRID 4326, with descriptive column names.
"""

import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from nyc_registry.bronze import BronzeStore
from nyc_registry.collectors import Collector
from nyc_registry.config import NTA_CODE_PATTERN, Settings
from nyc_registry.db import Connection, sql
from nyc_registry.fetcher import FetchRequest
from nyc_registry.sources import Source
from nyc_registry.warehouse import Schemas

VERSION = "nta_2020/1"


class NtaParseError(ValueError):
    """A 2020 NTA response that cannot be loaded into Silver."""


class _Properties(BaseModel):
    """The Socrata fields we use; Bronze keeps all of them."""

    model_config = ConfigDict(extra="ignore")

    nta2020: str = Field(pattern=NTA_CODE_PATTERN)
    ntaname: str = Field(min_length=1)
    boroname: str = Field(min_length=1)


class _Geometry(BaseModel):
    model_config = ConfigDict(extra="ignore")

    type: Literal["Polygon", "MultiPolygon"]
    coordinates: list[Any] = Field(min_length=1)


class _Feature(BaseModel):
    model_config = ConfigDict(extra="ignore")

    properties: _Properties
    geometry: _Geometry


class _FeatureCollection(BaseModel):
    model_config = ConfigDict(extra="ignore")

    type: Literal["FeatureCollection"]
    features: list[_Feature]


class NtaRecord(BaseModel):
    """One NTA as it enters Silver."""

    model_config = ConfigDict(frozen=True)

    nta_code: str
    nta_name: str
    borough_name: str
    geometry_geojson: str


def parse(body: bytes, scope: list[str]) -> list[NtaRecord]:
    """Validated records for the scope NTAs, in scope order. Raises NtaParseError."""
    try:
        collection = _FeatureCollection.model_validate_json(body)
    except ValidationError as error:
        raise NtaParseError(f"invalid 2020 NTA GeoJSON: {error}") from error
    by_code: dict[str, NtaRecord] = {}
    for feature in collection.features:
        code = feature.properties.nta2020
        if code in by_code:
            raise NtaParseError(f"NTA {code} appears more than once in the response")
        by_code[code] = NtaRecord(
            nta_code=code,
            nta_name=feature.properties.ntaname,
            borough_name=feature.properties.boroname,
            geometry_geojson=json.dumps(feature.geometry.model_dump()),
        )
    missing = [code for code in scope if code not in by_code]
    if missing:
        raise NtaParseError(f"scope NTAs missing from the response: {', '.join(missing)}")
    return [by_code[code] for code in scope]


def requests(source: Source, settings: Settings) -> list[FetchRequest]:
    if source.socrata_dataset is None:
        raise ValueError(f"Source '{source.id}' has no socrata_dataset in the registry")
    codes = ", ".join(f"'{code}'" for code in sorted(settings.scope_nta_codes))
    headers = {}
    if settings.socrata_app_token is not None:
        headers["X-App-Token"] = settings.socrata_app_token.get_secret_value()
    return [
        FetchRequest(
            url=f"{settings.socrata_base_url}/resource/{source.socrata_dataset}.geojson",
            params={
                "$where": f"nta2020 in ({codes})",
                "$order": "nta2020",
                "$limit": "1000",
            },
            headers=headers,
        )
    ]


def load_silver(
    conn: Connection, schemas: Schemas, store: BronzeStore, source: Source, settings: Settings
) -> int:
    (request,) = requests(source, settings)
    fetch = store.latest_fetch(source.id, request)
    if fetch is None:
        raise NtaParseError(
            f"no Bronze Fetch of Source '{source.id}' for the configured scope; collect it first"
        )
    records = parse(store.read(fetch), settings.scope_nta_codes)
    table = sql.Identifier(schemas.silver, "nta_2020")
    # Silver is disposable (ADR 0001): replace it with what the latest Fetch says.
    with conn.transaction():
        conn.execute(sql.SQL("DELETE FROM {table}").format(table=table))
        with conn.cursor() as cursor:
            cursor.executemany(
                sql.SQL(
                    "INSERT INTO {table} (nta_code, nta_name, borough_name, geometry,"
                    " source_id, fetch_id, fetched_at) VALUES (%s, %s, %s,"
                    " ST_Multi(ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326)), %s, %s, %s)"
                ).format(table=table),
                [
                    (
                        r.nta_code,
                        r.nta_name,
                        r.borough_name,
                        r.geometry_geojson,
                        source.id,
                        fetch.fetch_id,
                        fetch.fetched_at,
                    )
                    for r in records
                ],
            )
    return len(records)


COLLECTOR = Collector(version=VERSION, requests=requests, load_silver=load_silver)
