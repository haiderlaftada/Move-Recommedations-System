@echo off
REM One-step launcher for Windows. Double-click it, or run:
REM   run.bat         install everything (first time only) and open the app
REM   run.bat test    run the tests instead
setlocal
cd /d "%~dp0"

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (
    where python >nul 2>nul && set "PY=python"
)
if not defined PY (
    echo Python 3.11 to 3.13 is required: https://www.python.org/downloads/
    echo Tick "Add python.exe to PATH" during installation.
    pause
    exit /b 1
)
%PY% -c "import sys; sys.exit(not (3, 11) <= sys.version_info[:2] <= (3, 13))"
if errorlevel 1 (
    echo Python 3.11 to 3.13 is required.
    pause
    exit /b 1
)

if not exist .venv\Scripts\python.exe (
    echo Creating virtual environment in .venv ...
    %PY% -m venv .venv || goto :fail
)
set "VPY=.venv\Scripts\python.exe"

fc /b requirements.txt .venv\.installed >nul 2>nul
if errorlevel 1 (
    echo Installing packages ^(first run takes a minute^) ...
    "%VPY%" -m pip install --quiet --upgrade pip
    "%VPY%" -m pip install --quiet -r requirements.txt || goto :fail
    copy /y requirements.txt .venv\.installed >nul
)

if not exist artifacts\similarity.npz (
    echo artifacts\similarity.npz is missing.
    echo Run "Model.ipynb" once to create it.
    pause
    exit /b 1
)

if /i "%~1"=="test" (
    "%VPY%" -m pytest
    exit /b
)

echo Starting the app at http://localhost:8501  ^(close this window to stop^)
"%VPY%" -m streamlit run app.py
exit /b

:fail
echo Installation failed. See the messages above.
pause
exit /b 1
