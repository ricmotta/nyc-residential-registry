"""The 2020 NTA parser reads a recorded Socrata GeoJSON response into validated records."""

import json
from pathlib import Path
from typing import Any

import pytest

from nyc_registry.collectors.nta_2020 import NtaParseError, parse

FIXTURE = Path(__file__).parent / "fixtures" / "nta_2020" / "scope.geojson"
SCOPE = ["MN0701", "MN0702", "MN0703", "QN0201"]


def recorded() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(FIXTURE.read_bytes())
    return data


def encode(data: dict[str, Any]) -> bytes:
    return json.dumps(data).encode()


def test_recorded_response_gives_one_record_per_scope_nta() -> None:
    records = parse(FIXTURE.read_bytes(), SCOPE)
    assert [r.nta_code for r in records] == SCOPE
    lic = records[-1]
    assert lic.nta_name == "Long Island City-Hunters Point"
    assert lic.borough_name == "Queens"
    assert json.loads(lic.geometry_geojson)["type"] == "MultiPolygon"


def test_features_outside_the_scope_are_left_out() -> None:
    records = parse(FIXTURE.read_bytes(), ["MN0702"])
    assert [r.nta_code for r in records] == ["MN0702"]


def test_a_scope_nta_missing_from_the_response_is_an_error() -> None:
    data = recorded()
    data["features"] = [f for f in data["features"] if f["properties"]["nta2020"] != "QN0201"]
    with pytest.raises(NtaParseError, match="QN0201"):
        parse(encode(data), SCOPE)


def test_a_malformed_nta_code_is_an_error() -> None:
    data = recorded()
    data["features"][0]["properties"]["nta2020"] = "mn-701"
    with pytest.raises(NtaParseError, match="nta2020"):
        parse(encode(data), SCOPE)


def test_a_feature_without_a_polygon_geometry_is_an_error() -> None:
    data = recorded()
    data["features"][0]["geometry"] = {"type": "Point", "coordinates": [-73.98, 40.78]}
    with pytest.raises(NtaParseError, match="geometry"):
        parse(encode(data), SCOPE)


def test_a_duplicated_nta_is_an_error() -> None:
    data = recorded()
    data["features"].append(data["features"][0])
    with pytest.raises(NtaParseError, match="MN0701"):
        parse(encode(data), SCOPE)


def test_a_body_that_is_not_geojson_is_an_error() -> None:
    with pytest.raises(NtaParseError):
        parse(b"<html>maintenance</html>", SCOPE)
