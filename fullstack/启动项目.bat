@echo off
title ElderBuddy Quick Start
echo ============================================
echo   ElderBuddy Quick Start
echo ============================================
echo.
echo Opening two windows: backend and frontend.
echo Keep both windows open while using the app.
echo.
start "ElderBuddy-Backend" cmd /k "cd /d F:\ElderBuddy_git\fullstack\backend && set PYTHONPATH=F:\ElderBuddy_git\fullstack\backend && set DATABASE_URL=sqlite:///./data/live.db && D:\anaconda3\python.exe -m uvicorn elderbuddy_api.main:app --host 127.0.0.1 --port 8765"
start "ElderBuddy-Frontend" cmd /k "cd /d F:\ElderBuddy_git\fullstack\frontend && npm run dev -- --host 127.0.0.1"
echo.
echo Services are starting. Wait a few seconds, then open:
echo   http://127.0.0.1:5173
echo.
echo Demo account: 13934158 / secret123
echo.
pause
