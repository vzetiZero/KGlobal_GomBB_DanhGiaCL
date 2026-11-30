@echo off
setlocal
cd /d "%~dp0"
if errorlevel 1 exit /b 1

echo Installing Facebook Friends Demo...
echo.

if exist ".venv\Scripts\python.exe" goto check_environment

py -3.12 -c "import sys; assert sys.version_info >= (3, 10)" >nul 2>&1
if not errorlevel 1 (
    py -3.12 -m venv .venv
    if errorlevel 1 goto failed
    goto check_environment
)

py -3 -c "import sys; assert sys.version_info >= (3, 10)" >nul 2>&1
if not errorlevel 1 (
    py -3 -m venv .venv
    if errorlevel 1 goto failed
    goto check_environment
)

python -c "import sys; assert sys.version_info >= (3, 10)" >nul 2>&1
if not errorlevel 1 (
    python -m venv .venv
    if errorlevel 1 goto failed
    goto check_environment
)

echo ERROR: Python 3.10 or newer is required, with pip, venv and Tcl/Tk.
echo Install Python from https://www.python.org/downloads/windows/ then retry.
goto failed

:check_environment
".venv\Scripts\python.exe" -c "import sys, tkinter; assert sys.version_info >= (3, 10); print('Python:', sys.version.split()[0]); print('Tkinter: OK')"
if errorlevel 1 goto failed

".venv\Scripts\python.exe" -m pip install -r "%~dp0requirements.txt"
if errorlevel 1 goto failed

".venv\Scripts\python.exe" -m pip check
if errorlevel 1 goto failed

".venv\Scripts\python.exe" -c "from facebook_scraper import get_friends, unset_cookies; print('facebook-scraper: OK')"
if errorlevel 1 goto failed

echo.
if not exist ".browser-venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -m venv .browser-venv
    if errorlevel 1 goto failed
)
".browser-venv\Scripts\python.exe" -m pip install -r "%~dp0requirements-browser.txt"
if errorlevel 1 goto failed
".browser-venv\Scripts\python.exe" -m playwright install chromium
if errorlevel 1 goto failed
echo Installation complete. Run start.bat to open the application.
echo Live Facebook compatibility has not been verified by this installer.
if /i not "%~1"=="--no-pause" pause
exit /b 0

:failed
echo.
echo Installation failed. Review the error above.
echo If the existing .venv is broken, repair it before retrying.
if /i not "%~1"=="--no-pause" pause
exit /b 1
