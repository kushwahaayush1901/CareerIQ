"""Unit and integration tests for FastAPI /api/v1/health endpoint."""

from datetime import datetime, timezone
import pytest
from unittest.mock import MagicMock
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError
from pydantic import ValidationError
from backend.app.main import app
from backend.app.api.deps import get_db
from backend.app.schemas.health import HealthResponse, DatabaseHealth

client = TestClient(app)


def test_root_endpoint():
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["message"] == "Welcome to CareerIQ Platform API"
    assert data["health"] == "/api/v1/health"


def test_health_endpoint_success():
    """1. Successful database health check with healthy status."""
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()

    assert data["status"] == "healthy"
    assert data["app_name"] == "CareerIQ API"
    assert data["version"] == "1.0.0"

    db_info = data["database"]
    assert db_info["status"] == "connected"
    assert db_info["engine"] == "sqlite"
    assert db_info["journal_mode"] == "WAL"
    assert db_info["is_wal"] is True
    assert db_info["busy_timeout_ms"] >= 5000

    # Verify configured model settings are reported from environment
    models = data["models_configured"]
    assert models["default_model"] == "gemini-3.8-flash"
    assert models["reasoning_model"] == "gemini-3.8-flash"
    assert models["thinking_level"] == "LOW"
    assert "sentence-transformers" in models["embedding_model"]


def test_health_endpoint_wal_verification():
    """2. Explicit verification of SQLite WAL mode."""
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["database"]["journal_mode"] == "WAL"
    assert data["database"]["is_wal"] is True


def test_health_endpoint_incorrect_wal_degraded():
    """3. Degradation when journal_mode is not WAL."""
    mock_db = MagicMock()
    # First query is PRAGMA journal_mode, second is PRAGMA busy_timeout
    mock_db.execute.return_value.scalar.side_effect = ["DELETE", 5000]

    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        response = client.get("/api/v1/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "degraded"
        assert data["database"]["journal_mode"] == "DELETE"
        assert data["database"]["is_wal"] is False
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_health_endpoint_incorrect_busy_timeout_degraded():
    """4. Degradation when busy_timeout is below 5000ms."""
    mock_db = MagicMock()
    # Returns WAL but insufficient busy_timeout
    mock_db.execute.return_value.scalar.side_effect = ["WAL", 1000]

    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        response = client.get("/api/v1/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "degraded"
        assert data["database"]["is_wal"] is True
        assert data["database"]["busy_timeout_ms"] == 1000
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_health_endpoint_database_query_failure_unavailable():
    """5. Failure handling: db status becomes 'unavailable' and internal errors are not leaked."""
    mock_db = MagicMock()
    mock_db.execute.side_effect = OperationalError("critical disk I/O failure on drive C:", None, None)

    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        response = client.get("/api/v1/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "unhealthy"
        assert data["database"]["status"] == "unavailable"
        assert data["database"]["is_wal"] is False

        # Ensure raw internal exception message is NOT exposed to client
        assert "critical disk I/O failure on drive C:" not in response.text
        assert "error:" not in data["database"]["status"]
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_health_schema_literal_validation():
    """6. Direct Pydantic schema validation for DatabaseHealth and HealthResponse literals."""
    # Valid DatabaseHealth model
    db_health = DatabaseHealth(
        status="connected",
        engine="sqlite",
        journal_mode="WAL",
        is_wal=True,
        busy_timeout_ms=5000,
    )
    assert db_health.status == "connected"

    # Invalid db status rejected by Literal
    with pytest.raises(ValidationError):
        DatabaseHealth(
            status="offline",  # Not in Literal["connected", "unavailable"]
            engine="sqlite",
            journal_mode="WAL",
            is_wal=True,
            busy_timeout_ms=5000,
        )

    # Valid HealthResponse statuses
    for valid_status in ["healthy", "degraded", "unhealthy"]:
        hr = HealthResponse(
            status=valid_status,
            environment="development",
            database=db_health,
            models_configured={"model": "gemini-3.8-flash"},
            timestamp=datetime.now(timezone.utc),
        )
        assert hr.status == valid_status

    # Invalid HealthResponse status rejected by Literal
    with pytest.raises(ValidationError):
        HealthResponse(
            status="partially_working",  # Not in Literal["healthy", "degraded", "unhealthy"]
            environment="development",
            database=db_health,
            models_configured={"model": "gemini-3.8-flash"},
            timestamp=datetime.now(timezone.utc),
        )
