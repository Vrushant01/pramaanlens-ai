@echo off
setlocal
title PramaanLens AI - Reproducible Setup (Windows)
echo PramaanLens AI — Document Intelligence ^& Forensics
echo "Verify with intelligence. Review with confidence."
set "ROOT=%~dp0"

echo [1/5] Checking prerequisites (Python 3.11+ and Node.js / npm)...
where python >nul 2>&1 || (
    echo [ERROR] Python is not on PATH. Install Python 3.11 or 3.12 first.
    exit /b 1
)
where npm >nul 2>&1 || (
    echo [ERROR] npm is not on PATH. Install Node.js 20+ first.
    exit /b 1
)

python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)"
if %ERRORLEVEL% NEQ 0 (
    echo [ERROR] Python 3.11 or newer is required.
    exit /b 1
)

echo [2/5] Setting up backend virtual environment...
if not exist "%ROOT%backend\.venv\Scripts\python.exe" (
    python -m venv "%ROOT%backend\.venv"
    if %ERRORLEVEL% NEQ 0 exit /b 1
)

echo [3/5] Installing Python dependencies...
"%ROOT%backend\.venv\Scripts\python.exe" -m pip install --upgrade pip
"%ROOT%backend\.venv\Scripts\pip.exe" install -r "%ROOT%backend\requirements.txt"
if %ERRORLEVEL% NEQ 0 exit /b 1

echo [4/5] Downloading and verifying OpenCV Zoo ONNX face models (SHA-256)...
"%ROOT%backend\.venv\Scripts\python.exe" "%ROOT%backend\scripts\download_face_models.py"
if %ERRORLEVEL% NEQ 0 exit /b 1

echo [5/5] Generating synthetic test fixtures & installing frontend packages...
"%ROOT%backend\.venv\Scripts\python.exe" "%ROOT%backend\scripts\generate_synthetic_samples.py"
"%ROOT%backend\.venv\Scripts\python.exe" -c "import sys; sys.path.insert(0, r'%ROOT%backend'); from app.modules.demo.library import ensure_demo_library; ensure_demo_library()"

cd /d "%ROOT%frontend"
call npm install
if %ERRORLEVEL% NEQ 0 exit /b 1

echo.
echo Setup complete. Launch isolated demo mode with:
echo   start_demo.bat
echo Or standard workspace mode with:
echo   start_dev.bat
