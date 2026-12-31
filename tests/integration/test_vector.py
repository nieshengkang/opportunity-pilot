"""Check that migrations enabled real pgvector operations in the configured database."""

import os

import pytest
from sqlalchemy import create_engine

from pilot.adapters.database import database_url
from pilot.config import Settings


@pytest.mark.postgres
@pytest.mark.skipif(os.getenv("PILOT_TEST_POSTGRES") != "1", reason="PostgreSQL opt-in")
def test_vector_distance() -> None:
    url = database_url(Settings())
    assert url is not None
    engine = create_engine(url)
    try:
        with engine.connect() as connection:
            distance = connection.exec_driver_sql(
                "SELECT '[1,2,3]'::vector <-> '[4,6,3]'::vector"
            ).scalar_one()
            assert distance == pytest.approx(5.0)
    finally:
        engine.dispose()
