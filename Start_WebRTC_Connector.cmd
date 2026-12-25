@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo The existing SmartRetailGuard Python environment was not found.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -c "import tkinter, PIL, aiortc, av; from PIL import ImageGrab" >nul 2>nul
if errorlevel 1 (
    ".venv\Scripts\python.exe" -m pip install -r requirements-webrtc.txt
    if errorlevel 1 goto fail
)
".venv\Scripts\python.exe" Connector.py
if errorlevel 1 goto fail
exit /b 0
:fail
echo Connector failed. Check the message above.
pause
exit /b 1
