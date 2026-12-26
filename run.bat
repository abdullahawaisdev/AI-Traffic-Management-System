@echo off
rem ==============================================================================
rem  AITMS Run Batch (run.bat)
rem  Starts an already configured application.
rem  Copyright © 2026. All rights reserved.
rem ==============================================================================

setlocal enabledelayedexpansion

rem ----- Determine project root -----
set "SCRIPT_DIR=%~dp0"
if "%SCRIPT_DIR%"=="" set "SCRIPT_DIR=%CD%"
cd "%~dp0.."
set "PROJECT_ROOT=%CD%"

rem ----- Detect Python -----
for /f "tokens=*" %%P in ('dir /b /a:D "C:\Program Files\Python314" 2^>nul') do set "PYTHON_EXEC=C:\Program Files\Python314\python.exe"
for /f "tokens=*" %%P in ('dir /b /a:D "C:\Program Files (x86)\Python314" 2^>nul') do set "PYTHON_EXEC=C:\Program Files (x86)\Python314\python.exe"
for /f "tokens=*" %%P in ('dir /b /a:D "C:\Python314" 2^>nul') do set "PYTHON_EXEC=C:\Python314\python.exe"
for /f "tokens=*" %%P in ('dir /b /a:D "%LOCALAPPDATA%\Programs\Python\Python314" 2^>nul') do set "PYTHON_EXEC=%LOCALAPPDATA%\Programs\Python\Python314\python.exe"
set "PYTHON_EXEC=python"

rem ----- Activate virtual environment -----
if exist ".venv\Scripts\activate.bat" (
    call ".venv\Scripts\activate.bat"
) else (
    echo ERROR: Virtual environment .venv not found.
    echo Run setup.bat first to create the environment.
    pause
    exit /b 1
)

rem ----- Verify dependencies are available -----
python -c "
import fastapi, uvicorn, pydantic, pydantic_settings, sqlalchemy, alembic, numpy, pandas, scipy, sklearn, cv2, torch, ultralytics, joblib, httpx
print('All required packages are available.')
" 2>nul || (
    echo WARNING: Some packages are missing. Attempting repair...
    call %~f0 repair
)

rem ----- Ensure runtime directories exist -----
python -c "
from pathlib import Path
dirs = [
    'data/database', 'data/maps', 'data/backups', 'data/uploads',
    'data/logs', 'data/samples', 'models', 'models/yolo',
    'models/prediction', 'offline_packages/wheelhouse', 'scripts',
    'data/processed'
]
for d in dirs:
    Path(d).mkdir(parents=True, exist_ok=True)
print('Runtime directories ensured.')
" >nul 2>&1

rem ----- Ensure database and migrations are up to date -----
python -c "
import sys
sys.path.insert(0, 'backend')
from app.core.migrations import ensure_schema
result = ensure_schema()
print('Migration:', result)
" >nul 2>&1

rem ----- Start FastAPI server -----
echo.
echo Starting AITMS FastAPI server...
echo Application will be available at: http://127.0.0.1:8000
echo.

python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --log-level info >NUL 2>&1 &
set "FASTAPI_PID=%!"

rem Wait for health endpoint
set "HEALTH_CHECK_TIMEOUT=60"
set /a "ELAPSED=0"
:health_loop
curl --max-time 3 -s http://127.0.0.1:8000/api/health >NUL 2>&1
if not errorlevel 1 (
    echo.
    echo AITMS is running. Opening browser...
    echo.
) else (
    set /a "ELAPSED=%ELAPSED%+1"
    if %ELAPSED% GEQ %HEALTH_CHECK_TIMEOUT% (
        echo.
        echo WARNING: Health check timed out after %HEALTH_CHECK_TIMEOUT% seconds.
    ) else (
        timeout /t 2 >nul
        goto health_loop
    )
)

rem Open browser
start "AITMS" http://127.0.0.1:8000

echo.
echo AITMS is running in the background.
echo Press Ctrl+C to stop the server and exit this launcher.
echo.

rem Wait for user interrupt
:wait_loop
timeout /t 5 >nul 2>&1
tasklist | find "%FASTAPI_PID%" >NUL
if errorlevel 1 (
    echo.
    echo AITMS server has stopped.
    goto end
)
goto wait_loop

:end
echo.
echo AITMS run terminated.
pause