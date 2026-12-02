@echo off
echo ========================================================
echo   Starting CareerIQ Frontend (Vite + React + Tailwind)
echo ========================================================

cd /d "%~dp0\..\frontend"

if not exist "node_modules" (
    echo Installing npm dependencies...
    call npm install
)

echo Starting Vite development server on http://localhost:5173...
npm run dev
