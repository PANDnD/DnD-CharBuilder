@echo off
rem === Konstruktor personazha: http://127.0.0.1:5007 ===
chcp 65001 >nul
cd /d "%~dp0..\game\engines\CharEngine"
uv run start.py
if errorlevel 1 pause
