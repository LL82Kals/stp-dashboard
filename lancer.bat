@echo off
rem Relance en administrateur si besoin (requis pour les capteurs LibreHardwareMonitor)
net session >nul 2>&1
if %errorlevel% neq 0 (
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs -WindowStyle Hidden"
    exit /b
)
cd /d "%~dp0"
".venv\Scripts\python.exe" -u main.py > run.log 2>&1
