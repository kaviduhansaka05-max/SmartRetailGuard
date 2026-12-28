@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  py -3.11 -m venv .venv
  if errorlevel 1 python -m venv .venv
)
if not exist ".venv\Scripts\python.exe" goto :fail
if not exist ".venv\srg_dependencies_ready" (
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 goto :fail
  echo ready> ".venv\srg_dependencies_ready"
)
".venv\Scripts\pythonw.exe" Connector.py
if errorlevel 1 goto :fail
exit /b
:fail
echo Setup failed. Install Python 3.11 64-bit from python.org and try again.
pause
