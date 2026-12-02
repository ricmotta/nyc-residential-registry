"""The Source Registry lists every Source and gates collection on its Terms Status."""

import re
from pathlib import Path

import pytest

from nyc_registry.sources import (
    Source,
    SourceRegistryError,
    TermsNotApprovedError,
    load_registry,
    parse_registry,
    require_approved,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
CATALOG = (REPO_ROOT / "docs" / "source-catalog.md").read_text(encoding="utf-8")

PENDING_SOURCE = """
[[source]]
id = "footprints"
name = "Building Footprints"
catalog_section = "Building Footprints"
publisher = "OTI"
terms_status = "pending"
ladder_step = 1
ladder_note = "Step 1 is the lowest step."
refresh_cadence_days = 7
socrata_dataset = "5zhs-2jue"
"""


def catalog_terms_status(section: str) -> str:
    """The Terms Status written in the catalog entry under the heading `section`."""
    match = re.search(rf"^### {re.escape(section)}\n(.*?)(?=^#{{2,3}} )", CATALOG, re.M | re.S)
    assert match, f"no catalog entry headed '{section}'"
    status = re.search(r"\*\*Terms Status\*\*: `(\w+)`", match.group(1))
    assert status, f"catalog entry '{section}' has no Terms Status"
    return status.group(1)


def test_registry_contains_pluto_and_the_2020_ntas_as_approved() -> None:
    registry = load_registry()
    assert registry["pluto"].terms_status == "approved"
    assert registry["nta_2020"].terms_status == "approved"
    assert registry["nta_2020"].socrata_dataset == "9nt8-h7nd"


def test_every_source_has_publisher_ladder_note_and_cadence() -> None:
    for source in load_registry().values():
        assert source.publisher
        assert 1 <= source.ladder_step <= 4
        assert source.ladder_note
        assert source.refresh_cadence_days > 0


def test_terms_status_matches_the_source_catalog() -> None:
    for source in load_registry().values():
        assert source.terms_status == catalog_terms_status(source.catalog_section), source.id


def test_a_source_that_is_not_approved_is_refused_with_a_clear_error() -> None:
    source = parse_registry(PENDING_SOURCE)["footprints"]
    with pytest.raises(TermsNotApprovedError, match=r"footprints.*'pending'.*approved"):
        require_approved(source)


def test_an_approved_source_passes_the_gate() -> None:
    source: Source = load_registry()["nta_2020"]
    require_approved(source)


def test_an_unknown_terms_status_is_rejected() -> None:
    with pytest.raises(SourceRegistryError, match="terms_status"):
        parse_registry(PENDING_SOURCE.replace('"pending"', '"ok"'))


def test_duplicate_ids_are_rejected() -> None:
    with pytest.raises(SourceRegistryError, match="duplicate"):
        parse_registry(PENDING_SOURCE + PENDING_SOURCE)
