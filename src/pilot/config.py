"""Local configuration shared by the HTTP application and Alembic."""

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_DEMO_PRICE_EFFECTIVE_FROM = datetime(2026, 1, 1, tzinfo=UTC)
DEFAULT_DEMO_PRICE_EFFECTIVE_TO = datetime(2028, 12, 31, 23, 59, 59, tzinfo=UTC)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="PILOT_",
        env_file=".env",
        env_file_encoding="utf-8-sig",
        extra="ignore",
    )

    db_host: str = Field(default="127.0.0.1", min_length=1)
    db_port: int = Field(default=55432, ge=1, le=65535)
    db_user: str = Field(default="pilot", min_length=1)
    db_name: str = Field(default="pilot", min_length=1)
    db_password: SecretStr | None = None
    jwt_secret: SecretStr | None = None

    # Local demo configuration only (OD-02 remains OPEN): synthetic validity window,
    # quote validity days, review deadline hours and private artifact directory.
    demo_price_effective_from: datetime = DEFAULT_DEMO_PRICE_EFFECTIVE_FROM
    demo_price_effective_to: datetime = DEFAULT_DEMO_PRICE_EFFECTIVE_TO
    quote_valid_days: int = Field(default=30, ge=1)
    review_deadline_hours: int = Field(default=48, ge=1)
    artifact_dir: Path = Path("tmp/artifacts")
    job_lease_seconds: int = Field(default=30, ge=1)
    job_max_attempts: int = Field(default=3, ge=1)
    job_retry_base_seconds: int = Field(default=2, ge=0)
    sse_poll_interval_ms: int = Field(default=500, ge=50)
    sse_max_stream_seconds: int = Field(default=15, ge=1)

    @field_validator("demo_price_effective_from", "demo_price_effective_to", mode="before")
    @classmethod
    def _accept_date_only(cls, value: Any) -> Any:
        if isinstance(value, str) and len(value) == 10 and value[4] == "-" and value[7] == "-":
            return value + "T00:00:00Z"
        return value

    @field_validator("demo_price_effective_from", "demo_price_effective_to", mode="after")
    @classmethod
    def _normalize_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)

    @model_validator(mode="after")
    def _check_price_window(self) -> "Settings":
        if self.demo_price_effective_to <= self.demo_price_effective_from:
            raise ValueError("demo price effective window must end after it starts")
        return self
