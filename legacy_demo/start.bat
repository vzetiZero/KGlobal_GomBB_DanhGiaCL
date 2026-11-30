@echo off
setlocal
cd /d "%~dp0"
if errorlevel 1 exit /b 1

if not exist ".venv\Scripts\python.exe" (
    echo ERROR: Project environment not found. Run install.bat first.
    goto failed
)

".venv\Scripts\python.exe" -c "import sys, tkinter; assert sys.version_info >= (3, 10)" >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python 3.10 or newer with Tkinter is required in .venv.
    echo Run install.bat and review any installation errors.
    goto failed
)

".venv\Scripts\python.exe" "%~dp0app.py"
if errorlevel 1 goto failed
exit /b 0

:failed
echo.
echo The application could not start or exited with an error.
if /i not "%~1"=="--no-pause" pause
exit /b 1
