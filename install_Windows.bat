@echo off
rem === DnD-CharBuilder: ustanovka i obnovlenie konstruktora personazha ===
rem otkryvaet okno ustanovki (konsol ne pokazyvaet): papka, yarlyki, hod ustanovki; vse - v install\install.ps1
start "" powershell -NoProfile -STA -WindowStyle Hidden -ExecutionPolicy Bypass -File "%~dp0install\install.ps1"
