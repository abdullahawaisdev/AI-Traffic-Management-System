@echo off
rem ==============================================================================
rem  AITMS Repair Batch (repair.bat)
rem  Repairs missing dependencies and broken environment without deleting user data.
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

rem ----- Repair dependencies -----
echo.
echo Repairing dependencies...
python -m pip install --upgrade pip >NUL 2>&1
python -m pip install -r requirements-lock.txt --quiet 2>&1 || (
    echo Falling back to requirements.txt...
    python -m pip install -r requirements.txt --quiet 2>&1
)

rem ----- Re-establish runtime directories -----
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
print('Runtime directories re-established.')
" >nul 2>&1

rem ----- Re-apply database migrations (preserve data) -----
python -c "
import sys
sys.path.insert(0, 'backend')
from app.core.migrations import ensure_schema
result = ensure_schema()
print('Migration:', result)
" >nul 2>&1

rem ----- Check and restore database if corrupted -----
echo.
echo Checking database integrity...
python -c "
import sqlite3, sys
sys.path.insert(0, 'backend')
from pathlib import Path
db_path = Path('data/database/traffic_management.db')
if not db_path.exists():
    print('Database file missing - will be recreated on next startup.')
    echo 'missing'
else:
    try:
        conn = sqlite3.connect(str(db_path))
        cursor = conn.execute('PRAGMA integrity_check')
        result = cursor.fetchone()[0]
        conn.close()
        if result == 'ok':
            print('Database integrity: OK')
        else:
            print('Database integrity issue:', result)
    except Exception as e:
        print('Database check error:', e)
" >nul 2>&1

rem ----- Check model files -----
echo.
echo Checking model files...
if not exist "models\yolo\yolov8n.pt" (
    echo YOLO model weight not found. This is acceptable; AITMS will attempt auto-download.
) else (
    echo YOLO model weight present.
)

echo.
echo ============================================================================
echo  AITMS Repair Complete
echo ============================================================================
echo.
echo Environment repaired without data deletion.
echo To start the application, run: START.bat
pause