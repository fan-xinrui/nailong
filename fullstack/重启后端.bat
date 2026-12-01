@echo off
title ElderBuddy Restart Backend
echo ============================================
echo   ElderBuddy Restart Backend
echo ============================================
echo.
echo Stopping old backend on port 8765...
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":8765" ^| findstr "LISTENING"') do (
    taskkill /PID %%a /F >nul 2>&1
)
echo Starting backend with current .env settings...
start "ElderBuddy-Backend" cmd /k "cd /d F:\ElderBuddy_git\fullstack\backend && set PYTHONPATH=F:\ElderBuddy_git\fullstack\backend && set DATABASE_URL=sqlite:///./data/live.db && D:\anaconda3\python.exe -m uvicorn elderbuddy_api.main:app --host 127.0.0.1 --port 8765"
echo.
echo Backend restarted. Wait a few seconds, then refresh the page.
echo.
pause
