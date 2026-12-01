@echo off
rem === DnD-CharBuilder: udalenie konstruktora personazha ===
rem okno udaleniya (konsol ne pokazyvaet); skript kopiruetsya vo vremennuyu papku, tak chto etot fayl mozhet lezhat' v udalyaemoy papke; vse - v uninstall.ps1
start "" powershell -NoProfile -STA -WindowStyle Hidden -ExecutionPolicy Bypass -File "%~dp0uninstall.ps1" -Gui
