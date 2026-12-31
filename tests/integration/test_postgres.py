"""Opt in to a real PostgreSQL check using the same settings as the application."""

import os

import pytest
from fastapi.testclient import TestClient

from pilot.api.main import create_app


@pytest.mark.postgres
@pytest.mark.skipif(
    os.getenv("PILOT_TEST_POSTGRES") != "1",
    reason="Set PILOT_TEST_POSTGRES=1 to check a live PostgreSQL instance",
)
def test_ready_against_postgres() -> None:
    with TestClient(create_app()) as client:
        response = client.get("/health/ready")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}
