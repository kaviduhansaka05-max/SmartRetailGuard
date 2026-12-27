@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" video_test_runner.py
) else (
    python video_test_runner.py
)
pause
