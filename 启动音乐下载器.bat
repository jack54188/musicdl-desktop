@echo off
chcp 65001 >nul
title MusicDL 音乐下载工作台
cd /d "%~dp0"
echo.
echo   ==========================================
echo      MusicDL 音乐下载工作台  正在启动...
echo   ==========================================
echo.
start "" http://127.0.0.1:8756
".venv\Scripts\python.exe" "app\server.py"
pause
