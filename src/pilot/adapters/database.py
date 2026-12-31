"""Shared PostgreSQL connection parameters. Never log the unmasked URL."""

from sqlalchemy import URL, Engine, create_engine

from pilot.config import Settings


def database_url(settings: Settings) -> URL | None:
    password = settings.db_password
    if password is None or not password.get_secret_value().strip():
        return None
    return URL.create(
        "postgresql+psycopg",
        username=settings.db_user,
        password=password.get_secret_value(),
        host=settings.db_host,
        port=settings.db_port,
        database=settings.db_name,
        query={"connect_timeout": "3"},
    )


def health_engine(settings: Settings) -> Engine | None:
    url = database_url(settings)
    if url is None:
        return None
    return create_engine(
        url,
        pool_size=2,
        max_overflow=0,
        pool_timeout=2,
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={"options": "-c statement_timeout=3000"},
    )
