@echo off
echo ========================================================
echo   Starting CareerIQ Backend API (FastAPI + SQLite WAL)
echo ========================================================

cd /d "%~dp0\.."

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Virtual environment .venv not found!
    echo Please make sure .venv exists in the project root.
    pause
    exit /b 1
)

echo Activating Python virtual environment...
set PYTHONPATH=%CD%
echo Starting Uvicorn on 127.0.0.1:8000...
".venv\Scripts\python.exe" -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --reload
