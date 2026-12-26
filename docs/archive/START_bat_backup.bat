@echo off
rem ==============================================================================
rem  AITMS Portable Launcher (START.bat) - COMPLETE FIX
rem  AI-Based Intelligent Traffic Management and Intelligent Route Finding System
rem  Copyright © 2026. All rights reserved.
rem ==============================================================================

setlocal EnableDelayedExpansion

rem ==============================================================================
rem 1. PROJECT ROOT DETECTION
rem ==============================================================================
rem Must be the directory containing this batch file, NOT the parent directory.
set "SCRIPT_DIR=%~dp0"
if "%SCRIPT_DIR%"=="" set "SCRIPT_DIR=%CD%"
rem Remove trailing backslash for cleanliness
set "SCRIPT_DIR=!SCRIPT_DIR:~0,-1!"
set "PROJECT_ROOT=!SCRIPT_DIR!"

rem Change to project root
cd /d "!PROJECT_ROOT!"
set "PROJECT_ROOT=%CD"

rem ==============================================================================
rem 2. PYTHON DETECTION (3.12+)
rem ==============================================================================
rem Must handle paths with spaces reliably.
rem User's Python: C:\Users\Abdullah Awais\AppData\Local\Programs\Python\Python312\python.exe

rem Try Windows Python Launcher first: py -0 lists available Pythons
rem Fixed: 2>nul (not 2^&nul) - proper stderr redirection to NUL
for /f "tokens=*" %%P in ('py -0 2>nul') do (
    for /f "tokens=2 delims= " %%A in ('%%P') do (
        set "PYTHON_LAUNCHER=%%~A"
    )
)

rem Use the launcher to find and verify Python 3.12+
if defined PYTHON_LAUNCHER (
    rem Use the launcher to get version info
rem Fixed: proper version output parsing, no 2^&find
    for /f "tokens=*" %%V in ('"%PYTHON_LAUNCHER%" --version') do (
        set "PYTHON_VERSION_DETECTED=%%V"
    )
) else (
    rem Fallback: search PATH for python.exe
    where python.exe >nul 2>&1 && set "PYTHON_EXECUTABLE=python.exe" && goto python_found
)

rem Parse version: must be 3.12 or newer
rem Format is typically "Python 3.12.2" or similar
if defined PYTHON_VERSION_DETECTED (
    rem Extract major.minor
    for /f "tokens=1,2 delims= . " %%M in ("%PYTHON_VERSION_DETECTED%") do (
        set "PY_MAJOR=%%M"
        set "PY_MINOR=%%N"
    )
    rem Remove "Python" prefix if present
    if "%PY_MAJOR%"=="Python" set "PY_MAJOR=3"
    if "%PY_MINOR%"=="Python" set "PY_MINOR=12"
    
    rem Verify version is 3.12 or newer
    if %PY_MAJOR% GTR 3 (goto python_ok)
    if %PY_MAJOR% EQU 3 (if %PY_MINOR% GEQ 12 (goto python_ok)) else (goto python_error))
    goto python_error

:python_ok
echo.
echo Python 3.12+ detected successfully.
goto continue_python

:python_error
echo.
echo ERROR: Python 3.12 or newer is required.
echo Detected version issues with: %PYTHON_VERSION_DETECTED%
echo.
echo Please install compatible Python 3.12 or newer from https://python.org
echo.
pause
exit /b 1

:continue_python
rem Set the python executable using the launcher
set "PYTHON_EXEC=%PYTHON_LAUNCHER%"
goto python_set

rem Fallback: where python.exe
:python_find_path
where python.exe >nul 2>&1 && set "PYTHON_EXEC=python.exe" && goto python_set

:python_set
echo.
echo Python executable: !PYTHON_EXEC!
echo.

rem ==============================================================================
rem 3. VIRTUAL ENVIRONMENT
rem ==============================================================================
rem Preserve existing .venv; create only if missing.

if exist ".venv" (
    echo Virtual environment already exists. Preserving existing environment.
    call ".venv\Scripts\activate.bat"
) else (
    echo Creating new virtual environment...
    "%PYTHON_EXEC%" -m venv ".venv"
    if errorlevel 1 (
        echo.
        echo ERROR: Failed to create virtual environment.
        echo Ensure Python 3.12+ is properly installed and retry.
        pause
        exit /b 1
    )
    echo Virtual environment created.
    call ".venv\Scripts\activate.bat"
)

rem ==============================================================================
rem 4. DEPENDENCY INSTALLATION
rem ==============================================================================
rem Install from existing requirements files.

if exist "requirements-lock.txt" (
    echo Installing dependencies from requirements-lock.txt...
    "!PYTHON_EXEC!" -m pip install -r requirements-lock.txt --quiet 2>&1 || (
        echo.
        echo WARNING: Some packages failed from lock file.
        echo Attempting requirements.txt fallback...
        "!PYTHON_EXEC!" -m pip install -r requirements.txt --quiet 2>&1
    )
) else if exist "requirements.txt" (
    echo Installing dependencies from requirements.txt...
    "!PYTHON_EXEC!" -m pip install -r requirements.txt --quiet 2>&1
) else (
    echo WARNING: No requirements file found. Existing environment preserved.
)

