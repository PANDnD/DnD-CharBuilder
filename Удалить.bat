@echo off
rem === DnD-CharBuilder: udalenie konstruktora personazha ===
rem otdelnym oknom: etot fayl mozhet lezhat' v udalyaemoy papke; vse - v uninstall.ps1
start "DnD-CharBuilder" powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0uninstall.ps1"
