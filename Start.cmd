@echo off
setlocal
cd /d "%~dp0"
rem Optional: pass the Python executable from an existing working CCTV/AI environment.
if not "%~1"=="" (
    set "SRG_PY=%~1"
    goto explicit
)
if defined SRG_CONNECTOR_PYTHON (
    set "SRG_PY=%SRG_CONNECTOR_PYTHON%"
    goto explicit
)
if exist ".venv\Scripts\python.exe" (
    set "SRG_PY=%CD%\.venv\Scripts\python.exe"
    goto checklocal
)
goto try_parent
:checklocal
call :check
if not errorlevel 1 goto launch
:try_parent
if exist "..\.venv\Scripts\python.exe" (
    set "SRG_PY=%CD%\..\.venv\Scripts\python.exe"
    call :check
    if not errorlevel 1 goto launch
)
where py >nul 2>nul
if errorlevel 1 goto try_python
for /f "delims=" %%P in ('py -3 -c "import sys;print(sys.executable)" 2^>nul') do set "SRG_PY=%%P"
call :check
if not errorlevel 1 goto launch
:try_python
for /f "delims=" %%P in ('python -c "import sys;print(sys.executable)" 2^>nul') do set "SRG_PY=%%P"
call :check
if not errorlevel 1 goto launch
echo No installed Python with Pillow and Tk was found in the usual locations.
echo If offline, use your existing CCTV/AI Python environment:
echo   Start.cmd "C:\path\to\.venv\Scripts\python.exe"
echo.
choice /c YN /m "Install connector dependencies now (requires internet)"
if errorlevel 2 exit /b 0
if exist ".venv\Scripts\python.exe" goto install
where py >nul 2>nul
if errorlevel 1 (
    python -m venv .venv
) else (
    py -3 -m venv .venv
)
if errorlevel 1 goto fail
:install
set "SRG_PY=%CD%\.venv\Scripts\python.exe"
"%SRG_PY%" -m pip install -r requirements.txt
if errorlevel 1 goto fail
call :check
if errorlevel 1 goto fail
goto launch
:explicit
call :check
if errorlevel 1 goto fail
:launch
"%SRG_PY%" Connector.py
if errorlevel 1 goto fail
exit /b 0
:check
if not defined SRG_PY exit /b 1
"%SRG_PY%" -c "import tkinter, PIL; from PIL import Image, ImageTk, ImageGrab; assert tuple(map(int,PIL.__version__.split('.')[:3])) >= (11,2,1)" >nul 2>nul
exit /b %ERRORLEVEL%
:fail
echo Could not start the connector. Use the Python environment from the previously working CCTV prototype with Pillow 11.2 or newer and Tk installed.
pause
exit /b 1
