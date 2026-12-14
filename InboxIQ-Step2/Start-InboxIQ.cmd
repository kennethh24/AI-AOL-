@echo off
setlocal
cd /d "%~dp0"
set "PYTHON=%APPDATA%\uv\python\cpython-3.13-windows-x86_64-none\python.exe"
if exist "%PYTHON%" goto run
set "PYTHON=py"
py -c "import sys;sys.exit(sys.version_info < (3,10))" >nul 2>&1
if not errorlevel 1 goto run
set "PYTHON=python"
python -c "import sys;sys.exit(sys.version_info < (3,10))" >nul 2>&1
if not errorlevel 1 goto run
echo Please install Python 3.10 or newer, then try again.
pause
exit /b 1
:run
if /i "%~1"=="try" (
    "%PYTHON%" try_email.py
    exit /b
)
echo InboxIQ - Example predictions ^(no messages saved^)
"%PYTHON%" server.py --demo
if errorlevel 1 goto failed
if /i "%~1"=="demo" exit /b 0
echo.
"%PYTHON%" server.py
if not errorlevel 1 exit /b 0
:failed
echo Check the message above. If port 8000 is in use, run py server.py --port 8001
pause
exit /b 1
