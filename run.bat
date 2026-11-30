@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Run install.bat first.
    pause
    exit /b 1
)
echo Opening Facebook Friend Intelligence...
".venv\Scripts\python.exe" main.py %*
if errorlevel 1 pause
