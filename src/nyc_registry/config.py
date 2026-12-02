"""Settings read from environment variables (and a local .env file), never hard-coded."""

import re
from typing import Annotated

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from nyc_registry import __version__

NTA_CODE_PATTERN = r"^[A-Z]{2}[0-9]{4}$"
"""A 2020 NTA code: borough letters plus four digits, for example MN0701."""

# The four 2020 NTAs of ADR 0009. Configuration, so adding an area is a one-line change.
DEFAULT_SCOPE_NTA_CODES = ["MN0701", "MN0702", "MN0703", "QN0201"]


class Settings(BaseSettings):
    """Settings for the local environment and the pipeline. See .env.example."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    postgres_host: str = "localhost"
    postgres_port: int = 5432
    registry_db_name: str
    registry_db_user: str
    registry_db_password: SecretStr

    s3_endpoint_url: str
    s3_access_key: SecretStr
    s3_secret_key: SecretStr
    s3_region: str = "us-east-1"
    bronze_bucket: str = "bronze"
    # Prepended to every Bronze object key. Empty in the real environment; tests set a
    # unique one (with schema_prefix) so they never touch real Bronze.
    bronze_key_prefix: Annotated[str, Field(pattern=r"^([A-Za-z0-9_.-]+/)*$")] = ""

    airflow_url: str = "http://localhost:8080"

    # Prepended to every schema the pipeline and dbt use (bronze, silver, observability, ...).
    # Empty in the real environment; tests set a unique one so they never touch real Bronze.
    schema_prefix: Annotated[str, Field(pattern=r"^([a-z][a-z0-9_]*_)?$")] = ""

    # Collectors (ADR 0006). The User-Agent is generic: no personal details or contact link.
    user_agent: str = f"nyc-residential-registry/{__version__}"
    socrata_base_url: str = "https://data.cityofnewyork.us"
    socrata_app_token: SecretStr | None = None
    http_timeout_seconds: float = 60.0
    fetch_max_attempts: int = Field(default=3, ge=1)
    fetch_backoff_seconds: float = Field(default=2.0, ge=0)

    # The project scope (ADR 0009), comma-separated in the environment.
    scope_nta_codes: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: list(DEFAULT_SCOPE_NTA_CODES), min_length=1
    )

    @field_validator("scope_nta_codes", mode="before")
    @classmethod
    def _split_codes(cls, value: object) -> object:
        if isinstance(value, str):
            return [code.strip() for code in value.split(",") if code.strip()]
        return value

    @field_validator("scope_nta_codes")
    @classmethod
    def _check_codes(cls, value: list[str]) -> list[str]:
        bad = [code for code in value if not re.fullmatch(NTA_CODE_PATTERN, code)]
        if bad:
            raise ValueError(f"not 2020 NTA codes: {', '.join(bad)}")
        if len(set(value)) != len(value):
            raise ValueError("scope NTA codes contain duplicates")
        return value

    @field_validator("socrata_app_token", mode="before")
    @classmethod
    def _empty_token_is_none(cls, value: object) -> object:
        return None if value == "" else value

    def postgres_conninfo(self) -> str:
        """libpq connection string for the project database."""
        return (
            f"host={self.postgres_host} port={self.postgres_port} "
            f"dbname={self.registry_db_name} user={self.registry_db_user} "
            f"password={self.registry_db_password.get_secret_value()}"
        )
