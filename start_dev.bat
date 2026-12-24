@echo off
setlocal
title PramaanLens AI - Standard Local Launcher
set "ROOT=%~dp0"

if not exist "%ROOT%backend\.venv\Scripts\python.exe" (
    echo [ERROR] Python virtualenv not found at backend\.venv. Run setup first.
    exit /b 1
)

if not exist "%ROOT%frontend\node_modules" (
    echo [ERROR] Frontend node_modules not found. Run "cd frontend && npm install" first.
    exit /b 1
)

netstat -ano | findstr /R /C:":8000 .*LISTENING" >nul 2>&1
if %ERRORLEVEL%==0 (
    echo [ERROR] Port 8000 is already occupied. Stop the existing backend service before starting PramaanLens AI.
    exit /b 1
)

netstat -ano | findstr /R /C:":5173 .*LISTENING" >nul 2>&1
if %ERRORLEVEL%==0 (
    echo [ERROR] Port 5173 is already occupied. Stop the existing frontend dev server before starting PramaanLens AI.
    exit /b 1
)

echo Starting PramaanLens AI — Document Intelligence ^& Forensics (Backend http://127.0.0.1:8000) ...
start "PramaanLens Backend" cmd /k "cd /d "%ROOT%backend" && "%ROOT%backend\.venv\Scripts\uvicorn.exe" app.main:app --host 127.0.0.1 --port 8000"

timeout /t 2 /nobreak >nul

echo Starting PramaanLens AI Frontend on http://127.0.0.1:5173 ...
start "PramaanLens Frontend" cmd /k "cd /d "%ROOT%frontend" && npm run dev -- --host 127.0.0.1 --port 5173"

echo.
echo PramaanLens AI ready: http://127.0.0.1:5173 (Verify with intelligence. Review with confidence.)
