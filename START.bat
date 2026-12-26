@echo off
setlocal EnableDelayedExpansion

set "PROJECT_ROOT=%~dp0"
cd /d "%PROJECT_ROOT%"
set "PROJECT_ROOT=%CD%"

echo ============================================================================
echo  AITMS Portable Launcher
echo ============================================================================
echo.

rem ----- Detect Python 3.12+ via the Windows Python Launcher -----
set "PY_EXE="
py -0 > "%TEMP%\aitms_py0.txt" 2>NUL
if exist "%TEMP%\aitms_py0.txt" (
    for /f "tokens=2 delims= " %%A in ('findstr /i "Python 3.1" "%TEMP%\aitms_py0.txt"') do (
        set "PY_EXE=py"
    )
)

if not defined PY_EXE (
    where python > "%TEMP%\aitms_wherepy.txt" 2>NUL
    if exist "%TEMP%\aitms_wherepy.txt" (
        for /f "usebackq delims=" %%P in ("%TEMP%\aitms_wherepy.txt") do set "PY_EXE=%%P"
    )
)

if not defined PY_EXE (
    echo ERROR: Python 3.12 or newer was not found.
    echo Please install Python 3.12+ from https://python.org and retry.
    pause
    exit /b 1
)

echo Using Python launcher: !PY_EXE!
!PY_EXE! --version
echo.

rem ----- Create or reuse the virtual environment -----
if exist ".venv\Scripts\python.exe" (
    echo Virtual environment already exists. Preserving it.
) else (
    echo Creating virtual environment...
    !PY_EXE! -m venv ".venv"
    if errorlevel 1 (
        echo ERROR: Failed to create the virtual environment.
        pause
        exit /b 1
    )
    echo Virtual environment created.
)

set "VENV_PY=.venv\Scripts\python.exe"
call ".venv\Scripts\activate.bat"

rem ----- Verify essential imports; install/Repair only when necessary -----
echo Verifying package imports...
"!VENV_PY!" -c "import fastapi, uvicorn, pydantic, sqlalchemy, alembic, numpy, pandas, scipy, sklearn, cv2, torch, ultralytics, joblib, httpx; import jwt; jwt.encode" >nul 2>&1
if errorlevel 1 (
    echo Some dependencies are missing or incorrect. Installing...
    if exist "requirements-lock.txt" (
        "!VENV_PY!" -m pip install -r requirements-lock.txt --quiet >nul
    )
    if exist "requirements.txt" (
        "!VENV_PY!" -m pip install -r requirements.txt --quiet >nul
    )
    rem Repair the jwt dependency: the app requires PyJWT (jwt.encode/jwt.decode).
    "!VENV_PY!" -c "import jwt; jwt.encode" >nul 2>&1
    if errorlevel 1 (
        echo Wrong jwt library detected. Repairing to PyJWT ...
        "!VENV_PY!" -m pip uninstall -y jwt PyJWT >nul 2>&1
        "!VENV_PY!" -m pip install PyJWT --quiet >nul
    )
    echo.
    echo Re-verifying package imports...
    "!VENV_PY!" -c "import fastapi, uvicorn, pydantic, sqlalchemy, alembic, numpy, pandas, scipy, sklearn, cv2, torch, ultralytics, joblib, httpx; import jwt; jwt.encode; print('All essential packages imported successfully.')"
    if errorlevel 1 (
        echo ERROR: Essential packages could not be imported.
        pause
        exit /b 1
    )
) else (
    echo All essential packages already present.
)
echo.

rem ----- Preserve the SQLite database and apply migrations safely -----
set "DB_PATH=%PROJECT_ROOT%\data\database\traffic_management.db"
if exist "%DB_PATH%" (
    echo Existing SQLite database found. Preserving all records.
) else (
    echo No existing SQLite database found. It will be created on first run.
)
echo Applying database migrations...
"!VENV_PY!" -c "import sys; sys.path.insert(0, 'backend'); from app.services.migrations import ensure_schema; print('Migration:', ensure_schema())"
if errorlevel 1 (
    echo ERROR: Database migration failed.
    pause
    exit /b 1
)
echo.

rem ----- Validate the frontend entry point -----
if not exist "%PROJECT_ROOT%\frontend\index.html" (
    echo ERROR: frontend\index.html was not found.
    pause
    exit /b 1
)
echo Frontend asset validated.
echo.

rem ----- Start FastAPI in foreground (same CMD window shows live logs) -----
echo Starting AITMS FastAPI server...
echo Application will be available at: http://127.0.0.1:8000
echo Backend logs will appear in this CMD window.
echo Press Ctrl+C for graceful shutdown of the backend started by this window.
echo.

rem Open browser once healthy without blocking foreground logs.
start "" /B cmd /c "setlocal EnableDelayedExpansion & set /a ELAPSED=0 & :_aitms_wait & \"%PROJECT_ROOT%\.venv\Scripts\python.exe\" -c \"import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3) else 1)\" >nul 2>NUL & if not errorlevel 1 ( start \"\" \"http://127.0.0.1:8000\" & exit /b 0 ) & set /a ELAPSED+=1 & if !ELAPSED! GEQ 45 exit /b 0 & ping -n 3 127.0.0.1 >nul & goto _aitms_wait"

"%PROJECT_ROOT%\.venv\Scripts\python.exe" "backend\run_supervised.py"
set "AITMS_EXIT=%ERRORLEVEL%"

rem ----- Wait for the health endpoint (ping-based sleep, no console input needed) -----
set /a "ELAPSED=0"
:health_loop
"!VENV_PY!" -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3) else 1)" >nul 2>NUL
if not errorlevel 1 goto health_ok
set /a "ELAPSED+=1"
if !ELAPSED! GEQ 45 (
    echo WARNING: Health check timed out. The server window may still be starting.
    goto health_done
)
ping -n 3 127.0.0.1 >nul
goto health_loop

:health_ok
echo.
echo AITMS is running. Opening browser...
start "" "http://127.0.0.1:8000"

:health_done
echo.
echo AITMS launcher finished. The server runs in its own window.
echo Close that window to stop the server.
pause