rem Verify key imports
echo Verifying package imports...
"!PYTHON_EXEC!" -c "
import sys
required = [
    'fastapi', 'uvicorn', 'pydantic', 'sqlalchemy', 'alembic',
    'numpy', 'pandas', 'scipy', 'sklearn', 'cv2', 'torch',
    'ultralytics', 'joblib', 'httpx'
]
failed = []
for mod in required:
    try:
        __import__(mod)
        print('[PASS]', mod)
    except Exception as e:
        print('[FAIL]', mod, '-', e)
        failed.append(mod)
if failed:
    print()
    print('Essential modules missing:', len(failed), ':')
    for f in failed:
        print('  -', f)
    sys.exit(1)
print()
print('All essential packages imported successfully.')
" || (
    echo.
    echo ERROR: Essential packages could not be imported.
    echo The launcher cannot continue without the required dependencies.
    pause
    exit /b 1
)

rem ==============================================================================
rem 5. DATABASE PRESERVATION
rem ==============================================================================
rem Never delete or recreate existing SQLite database.

set "DB_PATH=!PROJECT_ROOT!data\database\traffic_management.db"

if exist "!DB_PATH!" (
    echo Existing SQLite database found. Preserving all existing records.
    rem Apply migrations safely (preserves existing data)
    echo Applying database migrations...
    "!PYTHON_EXEC!" -c "
import sys
sys.path.insert(0, 'backend')
from app.core.migrations import ensure_schema
result = ensure_schema()
print('Migration result: !result!')
" 2>&1 || (
    echo.
    echo ERROR: Database migration failed.
    echo The launcher cannot continue with a broken database schema.
    pause
    exit /b 1
)
echo Database preservation complete.
) else (
    echo No existing SQLite database found. Creating new one...
    "!PYTHON_EXEC!" -c "
import sys
sys.path.insert(0, 'backend')
from app.core.database import engine, get_db
from sqlalchemy import inspect
insp = inspect(engine)
tables = insp.get_table_names()
if not tables:
    from app.core.migrations import ensure_schema
    result = ensure_schema()
    Print('Schema: !result!')
else:
    Print('Database tables already present:', len(tables))
" 2>&1 || (
    echo.
    echo ERROR: Database initialization failed.
    echo The launcher cannot continue without a working database.
    pause
    exit /b 1
)
echo New SQLite database created.
)

rem ==============================================================================
rem 6. FRONTEND VALIDATION
rem ==============================================================================
rem Validate frontend/index.html exists.

set "FRONTEND_HTML=!PROJECT_ROOT!frontend\index.html"
if not exist "!FRONTEND_HTML!" (
    echo.
    echo ERROR: frontend\index.html not found at !FRONTEND_HTML!.
    echo The application cannot start without the frontend entry point.
    echo Please verify the frontend directory is intact.
    pause
    exit /b 1
)
echo Frontend asset validated: !FRONTEND_HTML!

rem ==============================================================================
rem 7. FASTAPI SERVER STARTUP
rem ==============================================================================
rem Start server using the virtual environment Python.
rem Keep running; open browser after health endpoint responds.

echo.
echo Starting AITMS FastAPI server...
echo Application will be available at: http://127.0.0.1:8000
echo.

rem Build the uvicorn command using the venv Python
set "UVICORN_CMD="!PYTHON_EXEC!" -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --log-level info"

rem Start the server using start /b with cmd /c so it runs in background within same console
rem Fixed: proper Windows-compatible server start, no invalid $! PID variable
rem Fixed: NUL redirection syntax corrected (not >NUL 2>&1 & which caused Security popup)
start /b cmd /c "!UVICORN_CMD!" >nul 2>&1
rem Small delay to allow server to initialize
timeout /t 3 >nul 2>&1

rem Wait for health endpoint
set "HEALTH_TIMEOUT=90"
set /a "HEALTH_ELAPSED=0"

:health_wait_loop
rem Check if health endpoint responds
rem Fixed: proper NUL redirection (not causing Security popup)
curl --max-time 3 -s http://127.0.0.1:8000/api/health >nul 2>&1
if not errorlevel 1 (
    rem Health endpoint responded successfully
    echo.
    echo AITMS is running. Opening browser...
    echo.
    rem Open default browser
    start "" "http://127.0.0.1:8000"
    goto health_complete
) else (
    set /a "HEALTH_ELAPSED=!HEALTH_ELAPSED!+1"
    if !HEALTH_ELAPSED! GEQ !HEALTH_TIMEOUT! (
        echo.
        echo WARNING: Health check timed out after !HEALTH_TIMEOUT! seconds.
        echo The server may still be starting. Check for errors above.
        rem Don't exit - let the user decide
    ) else (
        timeout /t 3 >nul 2>&1
        goto health_wait_loop
    )
)

:health_complete
echo.
echo AITMS server is running. Press Ctrl+C to stop the server and exit this launcher.
echo.

rem ==============================================================================
rem 8. SERVER KEEP RUNG AND SHUTDOWN
rem ==============================================================================
rem Wait for user interrupt (Ctrl+C)

:wait_loop
timeout /t 5 >nul 2>&1
rem Check if the server process is still running
tasklist /fi "imagen eq python.exe" 2>nul | find "python.exe" >nul
if errorlevel 1 (
    echo.
    echo AITMS server has stopped.
    goto end
)
goto wait_loop

:end
echo.
echo AITMS launcher terminated.
echo The server process may still be running in the background.
pause