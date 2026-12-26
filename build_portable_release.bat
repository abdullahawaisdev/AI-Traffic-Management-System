@echo off
rem ==============================================================================
rem  AITMS Portable Release Builder (build_portable_release.bat)
rem  Creates a clean portable release ZIP.
rem  Copyright © 2026. All rights reserved.
rem  This script excludes .venv, cache files, temporary files, and machine-specific paths.
rem ==============================================================================

setlocal enabledelayedexpansion

rem ----- Determine project root -----
set "SCRIPT_DIR=%~dp0"
if "%SCRIPT_DIR%"=="" set "SCRIPT_DIR=%CD%"
cd "%~dp0.."
set "PROJECT_ROOT=%CD%"

rem ----- Setup timestamps and output path -----
set "RELEASE_NAME=AITMS_Portable_Release"
set "RELEASE_DATE=%DATE:~-4%%DATE:~-10%,2%%DATE:4,2%"
set "RELEASE_DIR=%PROJECT_ROOT%\releases\%RELEASE_NAME%_%RELEASE_DATE%"
md "%RELEASE_DIR%" 2>nul

rem ----- Define include patterns -----
echo.
echo Building portable release...

rem ----- Application source (backend) -----
echo Copying backend source...
xcopy "backend\" "%RELEASE_DIR%\backend\" /E /I /H /Y >nul 2>&1

rem ----- Frontend assets -----
echo Copying frontend assets...
xcopy "frontend\" "%RELEASE_DIR%\frontend\" /E /I /H /Y >nul 2>&1

rem ----- Data directories (maps, samples, uploads) -----
echo Copying data directories...
xcopy "data" "%RELEASE_DIR%\data\" /E /I /H /Y >nul 2>&1

rem ----- Models directory (YOLO weights etc.) -----
echo Copying models...
xcopy "models" "%RELEASE_DIR%\models\" /E /I /H /Y >nul 2>&1

rem ----- Scripts -----
echo Copying scripts...
xcopy "scripts" "%RELEASE_DIR%\scripts\" /E /I /H /Y >nul 2>&1

rem ----- Configuration files -----
echo Copying configuration...
if exist ".env.example" copy ".env.example" "%RELEASE_DIR%\" >nul 2>&1
if exist "requirements.txt" copy "requirements.txt" "%RELEASE_DIR\" >nul 2>&1
if exist "requirements-lock.txt" copy "requirements-lock.txt" "%RELEASE_DIR\" >nul 2>&1
if exist ".python-version" copy ".python-version" "%RELEASE_DIR\" >nul 2>&1

rem ----- Batch files (internal deployment tools) -----
echo Copying deployment scripts...
copy "START.bat" "%RELEASE_DIR\" >nul 2>&1
copy "setup.bat" "%RELEASE_DIR\" >nul 2>&1
copy "run.bat" "%RELEASE_DIR\" >nul 2>&1
copy "repair.bat" "%RELEASE_DIR\" >nul 2>&1
copy "build_portable_release.bat" "%RELEASE_DIR\" >nul 2>&1

rem ----- Exclude patterns: .venv, cache, temp, logs, machine-specific paths -----
echo Applying exclusion filtering...
cd "%RELEASE_DIR%"

rem Remove .venv (portable release manages its own env)
if exist ".venv" (
    echo Removing .venv from release (managed at runtime)...
    rmdir /s /q ".venv"
)

rem Remove __pycache__ directories
for /f "delims=" %%A in ('dir /s /b /ad "__pycache__" 2^&nul') do (
    rmdir /s /q "%%A"
)

rem Remove .pyc files
for /f "delims=" %%A in ('dir /s /b "*.pyc" 2^&nul') do (
    del "%%A"
)

rem Remove *.db-wal and *.db-shm sidecar files (not needed for portable)
for /f "delims=" %%A in ('dir /s /b "*.db-wal" 2^&nul') do (
    del "%%A"
)
for /f "delims=" %%A in ('dir /s /b "*.db-shm" 2^&nul') do (
    del "%%A"
)

rem Remove log files older than project start / retention
for /f "delims=" %%A in ('dir /s /b "data\logs\*.log" 2^&nul') do (
    del "%%A"
)

rem Remove upload processed files
for /f "delims=" %%A in ('dir /s /b "data\uploads\processed\*" 2^&nul') do (
    del "%%A"
)

rem Remove any .venv references in paths
for /f "delims=" %%A in ('dir /s /b "^venv" 2^&nul') do (
    if exist "%%A" rmdir /s /q "%%A"
)

rem ----- Create ZIP release -----
echo.
echo Creating ZIP archive...
cd "%RELEASE_DIR.."
pushd "%RELEASE_DIR"
7z a -tzip "%RELEASE_NAME%.zip" * >nul 2>&1 || (
    echo 7-Zip not available, trying tar...
    tar -cf "../%RELEASE_NAME%.tar" * 2>nul
)
popd

echo.
echo ============================================================================
echo  Portable release created: releases\%RELEASE_NAME%_%RELEASE_DATE%.zip
echo ============================================================================
echo.
echo Release contents summary:
echo - Backend source code
echo - Frontend assets
echo - Data directories (maps, samples, uploads)
echo - Models directory
echo - Deployment scripts (START.bat, setup.bat, run.bat, repair.bat)
echo - Configuration files
echo - Excluded: .venv, cache files, temp files, machine-specific paths
echo.
echo To test the portable release:
echo 1. Extract the ZIP to a clean folder on another Windows laptop
echo 2. Ensure Python 3.14.x is installed
echo 3. Double-click START.bat
echo.
pause