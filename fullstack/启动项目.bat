@echo off
chcp 65001 >nul
title ElderBuddy 一键启动
echo ============================================
echo   ElderBuddy 老年人智能体 一键启动
echo ============================================
echo.
echo 即将打开两个窗口：后端服务 + 前端服务
echo 如果窗口已经开着，直接关掉这两个新窗口即可
echo.
start "ElderBuddy-后端" cmd /k "cd /d F:\ElderBuddy_git\fullstack\backend && set PYTHONPATH=F:\ElderBuddy_git\fullstack\backend && set DATABASE_URL=sqlite:///./data/live.db && D:\anaconda3\python.exe -m uvicorn elderbuddy_api.main:app --host 127.0.0.1 --port 8765"
start "ElderBuddy-前端" cmd /k "cd /d F:\ElderBuddy_git\fullstack\frontend && npm run dev -- --host 127.0.0.1"
echo.
echo 两个服务已在新窗口启动，等待几秒后打开：
echo   http://127.0.0.1:5173
echo.
echo 演示账号：13934158   密码：secret123
echo.
pause
