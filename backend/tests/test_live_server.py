"""Tests running real Uvicorn server on localhost and probing it via real HTTP request."""

import time
import sys
from pathlib import Path
import threading

project_root = Path(__file__).resolve().parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

import httpx
import uvicorn
from backend.app.main import app

def run_server():
    config = uvicorn.Config(app, host="127.0.0.1", port=8000, log_level="warning")
    server = uvicorn.Server(config)
    server.run()

def test_live_server_http():
    # Start uvicorn in background daemon thread
    server_thread = threading.Thread(target=run_server, daemon=True)
    server_thread.start()

    # Wait for server to bind port
    time.sleep(2)

    # Probe real HTTP endpoint
    with httpx.Client(base_url="http://127.0.0.1:8000", timeout=5.0) as client:
        response = client.get("/api/v1/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert data["database"]["journal_mode"] == "WAL"
        assert data["database"]["is_wal"] is True
        assert data["database"]["busy_timeout_ms"] == 5000
        assert data["models_configured"]["default_model"] == "gemini-3.8-flash"
        print("\n[SUCCESS] Live server HTTP health check verified successfully!")
        print(data)

if __name__ == "__main__":
    test_live_server_http()
