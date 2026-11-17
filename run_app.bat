@echo off
setlocal
cd /d "%~dp0"

if exist "%~dp0.venv\Scripts\python.exe" (
    set "PY=%~dp0.venv\Scripts\python.exe"
) else if exist "%~dp0..\.venv\Scripts\python.exe" (
    set "PY=%~dp0..\.venv\Scripts\python.exe"
) else (
    set "PY=python"
)

echo Using Python: %PY%
echo Starting ElderBuddy V3.6.1...
"%PY%" -m streamlit run app.py

if errorlevel 1 (
    echo.
    echo Failed to start. If Python or Streamlit is missing, run:
    echo   python -m pip install -r requirements.txt
    echo See README.md for details.
    pause
)
