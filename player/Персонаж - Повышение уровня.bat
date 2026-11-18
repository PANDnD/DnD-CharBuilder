@echo off
rem === Povyshenie urovnya: geroy iz papki urovnem vyshe, proshloe zaperto ===
rem papku geroya mozhno peretaschit na etot fayl; bez nee - okno vybora
chcp 65001 >nul
set "HERO=%~f1"
cd /d "%~dp0..\game\engines\CharEngine"
if "%~1"=="" (
  uv run start.py --levelup
) else (
  uv run start.py --levelup "%HERO%"
)
if errorlevel 1 pause
