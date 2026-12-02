#!/usr/bin/env bash
set -euo pipefail

echo "Installing CareerIQ Python dependencies..."
python -m pip install --upgrade pip
python -m pip install -r backend/requirements.txt

if [ -d "frontend" ]; then
  echo "Building CareerIQ React/Vite frontend..."
  npm --prefix frontend ci
  npm --prefix frontend run build
fi

echo "Build completed successfully."
