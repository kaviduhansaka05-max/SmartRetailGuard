@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo The existing SmartRetailGuard Python environment was not found.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" launch_web.py --web
if errorlevel 1 pause
