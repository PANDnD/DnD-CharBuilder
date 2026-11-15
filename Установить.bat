@echo off
rem === DnD-CharBuilder: ustanovka i obnovlenie konstruktora personazha ===
rem stavit uv (Python on skachaet sam), kopiruet v %LOCALAPPDATA%\Programs\DnD-CharBuilder,
rem delaet yarlyki na rabochem stole i zapuskaet konstruktor; vse - v install.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1"
pause
