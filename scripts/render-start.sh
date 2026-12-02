#!/usr/bin/env bash
set -euo pipefail

echo "Applying Alembic database migrations..."
cd backend
python -m alembic upgrade head
cd ..

echo "Starting CareerIQ Uvicorn server on port ${PORT:-8000}..."
exec python -m uvicorn backend.app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
