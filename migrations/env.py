"""Run explicit migrations and compare the database with the current Core metadata."""

from alembic import context
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

from pilot.adapters.database import database_url
from pilot.adapters.tables import metadata
from pilot.config import Settings


def run_offline() -> None:
    context.configure(dialect_name="postgresql", literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_online() -> None:
    url = database_url(Settings())
    if url is None:
        raise RuntimeError("Set PILOT_DB_PASSWORD before running online migrations.")

    engine = create_engine(url, poolclass=NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_offline()
else:
    run_online()
