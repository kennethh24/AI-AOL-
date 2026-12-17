@echo off
setlocal
cd /d "%~dp0"
python -m venv .gmail-venv
if errorlevel 1 goto end
".gmail-venv\Scripts\python.exe" -m pip install "google-api-python-client>=2,<3" "google-auth-oauthlib>=1.2,<2"
if errorlevel 1 goto end
if not exist "%LOCALAPPDATA%\InboxIQ" mkdir "%LOCALAPPDATA%\InboxIQ"
echo Ready. Save Desktop OAuth JSON as "%LOCALAPPDATA%\InboxIQ\credentials.json"
:end
pause
