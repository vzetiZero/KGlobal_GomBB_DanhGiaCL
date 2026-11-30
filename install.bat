@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Creating virtual environment...
    py -3.12 -m venv .venv
    if errorlevel 1 goto failed
)

echo Installing dependencies...
".venv\Scripts\python.exe" -m pip install -r requirements.txt --quiet
if errorlevel 1 goto failed

echo Installing Playwright browser engine...
".venv\Scripts\python.exe" -m playwright install chromium
if errorlevel 1 goto failed

echo Creating shadow copy so Chrome can stay open...
wmic shadowcopy call create Volume='C:\' >nul 2>&1
if errorlevel 1 echo WARNING: shadow copy failed. Close Chrome and retry if the next step fails.

echo Copying Chrome profile for a real session...
".venv\Scripts\python.exe" -m ffi.copy_chrome
if errorlevel 1 goto failed

echo.
echo Install complete. Run run.bat to open the dashboard.
pause
exit /b 0

:failed
echo.
echo Install failed. See messages above.
pause
exit /b 1
