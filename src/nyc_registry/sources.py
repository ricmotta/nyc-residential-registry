"""The Source Registry (`sources.toml`) and the terms gate (ADR 0006, AGENTS.md)."""

import tomllib
from importlib import resources
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

TermsStatus = Literal["approved", "pending", "blocked"]


class SourceRegistryError(ValueError):
    """The Source Registry file is malformed."""


class TermsNotApprovedError(RuntimeError):
    """Collection was requested for a Source whose Terms Status is not `approved`."""


class Source(BaseModel):
    """One Source as declared in the registry."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    name: str
    catalog_section: str
    publisher: str
    terms_status: TermsStatus
    ladder_step: int = Field(ge=1, le=4)
    ladder_note: str = Field(min_length=1)
    refresh_cadence_days: int = Field(gt=0)
    socrata_dataset: str | None = None


def parse_registry(text: str) -> dict[str, Source]:
    """Sources by ID, from the TOML text of a registry file."""
    try:
        entries = tomllib.loads(text).get("source", [])
        sources = [Source.model_validate(entry) for entry in entries]
    except (tomllib.TOMLDecodeError, ValidationError) as error:
        raise SourceRegistryError(f"invalid Source Registry: {error}") from error
    registry: dict[str, Source] = {}
    for source in sources:
        if source.id in registry:
            raise SourceRegistryError(f"duplicate Source id '{source.id}' in the registry")
        registry[source.id] = source
    return registry


def load_registry() -> dict[str, Source]:
    """The versioned registry shipped with the package (`nyc_registry/sources.toml`)."""
    text = resources.files("nyc_registry").joinpath("sources.toml").read_text(encoding="utf-8")
    return parse_registry(text)


def require_approved(source: Source) -> None:
    """Raise unless the owner has `approved` this Source for automated collection."""
    if source.terms_status != "approved":
        raise TermsNotApprovedError(
            f"refusing to collect Source '{source.id}': its Terms Status is "
            f"'{source.terms_status}', and only 'approved' Sources may be collected "
            "(docs/source-catalog.md; only the owner sets 'approved')"
        )
