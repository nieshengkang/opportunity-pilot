"""W0 supports explicit migrations. ORM metadata will arrive with the first schema."""

from alembic import context
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

from pilot.adapters.database import database_url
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
        context.configure(connection=connection)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_offline()
else:
    run_online()
