@echo off
rem ==============================================================================
rem  AITMS Setup Batch (setup.bat)
rem  Performs environment setup independently - idempotent, safe to re-run.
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

rem ----- Create virtual environment if missing -----
if not exist ".venv" (
    echo Creating virtual environment...
    %PYTHON_EXEC% -m venv ".venv"
    if errorlevel 1 (
        echo ERROR: Failed to create virtual environment.
        pause
        exit /b 1
    )
    echo Virtual environment created.
) else (
    echo Virtual environment already exists.
)

rem ----- Activate virtual environment -----
call ".venv\Scripts\activate.bat"

rem ----- Upgrade pip -----
python -m pip install --upgrade pip >NUL 2>&1
echo Pip upgraded.

rem ----- Install dependencies -----
if exist "requirements-lock.txt" (
    echo Installing from requirements-lock.txt...
    python -m pip install -r requirements-lock.txt --quiet 2>&1 || (
        echo Falling back to requirements.txt...
        python -m pip install -r requirements.txt --quiet 2>&1
    )
) else if exist "requirements.txt" (
    echo Installing from requirements.txt...
    python -m pip install -r requirements.txt --quiet 2>&1
) else (
    echo WARNING: No requirements file found.
)

rem ----- Create runtime directories -----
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

rem ----- Initialize database -----
echo.
echo Initializing database...
python -c "
import sys
sys.path.insert(0, 'backend')
from app.core.database import engine
from sqlalchemy import inspect
insp = inspect(engine)
tables = insp.get_table_names()
if not tables:
    from app.core.migrations import ensure_schema
    result = ensure_schema()
    print('Schema:', result)
else:
    print('Existing database preserved,', len(tables), 'tables.')
" >nul 2>&1

rem ----- Seed demonstration data (idempotent) -----
python -c "
import sys
sys.path.insert(0, 'backend')
from app.core.config import settings
from app.core.database import SessionLocal, utcnow
from app.services.seed import seed_database
from datetime import datetime, timezone

db = SessionLocal()
try:
    ensure_default_settings(db)
    summary = seed_database(db, generate_recommendations=True)
    print('Database seeded:', summary)
except Exception as e:
    print('Seed note:', e)
finally:
    db.close()
print('Database initialization complete.')
" >nul 2>&1

echo.
echo ============================================================================
echo  AITMS Setup Complete
echo ============================================================================
echo.
echo Runtime environment is ready.
echo To start the application, run: START.bat
echo.
pause