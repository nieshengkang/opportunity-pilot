"""Local configuration shared by the HTTP application and Alembic."""

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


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
