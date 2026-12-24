@echo off
setlocal
title PramaanLens AI - Isolated Demo Mode Launcher
set "ROOT=%~dp0"

if not exist "%ROOT%backend\.venv\Scripts\python.exe" (
    echo [ERROR] Python virtualenv not found at backend\.venv. Run setup.bat first.
    exit /b 1
)

if not exist "%ROOT%frontend\node_modules" (
    echo [ERROR] Frontend node_modules not found. Run "cd frontend && npm install" first.
    exit /b 1
)

netstat -ano | findstr /R /C:":8000 .*LISTENING" >nul 2>&1
if %ERRORLEVEL%==0 (
    echo [ERROR] Port 8000 is already occupied. Stop the existing backend service before starting Demo Mode.
    exit /b 1
)

netstat -ano | findstr /R /C:":5173 .*LISTENING" >nul 2>&1
if %ERRORLEVEL%==0 (
    echo [ERROR] Port 5173 is already occupied. Stop the existing frontend dev server before starting Demo Mode.
    exit /b 1
)

set "VERIDOC_DATA_DIR=%ROOT%backend\demo_data"
set "VERIDOC_DB_PATH=%ROOT%backend\demo_data\demo_veridoc.db"
set "VERIDOC_DEMO_MODE=1"

echo Initializing isolated demo accounts (ephemeral session credentials generated if new DB)...
"%ROOT%backend\.venv\Scripts\python.exe" "%ROOT%backend\scripts\bootstrap_accounts.py" --demo
if %ERRORLEVEL% NEQ 0 (
    echo [ERROR] Demo account bootstrap failed.
    exit /b 1
)

echo Starting PramaanLens AI — Document Intelligence ^& Forensics [ISOLATED DEMO MODE] (%VERIDOC_DB_PATH%)...
start "PramaanLens Backend (Demo DB)" cmd /k "cd /d "%ROOT%backend" && "%ROOT%backend\.venv\Scripts\uvicorn.exe" app.main:app --host 127.0.0.1 --port 8000"

timeout /t 2 /nobreak >nul

start "PramaanLens Frontend" cmd /k "cd /d "%ROOT%frontend" && npm run dev -- --host 127.0.0.1 --port 5173"

echo PramaanLens AI: Verify with intelligence. Review with confidence.
echo Demo backend:   http://127.0.0.1:8000/api/health
echo Demo UI:        http://127.0.0.1:5173/
