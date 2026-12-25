@echo off
cd /d "%~dp0"
.venv\Scripts\python.exe launch_web.py --check
if "%ERRORLEVEL%"=="77" .venv\Scripts\python.exe check_models.py
pause
