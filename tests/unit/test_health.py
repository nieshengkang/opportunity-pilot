from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from pilot.adapters.database import database_url
from pilot.api.main import create_app
from pilot.config import Settings


def test_probes_without_database_configuration() -> None:
    settings = Settings(db_password=None)
    with TestClient(create_app(settings)) as client:
        live = client.get("/health/live")
        assert live.status_code == 200
        assert live.json() == {"status": "ok"}
        ready = client.get("/health/ready")
        assert ready.status_code == 503
        assert ready.json() == {"detail": "database_unavailable"}


def test_connection_error_does_not_leak_diagnostics() -> None:
    with patch("pilot.api.main.health_engine") as factory:
        engine = factory.return_value
        engine.connect.side_effect = OperationalError(None, None, OSError("private details"))
        with TestClient(create_app()) as client:
            assert client.get("/health/live").status_code == 200
            engine.connect.assert_not_called()
            response = client.get("/health/ready")
            assert response.status_code == 503
            assert response.json() == {"detail": "database_unavailable"}
            engine.connect.assert_called_once()
        engine.dispose.assert_called_once()


def test_connection_url_accepts_reserved_characters(monkeypatch: pytest.MonkeyPatch) -> None:
    password = "test-only:/?#@%"
    monkeypatch.setenv("PILOT_DB_PASSWORD", password)
    settings = Settings()
    url = database_url(settings)
    assert url is not None
    assert url.password == password
    assert password not in str(url)
    assert password not in repr(settings)
