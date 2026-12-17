@echo off
setlocal
cd /d "%~dp0"
if exist ".gmail-venv\Scripts\python.exe" (
  ".gmail-venv\Scripts\python.exe" gmail_demo.py
) else (
  python gmail_demo.py
)
if errorlevel 1 pause
