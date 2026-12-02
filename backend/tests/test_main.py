"""Unit tests verifying FastAPI application setup, lifecycle, CORS, and exception handling."""

import pytest
import logging
from pathlib import Path
from unittest.mock import patch
from fastapi import FastAPI
from starlette.testclient import TestClient
from backend.app.main import app, configure_frontend_serving, lifespan
from backend.app.core.config import settings
from backend.app.core.exceptions import ResourceNotFoundException
from backend.app.db.session import engine


def test_cors_middleware_configuration():
    cors_middleware = None
    for middleware in app.user_middleware:
        if middleware.cls.__name__ == "CORSMiddleware":
            cors_middleware = middleware
            break

    assert cors_middleware is not None
    # Verify allow_origins matches settings.CORS_ORIGINS exactly
    configured_origins = cors_middleware.kwargs.get("allow_origins")
    assert configured_origins == settings.CORS_ORIGINS
    assert cors_middleware.kwargs.get("allow_credentials") is True


@pytest.mark.anyio
async def test_lifespan_startup_and_shutdown():
    with patch.object(engine, "dispose") as mock_dispose:
        async with lifespan(app):
            # Application startup succeeded
            assert True
        # Verify engine.dispose() was called on shutdown
        mock_dispose.assert_called_once()


def test_careeriq_domain_exception_handling():
    with TestClient(app) as client:
        # Register a temporary route that raises CareerIQException to test the handler
        @app.get("/test-not-found-error")
        def route_error():
            raise ResourceNotFoundException(resource_name="Document", resource_id=999)

        response = client.get("/test-not-found-error")
        assert response.status_code == 404
        data = response.json()
        assert data["success"] is False
        assert "Document with identifier '999' was not found" in data["error"]


def test_general_exception_handling_and_logging(caplog):
    # Set raise_server_exceptions=False so TestClient returns the 500 JSON response instead of re-raising
    with TestClient(app, raise_server_exceptions=False) as client:
        # Register a temporary route that raises an unhandled error with sensitive query params
        @app.get("/test-server-crash")
        def crash_route(api_token: str = ""):
            raise ValueError("Unexpected algorithmic crash")

        with caplog.at_level(logging.ERROR):
            response = client.get("/test-server-crash?api_token=secret_super_key_12345")
            assert response.status_code == 500
            data = response.json()
            assert data["success"] is False
            assert data["error"] == "An internal server error occurred. Please consult backend logs."
            # Confirm client doesn't see internal ValueError message
            assert "Unexpected algorithmic crash" not in response.text

            # Confirm log records path but omits query parameter containing sensitive token
            log_messages = [record.message for record in caplog.records]
            assert any("/test-server-crash" in msg for msg in log_messages)
            assert not any("secret_super_key_12345" in msg for msg in log_messages)


def test_single_service_frontend_serving(tmp_path: Path):
    dist_dir = tmp_path / "dist"
    assets_dir = dist_dir / "assets"
    assets_dir.mkdir(parents=True)
    (dist_dir / "index.html").write_text("<html><body>CareerIQ SPA</body></html>", encoding="utf-8")
    (assets_dir / "app.js").write_text("console.log('careeriq');", encoding="utf-8")

    spa_app = FastAPI()

    @spa_app.get("/api/v1/ping")
    def ping():
        return {"ok": True}

    assert configure_frontend_serving(spa_app, dist_dir) is True

    with TestClient(spa_app) as client:
        root_res = client.get("/")
        assert root_res.status_code == 200
        assert "CareerIQ SPA" in root_res.text

        asset_res = client.get("/assets/app.js")
        assert asset_res.status_code == 200
        assert "careeriq" in asset_res.text

        spa_route = client.get("/anything-client-side")
        assert spa_route.status_code == 200
        assert "CareerIQ SPA" in spa_route.text

        api_res = client.get("/api/v1/ping")
        assert api_res.status_code == 200 and api_res.json() == {"ok": True}

        missing_api = client.get("/api/v1/does-not-exist")
        assert missing_api.status_code == 404
